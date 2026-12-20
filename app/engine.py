# -*- coding: utf-8 -*-
"""任务引擎：工作线程池 + 暂停/继续/停止 + 断点续传 + 进度/ETA + 失败隔离。

设计取向（稳定性优先）：
- 逐图异常隔离：单张失败只记入失败清单，不影响整体；可一键重试失败项。
- 优雅暂停/停止：不强行杀线程，正在识别的当前页完成后才让出，避免半途损坏输出。
- 原子写入：先写 .tmp 再 os.replace，崩溃/中断不会留下半截文件。
- 断点续传：启动时扫描输出，已有非空 .txt 的页面直接跳过。
"""
import os
import threading
import time
from collections import deque
from pathlib import Path

from .scanner import build_tasks

STATUS_IDLE = "idle"
STATUS_SCANNING = "scanning"
STATUS_RUNNING = "running"
STATUS_PAUSED = "paused"
STATUS_STOPPED = "stopped"
STATUS_DONE = "done"

_STATUS_ZH = {
    STATUS_IDLE: "空闲", STATUS_SCANNING: "扫描中", STATUS_RUNNING: "运行中",
    STATUS_PAUSED: "已暂停", STATUS_STOPPED: "已停止", STATUS_DONE: "已完成",
}


def status_zh(s):
    return _STATUS_ZH.get(s, s)


