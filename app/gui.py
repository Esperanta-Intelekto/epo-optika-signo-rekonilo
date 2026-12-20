# -*- coding: utf-8 -*-
"""Tkinter 图形界面：配置、模型探测、进度/时间显示、日志、暂停/继续/停止。

线程模型：GUI 主线程 + 引擎后台线程。引擎日志经队列回传，主线程定时(_tick)取用并刷新；
模型探测在后台线程执行，结果经 root.after 回到主线程更新，绝不阻塞界面。
"""
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

from .config import Config, load_config, save_config, DEFAULT_PROMPT
from .logkit import setup_logger, default_log_dir
from .api_client import ApiClient, ApiError
from .engine import (OcrEngine, fmt_hms, status_zh,
                     STATUS_IDLE, STATUS_RUNNING, STATUS_PAUSED,
                     STATUS_STOPPED, STATUS_DONE, STATUS_SCANNING)

APP_TITLE = "epo-optika-signo-rekognilo — 批量图像识别工具"


def resource_path(rel):
    """资源文件路径：冻结(exe)时取自解包目录，源码运行时取自项目根目录。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.log_queue = queue.Queue()
        self.logger = setup_logger(default_log_dir(self.cfg.output_dir), self.log_queue)
        self.engine = OcrEngine(self.logger)
        self._detecting = False
        self._build_ui()
        self._load_cfg_to_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._tick()
        # 启动时若已配置服务器地址，后台静默自动探测可用模型
        if self.cfg.server_url.strip():
            self.root.after(300, lambda: self._detect_models(silent=True))

    # ---------- UI 构建 ----------
    def _build_ui(self):
        self.root.title(APP_TITLE)
        self.root.geometry("980x720")
        self.root.minsize(820, 600)
        self._set_window_icon()
        try:
            style = ttk.Style()
            if "clam" in style.theme_names():
                style.theme_use("clam")
        except Exception:
            pass

        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill="both", expand=True)

        # --- 配置区 ---
        cfgf = ttk.LabelFrame(outer, text=" 任务配置 ", padding=10)
        cfgf.pack(fill="x")
        cfgf.columnconfigure(1, weight=1)

        ttk.Label(cfgf, text="输入目录(图像):").grid(row=0, column=0, sticky="w", pady=3)
        self.var_in = tk.StringVar(value=self.cfg.input_dir)
        ttk.Entry(cfgf, textvariable=self.var_in).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(cfgf, text="浏览…", command=self._browse_in).grid(row=0, column=2)

        ttk.Label(cfgf, text="输出目录(文本):").grid(row=1, column=0, sticky="w", pady=3)
        self.var_out = tk.StringVar(value=self.cfg.output_dir)
        ttk.Entry(cfgf, textvariable=self.var_out).grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(cfgf, text="浏览…", command=self._browse_out).grid(row=1, column=2)

        ttk.Label(cfgf, text="AI 服务器地址:").grid(row=2, column=0, sticky="w", pady=3)
        srv = ttk.Frame(cfgf)
        srv.grid(row=2, column=1, columnspan=2, sticky="ew", padx=6)
        srv.columnconfigure(0, weight=1)
        self.var_srv = tk.StringVar(value=self.cfg.server_url)
        ttk.Entry(srv, textvariable=self.var_srv).grid(row=0, column=0, sticky="ew")
        self.btn_detect = ttk.Button(srv, text="连接并探测模型", command=self._detect_models)
        self.btn_detect.grid(row=0, column=1, padx=(6, 0))

        ttk.Label(cfgf, text="识别模型:").grid(row=3, column=0, sticky="w", pady=3)
        self.var_model = tk.StringVar(value=self.cfg.model)
        self.cmb_model = ttk.Combobox(cfgf, textvariable=self.var_model, state="normal")
        self.cmb_model.grid(row=3, column=1, sticky="ew", padx=6)
        ttk.Label(cfgf, text="(可探测后选择，或直接输入)").grid(row=3, column=2, sticky="w")

        adv = ttk.Frame(cfgf)
        adv.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(adv, text="并发工作线程:").pack(side="left")
        self.var_workers = tk.IntVar(value=self.cfg.workers)
        ttk.Spinbox(adv, from_=1, to=16, textvariable=self.var_workers, width=4).pack(side="left", padx=(4, 16))
        self.var_adv = tk.BooleanVar(value=False)
        ttk.Checkbutton(adv, text="高级设置", variable=self.var_adv,
                        command=self._toggle_adv).pack(side="right")

        # 高级设置子框（默认隐藏）
        self.adv_frame = ttk.Frame(cfgf, relief="groove", padding=8)
        self.adv_frame.columnconfigure(1, weight=1)
        self.var_prompt = tk.StringVar(value=self.cfg.prompt)
        ttk.Label(self.adv_frame, text="OCR 提示词:").grid(row=0, column=0, sticky="nw", pady=2)
        self.txt_prompt = tk.Text(self.adv_frame, height=4, wrap="word")
        self.txt_prompt.grid(row=0, column=1, columnspan=5, sticky="ew", padx=6, pady=2)
        self.txt_prompt.insert("1.0", self.cfg.prompt)
        self.var_think = tk.BooleanVar(value=self.cfg.enable_thinking)
        ttk.Checkbutton(self.adv_frame, text="启用思考(质量优先)", variable=self.var_think).grid(row=1, column=0, columnspan=2, sticky="w", pady=3)
        self.var_maxtok = tk.IntVar(value=self.cfg.max_tokens)
        ttk.Label(self.adv_frame, text="最大 tokens:").grid(row=1, column=2, sticky="e", pady=3)
        ttk.Spinbox(self.adv_frame, from_=256, to=32000, textvariable=self.var_maxtok, width=8).grid(row=1, column=3, sticky="w", padx=(2, 14), pady=3)
        self.var_temp = tk.DoubleVar(value=self.cfg.temperature)
        ttk.Label(self.adv_frame, text="温度:").grid(row=1, column=4, sticky="e", pady=3)
        ttk.Spinbox(self.adv_frame, from_=0.0, to=2.0, increment=0.1, textvariable=self.var_temp, width=6).grid(row=1, column=5, sticky="w", padx=(2, 0), pady=3)
        self.var_timeout = tk.IntVar(value=self.cfg.timeout)
        ttk.Label(self.adv_frame, text="超时(秒):").grid(row=2, column=0, sticky="e", pady=3)
        ttk.Spinbox(self.adv_frame, from_=30, to=3600, textvariable=self.var_timeout, width=8).grid(row=2, column=1, sticky="w", padx=(2, 14), pady=3)
        self.var_retries = tk.IntVar(value=self.cfg.retries)
        ttk.Label(self.adv_frame, text="重试次数:").grid(row=2, column=2, sticky="e", pady=3)
        ttk.Spinbox(self.adv_frame, from_=1, to=20, textvariable=self.var_retries, width=6).grid(row=2, column=3, sticky="w", padx=(2, 14), pady=3)
        self.var_down = tk.IntVar(value=self.cfg.downscale_max)
        ttk.Label(self.adv_frame, text="缩图阈值(px,0=不缩):").grid(row=2, column=4, sticky="e", pady=3)
        ttk.Spinbox(self.adv_frame, from_=0, to=8000, textvariable=self.var_down, width=6).grid(row=2, column=5, sticky="w", padx=(2, 0), pady=3)
        self.var_adapt = tk.BooleanVar(value=self.cfg.auto_adapt)
        ttk.Checkbutton(self.adv_frame, text="上下文自动适配", variable=self.var_adapt).grid(row=3, column=0, sticky="w", pady=3)
        ttk.Label(self.adv_frame, text="超限时自动调小 max_tokens/缩图重试；关闭则超限页直接失败（不自动降级）",
                  foreground="#666").grid(row=3, column=1, columnspan=5, sticky="w", pady=3)
        self.var_skipssl = tk.BooleanVar(value=bool(getattr(self.cfg, "skip_ssl_verify", False)))
        ttk.Checkbutton(self.adv_frame, text="跳过 HTTPS 证书验证",
                        variable=self.var_skipssl).grid(row=4, column=0, sticky="w", pady=3)
        ttk.Label(self.adv_frame, text="自签证书的内网服务器用；默认关闭（严格校验）。模型探测与开始任务均生效",
                  foreground="#666").grid(row=4, column=1, columnspan=5, sticky="w", pady=3)

        # --- 进度区 ---
        progf = ttk.LabelFrame(outer, text=" 处理进度 ", padding=10)
        progf.pack(fill="x", pady=8)
        progf.columnconfigure(1, weight=1)
        self.var_status = tk.StringVar(value="空闲")
        ttk.Label(progf, text="状态:").grid(row=0, column=0, sticky="w")
        self.lbl_status = ttk.Label(progf, textvariable=self.var_status, font=("Segoe UI", 10, "bold"))
        self.lbl_status.grid(row=0, column=1, sticky="w")
        self.var_pct = tk.StringVar(value="0%")
        ttk.Label(progf, textvariable=self.var_pct).grid(row=0, column=2, sticky="e")
        self.progress = ttk.Progressbar(progf, maximum=100, value=0)
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew", pady=4)
        self.var_counts = tk.StringVar(value="完成 0 / 共 0    失败 0    待处理 0")
        ttk.Label(progf, textvariable=self.var_counts).grid(row=2, column=0, columnspan=2, sticky="w")
        self.var_time = tk.StringVar(value="已用 0:00:00    预计剩余 --:--:--")
        ttk.Label(progf, textvariable=self.var_time).grid(row=2, column=2, sticky="e")
        self.var_speed = tk.StringVar(value="速度 --    正在处理: —")
        ttk.Label(progf, textvariable=self.var_speed).grid(row=3, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # --- 控制按钮 ---
        btnf = ttk.Frame(outer)
        btnf.pack(fill="x", pady=4)
        self.btn_start = ttk.Button(btnf, text="▶ 开始任务", command=self._on_start)
        self.btn_start.pack(side="left", padx=(0, 6))
        self.btn_pause = ttk.Button(btnf, text="⏸ 暂停", command=self._on_pause, state="disabled")
        self.btn_pause.pack(side="left", padx=6)
        self.btn_resume = ttk.Button(btnf, text="▶ 继续", command=self._on_resume, state="disabled")
        self.btn_resume.pack(side="left", padx=6)
        self.btn_stop = ttk.Button(btnf, text="⏹ 停止", command=self._on_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=6)
        self.btn_retry = ttk.Button(btnf, text="↻ 重试失败项", command=self._on_retry, state="disabled")
        self.btn_retry.pack(side="left", padx=6)
        self.var_conn = tk.StringVar(value="未连接")
        ttk.Label(btnf, textvariable=self.var_conn, foreground="#666").pack(side="right")

        # --- 日志区 ---
        logf = ttk.LabelFrame(outer, text=" 运行日志 ", padding=6)
        logf.pack(fill="both", expand=True, pady=(8, 0))
        self.log_text = tk.Text(logf, height=12, wrap="none", state="disabled",
                                background="#1e1e1e", foreground="#d4d4d4",
                                insertbackground="#d4d4d4", font=("Consolas", 9))
        ysb = ttk.Scrollbar(logf, orient="vertical", command=self.log_text.yview)
        xsb = ttk.Scrollbar(logf, orient="horizontal", command=self.log_text.xview)
        self.log_text.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        logf.rowconfigure(0, weight=1)
        logf.columnconfigure(0, weight=1)

        self._update_buttons()

    def _set_window_icon(self):
        """设置窗口/任务栏图标（app.ico）；缺失或加载失败时静默跳过。"""
        try:
            ico = resource_path("app.ico")
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except Exception:
            pass

    def _toggle_adv(self):
        if self.var_adv.get():
            self.adv_frame.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        else:
            self.adv_frame.grid_forget()

    # ---------- 配置读写 ----------
    def _load_cfg_to_ui(self):
        pass  # 变量已在构建时用 self.cfg 初始化

    def _browse_in(self):
        d = filedialog.askdirectory(initialdir=self.var_in.get() or None, title="选择图像所在目录")
        if d:
            self.var_in.set(d)

    def _browse_out(self):
        d = filedialog.askdirectory(initialdir=self.var_out.get() or None, title="选择文本输出目录")
        if d:
            self.var_out.set(d)

    def _collect_config(self):
        prompt = self.txt_prompt.get("1.0", "end").strip() or DEFAULT_PROMPT
        return Config(
            input_dir=self.var_in.get().strip(),
            output_dir=self.var_out.get().strip(),
            server_url=self.var_srv.get().strip(),
            model=self.var_model.get().strip(),
            workers=int(self.var_workers.get()),
            prompt=prompt,
            enable_thinking=bool(self.var_think.get()),
            max_tokens=int(self.var_maxtok.get()),
            temperature=float(self.var_temp.get()),
            timeout=int(self.var_timeout.get()),
            retries=int(self.var_retries.get()),
            downscale_max=int(self.var_down.get()),
            auto_adapt=bool(self.var_adapt.get()),
            skip_ssl_verify=bool(self.var_skipssl.get()),
        )

    # ---------- 模型探测 ----------
    def _detect_models(self, silent=False):
        if self._detecting:
            return
        url = self.var_srv.get().strip()
        if not url:
            if not silent:
                messagebox.showwarning(APP_TITLE, "请先填写 AI 服务器地址。")
            return
        skip = bool(self.var_skipssl.get())
        self._detecting = True
        self.btn_detect.configure(state="disabled")
        self.var_conn.set("正在探测…")
        threading.Thread(target=self._detect_worker, args=(url, skip, silent), daemon=True).start()

    def _detect_worker(self, url, skip_ssl=False, silent=False):
        try:
            client = ApiClient(url, timeout=30, logger=self.logger, skip_ssl_verify=skip_ssl)
            models = client.list_models()
            self.root.after(0, self._detect_done, models, None, silent)
        except ApiError as e:
            self.root.after(0, self._detect_done, None, str(e), silent)
        except Exception as e:
            self.root.after(0, self._detect_done, None, str(e), silent)

    def _detect_done(self, models, err, silent=False):
        self._detecting = False
        self.btn_detect.configure(state="normal")
        if err:
            self.var_conn.set("连接失败")
            self.logger.error("模型探测失败：%s", err)
            if not silent:
                messagebox.showerror(APP_TITLE, "无法连接服务器或探测模型：" + chr(10) + err)
            return
        if not models:
            self.var_conn.set("已连接，但无模型")
            self.logger.warning("服务器可连接，但未返回任何模型。")
            if not silent:
                messagebox.showwarning(APP_TITLE, "服务器可连接，但未返回可用模型。")
            return
        self.cmb_model["values"] = models
        cur = self.var_model.get().strip()
        if cur in models:
            pass
        elif models:
            self.var_model.set(models[0])
        self.var_conn.set("已连接 · %d 个模型" % len(models))
        self.logger.info("模型探测成功，共 %d 个：%s", len(models), ", ".join(models))

    # ---------- 任务控制 ----------
    def _on_start(self):
        cfg = self._collect_config()
        if not cfg.input_dir or not Path(cfg.input_dir).is_dir():
            messagebox.showwarning(APP_TITLE, "请输入有效的图像目录。")
            return
        if not cfg.output_dir:
            messagebox.showwarning(APP_TITLE, "请设置文本输出目录。")
            return
        if not cfg.model:
            messagebox.showwarning(APP_TITLE, "请选择或输入识别模型。")
            return
        try:
            Path(cfg.output_dir).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_TITLE, "无法创建输出目录：%s" % e)
            return
        if not save_config(cfg):
            self.logger.warning("配置保存失败（目录不可写？），不影响本次运行。")
        # 输出目录变化后重挂日志
        self.logger = setup_logger(default_log_dir(cfg.output_dir), self.log_queue)
        self.engine.log = self.logger
        try:
            client = ApiClient(cfg.server_url, timeout=cfg.timeout, logger=self.logger,
                               skip_ssl_verify=cfg.skip_ssl_verify)
            self.engine.start(cfg.input_dir, cfg.output_dir, client, cfg, cfg.workers)
        except RuntimeError as e:
            messagebox.showwarning(APP_TITLE, str(e))
        except Exception as e:
            messagebox.showerror(APP_TITLE, "启动失败：%s" % e)

    def _on_pause(self):
        self.engine.pause()

    def _on_resume(self):
        self.engine.resume()

    def _on_stop(self):
        self.engine.stop()

    def _on_retry(self):
        try:
            self.engine.retry_failed()
        except RuntimeError as e:
            messagebox.showwarning(APP_TITLE, str(e))

    def _on_close(self):
        if self.engine.is_running:
            if not messagebox.askyesno(APP_TITLE, "任务仍在运行，确定要停止并退出吗？"):
                return
            self.engine.stop()
        save_config(self._collect_config())
        self.root.destroy()

    # ---------- 定时刷新 ----------
    def _tick(self):
        self._drain_logs()
        self._refresh_progress()
        self.root.after(400, self._tick)

    def _drain_logs(self):
        lines = []
        while True:
            try:
                lines.append(self.log_queue.get_nowait())
            except queue.Empty:
                break
        if not lines:
            return
        at_bottom = self.log_text.yview()[1] >= 0.999
        self.log_text.configure(state="normal")
        for ln in lines:
            self.log_text.insert("end", ln + chr(10))
        # 控制日志窗行数上限
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 3000:
            self.log_text.delete("1.0", "%d.0" % (line_count - 2500))
        self.log_text.configure(state="disabled")
        if at_bottom:
            self.log_text.see("end")

    def _refresh_progress(self):
        s = self.engine.snapshot()
        status = s["status"]
        self.var_status.set(s["status_zh"])
        total = s["total"]
        processed = s["processed"]
        self.progress["maximum"] = max(1, total)
        self.progress["value"] = processed
        pct = (100.0 * processed / total) if total else 0.0
        self.var_pct.set("%.1f%%" % pct)
        self.var_counts.set("完成 %d / 共 %d    失败 %d    待处理 %d"
                            % (s["done"], total, s["failed"], s["pending"]))
        self.var_time.set("已用 %s    预计剩余 %s" % (fmt_hms(s["elapsed"]), fmt_hms(s["eta"])))
        if s.get("rate", 0) > 0:
            speed = "速度 %.2f 页/分" % (s["rate"] * 60.0)
        else:
            speed = "速度 --"
        inflight = ", ".join(s["inflight"]) if s["inflight"] else "—"
        self.var_speed.set("%s    正在处理: %s" % (speed, inflight))
        self._update_buttons()

    def _update_buttons(self):
        s = self.engine.snapshot()
        status = s["status"]
        running = self.engine.is_running
        is_running_status = status in (STATUS_RUNNING, STATUS_SCANNING, STATUS_PAUSED)
        self.btn_start.configure(state="disabled" if running else "normal")
        self.btn_pause.configure(state="normal" if status == STATUS_RUNNING else "disabled")
        self.btn_resume.configure(state="normal" if status == STATUS_PAUSED else "disabled")
        self.btn_stop.configure(state="normal" if is_running_status else "disabled")
        self.btn_retry.configure(state="normal" if (not running and s["failed_available"] > 0) else "disabled")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