def fmt_hms(sec):
    """秒 -> h:mm:ss 字符串。"""
    if sec is None:
        return "--:--:--"
    sec = int(max(0, sec))
    return "%d:%02d:%02d" % (sec // 3600, (sec % 3600) // 60, sec % 60)


def _atomic_write(out_path, text):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text(text + chr(10), encoding="utf-8")
    os.replace(str(tmp), str(out_path))


class OcrEngine:
    def __init__(self, logger):
        self.log = logger
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._pause = threading.Event()      # set = 暂停
        self._pending = deque()
        self._tasks_total = 0
        self._done = 0
        self._failed = 0
        self._failed_tasks = []
        self._inflight = set()
        self._recent = deque(maxlen=30)      # 最近若干页耗时（秒），用于 ETA/速度
        self._start_time = None
        self._status = STATUS_IDLE
        self._running = False
        self._n_workers = 2
        self._client = None
        self._prompt = ""
        self._model = ""
        self._ocr_kwargs = {}

    @property
    def is_running(self):
        return self._running

    def snapshot(self):
        with self._lock:
            elapsed = (time.time() - self._start_time) if self._start_time else 0.0
            avg = (sum(self._recent) / len(self._recent)) if self._recent else 0.0
            remaining = len(self._pending)
            # 并发感知估算：W 个线程并行处理，聚合速度 ≈ W / 页均耗时（页/秒）；
            # ETA 按“轮次”计：ceil(剩余/W) 轮 × 页均耗时（略保守，稳定性优先）。
            w = max(1, self._n_workers)
            rate = (w / avg) if avg > 0 else 0.0
            eta = (((remaining + w - 1) // w) * avg) if (avg > 0 and remaining > 0) else None
            return {
                "status": self._status,
                "status_zh": status_zh(self._status),
                "total": self._tasks_total,
                "done": self._done,
                "failed": self._failed,
                "processed": self._done + self._failed,
                "pending": remaining,
                "elapsed": elapsed,
                "eta": eta,
                "avg": avg,
                "rate": rate,
                "inflight": [Path(p).name for p in list(self._inflight)[:3]],
                "failed_available": len(self._failed_tasks),
            }

    def start(self, input_dir, output_dir, client, config, n_workers=2):
        with self._lock:
            if self._running:
                raise RuntimeError("任务已在运行，请先停止。")
            self._stop.clear()
            self._pause.clear()
            self._done = 0
            self._failed = 0
            self._failed_tasks = []
            self._recent.clear()
            self._inflight = set()
            self._pending.clear()
            self._tasks_total = 0
            self._start_time = time.time()
            self._client = client
            self._n_workers = max(1, int(n_workers))
            self._prompt = config.prompt
            self._model = config.model
            self._ocr_kwargs = dict(
                max_tokens=config.max_tokens,
                temperature=config.temperature,
                enable_thinking=config.enable_thinking,
                retries=config.retries,
                downscale_max=config.downscale_max,
                auto_adapt=getattr(config, "auto_adapt", True),
            )
            self._status = STATUS_SCANNING
            self._running = True
        threading.Thread(target=self._scan_and_run, args=(input_dir, output_dir), daemon=True).start()

    def _scan_and_run(self, input_dir, output_dir):
        try:
            tasks = build_tasks(input_dir, output_dir)
            pending = []
            skipped = 0
            for src, out in tasks:
                if out.exists() and out.stat().st_size > 0:
                    skipped += 1
                else:
                    pending.append((src, out))
            with self._lock:
                self._tasks_total = len(tasks)
                self._done = skipped
                self._pending = deque(pending)
                self._status = STATUS_RUNNING
            self.log.info("扫描到 %d 张图像；续传跳过 %d，待处理 %d", len(tasks), skipped, len(pending))
            if not pending:
                with self._lock:
                    self._status = STATUS_DONE
                    self._running = False
                self.log.info("全部页面已有结果，无需处理。")
                return
            self._begin_pass()
        except Exception as e:
            with self._lock:
                self._status = STATUS_IDLE
                self._running = False
            self.log.error("启动失败：%s", e)

    def _begin_pass(self):
        workers = []
        for i in range(self._n_workers):
            t = threading.Thread(target=self._worker, daemon=True, name="ocr-worker-%d" % i)
            t.start()
            workers.append(t)
        mon = threading.Thread(target=self._monitor, args=(workers,), daemon=True, name="ocr-monitor")
        mon.start()

    def _monitor(self, workers):
        for t in workers:
            t.join()
        with self._lock:
            if self._stop.is_set():
                self._status = STATUS_STOPPED
            elif self._pending:
                self._status = STATUS_RUNNING
            else:
                self._status = STATUS_DONE
            self._running = False
        self.log.info("本轮结束：状态=%s，完成=%d，失败=%d，剩余待处理=%d",
                      status_zh(self._status), self._done, self._failed, len(self._pending))

    def pause(self):
        with self._lock:
            if self._status == STATUS_RUNNING:
                self._pause.set()
                self._status = STATUS_PAUSED
                self.log.info("已暂停：当前页完成后不再取新任务。")

    def resume(self):
        with self._lock:
            if self._status == STATUS_PAUSED:
                self._pause.clear()
                self._status = STATUS_RUNNING
                self.log.info("已继续。")

    def stop(self):
        with self._lock:
            if self._running:
                self._stop.set()
                self._pause.clear()
                self.log.info("正在停止：等待当前页完成后退出。")

    def retry_failed(self):
        with self._lock:
            if self._running:
                raise RuntimeError("任务正在运行，无法重试失败项。")
            if not self._failed_tasks:
                return 0
            n = len(self._failed_tasks)
            for src, out in self._failed_tasks:
                self._pending.append((src, out))
            self._failed_tasks = []
            self._failed = 0
            self._stop.clear()
            self._pause.clear()
            if not self._start_time:
                self._start_time = time.time()
            self._status = STATUS_RUNNING
            self._running = True
        self.log.info("已把 %d 个失败任务重新排队，开始重试。", n)
        self._begin_pass()
        return n

    def _next_task(self):
        with self._lock:
            if not self._pending:
                return None
            return self._pending.popleft()

    def _worker(self):
        while not self._stop.is_set():
            if self._pause.is_set():
                time.sleep(0.25)
                continue
            task = self._next_task()
            if task is None:
                break
            src, out = task
            self._process(src, out)

    def _process(self, src, out):
        with self._lock:
            self._inflight.add(str(src))
        t0 = time.time()
        try:
            text = self._client.ocr_image(str(src), self._prompt, self._model, **self._ocr_kwargs)
            _atomic_write(out, text)
            dur = time.time() - t0
            with self._lock:
                self._done += 1
                self._recent.append(dur)
            self.log.info("完成 %s（%.1fs，%d 字符）", src.name, dur, len(text or ""))
        except Exception as e:
            with self._lock:
                self._failed += 1
                self._failed_tasks.append((src, out))
            self.log.error("失败 %s：%s", src.name, e)
        finally:
            with self._lock:
                self._inflight.discard(str(src))
