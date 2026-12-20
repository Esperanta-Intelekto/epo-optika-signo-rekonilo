# -*- coding: utf-8 -*-
"""核心逻辑自测（不联网、不开 GUI）：扫描映射 / 引擎暂停续传与失败隔离 / 图像预处理 / 响应解析。"""
import logging
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.scanner import build_tasks, scan_images
from app.engine import OcrEngine, fmt_hms
from app.api_client import ApiClient, normalize_base, ApiError

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + (("  | " + str(detail)) if detail else ""))


def quiet_logger():
    lg = logging.getLogger("selftest")
    lg.setLevel(logging.CRITICAL)
    lg.handlers = [logging.NullHandler()]
    lg.propagate = False
    return lg


def wait_idle(engine, timeout=20):
    t0 = time.time()
    while engine.is_running and time.time() - t0 < timeout:
        time.sleep(0.05)
    return not engine.is_running


TMP = tempfile.mkdtemp(prefix="ocrst_")


def fresh_inputs(name, n=6):
    """创建全新的输入目录（n 个 dummy .jpg）与配套输出目录路径。"""
    indir = os.path.join(TMP, name + "_in")
    os.makedirs(indir, exist_ok=True)
    for i in range(n):
        with open(os.path.join(indir, "p%d.jpg" % i), "wb") as f:
            f.write(b"x")
    outdir = os.path.join(TMP, name + "_out")
    return indir, outdir


class MockClient:
    def __init__(self, fail_names=None, delay=0.01):
        self.fail_names = set(fail_names or [])
        self.delay = delay
        self.calls = 0
        self._attempts = {}

    def ocr_image(self, path, prompt, model, **kw):
        self.calls += 1
        time.sleep(self.delay)
        name = os.path.basename(path)
        self._attempts[name] = self._attempts.get(name, 0) + 1
        # 仅首次尝试失败（模拟瞬时故障），重试应成功——与生产中"重试沿用同一客户端"一致
        if name in self.fail_names and self._attempts[name] == 1:
            raise ApiError("mock failure")
        return "TEXT:" + name


class FakeConfig:
    prompt = "P"
    model = "m"
    max_tokens = 100
    temperature = 0.0
    enable_thinking = True
    retries = 1
    downscale_max = 0


LG = quiet_logger()

# ---------- normalize_base ----------
check("nb_plain", normalize_base("http://127.0.0.1:1234") == "http://127.0.0.1:1234/v1")
check("nb_v1", normalize_base("http://host:8080/v1") == "http://host:8080/v1")
check("nb_v1_slash", normalize_base("http://host:8080/v1/") == "http://host:8080/v1")
check("nb_no_scheme", normalize_base("localhost:9000") == "http://localhost:9000/v1")
check("nb_chat", normalize_base("http://h/v1/chat/completions") == "http://h/v1")

# ---------- fmt_hms ----------
check("hms0", fmt_hms(0) == "0:00:00")
check("hms_none", fmt_hms(None) == "--:--:--")
check("hms3661", fmt_hms(3661) == "1:01:01")

# ---------- scanner ----------
indir_s = os.path.join(TMP, "scan_in")
os.makedirs(os.path.join(indir_s, "sub"))
for rel in ["a.jpg", "b.png", os.path.join("sub", "c.gif"), "e.webp"]:
    with open(os.path.join(indir_s, rel), "wb") as f:
        f.write(b"x")
with open(os.path.join(indir_s, "d.txt"), "wb") as f:
    f.write(b"y")
outdir_s = os.path.join(TMP, "scan_out")
imgs = scan_images(indir_s)
check("scan_count", len(imgs) == 4, "found=%d" % len(imgs))
check("scan_ignores_txt", not any(p.suffix == ".txt" for p in imgs))
tasks = build_tasks(indir_s, outdir_s)
tmap = {os.path.basename(s): str(o) for s, o in tasks}
check("map_a", tmap.get("a.jpg", "").endswith(os.path.join("a.jpg.txt")))
check("map_sub_c", (os.path.join("sub", "c.gif.txt") in tmap.get("c.gif", "")))
# 同名不同扩展冲突回归：dup.jpg 与 dup.png 必须映射到互不相同的输出
indir_c = os.path.join(TMP, "collision_in")
os.makedirs(indir_c, exist_ok=True)
for rel in ["dup.jpg", "dup.png"]:
    with open(os.path.join(indir_c, rel), "wb") as f:
        f.write(b"x")
ctasks = build_tasks(indir_c, os.path.join(TMP, "collision_out"))
cmap = {os.path.basename(s): str(o) for s, o in ctasks}
check("collision_distinct",
      cmap.get("dup.jpg") != cmap.get("dup.png")
      and cmap.get("dup.jpg", "").endswith(os.path.join("dup.jpg.txt"))
      and cmap.get("dup.png", "").endswith(os.path.join("dup.png.txt")),
      "jpg->%s | png->%s" % (cmap.get("dup.jpg"), cmap.get("dup.png")))

# ---------- 引擎 1：全部成功 ----------
i1, o1 = fresh_inputs("t1")
eng = OcrEngine(LG)
eng.start(i1, o1, MockClient(), FakeConfig(), n_workers=2)
check("run1_started", wait_idle(eng))
s = eng.snapshot()
check("run1_done6", s["done"] == 6 and s["failed"] == 0, "done=%d failed=%d" % (s["done"], s["failed"]))
check("run1_status", s["status"] == "done", s["status"])
check("run1_output_exists", os.path.exists(os.path.join(o1, "p0.jpg.txt")))

# ---------- 引擎 2：断点续传 ----------
os.remove(os.path.join(o1, "p0.jpg.txt"))
os.remove(os.path.join(o1, "p3.jpg.txt"))
mc2 = MockClient()
eng.start(i1, o1, mc2, FakeConfig(), n_workers=2)
check("run2_started", wait_idle(eng))
check("run2_only_redo2", mc2.calls == 2, "calls=%d" % mc2.calls)
check("run2_done6", eng.snapshot()["done"] == 6)

# ---------- 引擎 3：失败隔离 + 重试（全新目录） ----------
i3, o3 = fresh_inputs("t3")
mc3 = MockClient(fail_names=["p1.jpg", "p4.jpg"])
eng.start(i3, o3, mc3, FakeConfig(), n_workers=2)
check("run3_started", wait_idle(eng))
s = eng.snapshot()
check("run3_failed2", s["failed"] == 2, "failed=%d" % s["failed"])
check("run3_done4", s["done"] == 4, "done=%d" % s["done"])
check("run3_failed_avail", s["failed_available"] == 2)
n = eng.retry_failed()
check("retry_queued2", n == 2)
check("run4_started", wait_idle(eng))
s = eng.snapshot()
check("run4_all_done", s["done"] == 6 and s["failed"] == 0, "done=%d failed=%d" % (s["done"], s["failed"]))

# ---------- 引擎 4：暂停 / 继续（全新目录，慢 mock） ----------
i4, o4 = fresh_inputs("t4")
mc5 = MockClient(delay=0.2)
eng.start(i4, o4, mc5, FakeConfig(), n_workers=1)
time.sleep(0.5)
eng.pause()
check("pause_status", eng.snapshot()["status"] == "paused", eng.snapshot()["status"])
time.sleep(0.3)  # 优雅暂停：等在途页完成后再读数
done_at_pause = eng.snapshot()["done"]
time.sleep(0.5)
check("pause_halts", eng.snapshot()["done"] == done_at_pause, "done moved")
eng.resume()
check("run5_started", wait_idle(eng))
check("run5_done6", eng.snapshot()["done"] == 6, "done=%d" % eng.snapshot()["done"])

# ---------- 引擎 5：停止（全新目录，慢 mock） ----------
i5, o5 = fresh_inputs("t5")
mc6 = MockClient(delay=0.3)
eng.start(i5, o5, mc6, FakeConfig(), n_workers=1)
time.sleep(0.35)
eng.stop()
check("stop_started", wait_idle(eng, timeout=10))
check("stop_status", eng.snapshot()["status"] in ("stopped", "done"), eng.snapshot()["status"])

# ---------- 图像预处理（PIL） ----------
try:
    from PIL import Image
    import io as _io
    gif_path = os.path.join(TMP, "real.gif")
    Image.new("RGB", (40, 30), (200, 30, 30)).save(gif_path, format="GIF")
    mime, data = ApiClient._prepare_image(gif_path, 0)
    check("prep_gif_to_png", mime == "image/png" and data[1:4] == b"PNG", "mime=%s" % mime)

    big_path = os.path.join(TMP, "big.png")
    Image.new("RGB", (3000, 2000), (10, 20, 30)).save(big_path, format="PNG")
    mime2, data2 = ApiClient._prepare_image(big_path, 1000)
    im2 = Image.open(_io.BytesIO(data2))
    check("prep_downscale", max(im2.size) == 1000, "size=%s" % (im2.size,))

    jpg_path = os.path.join(TMP, "ok.jpg")
    Image.new("RGB", (100, 80), (1, 2, 3)).save(jpg_path, format="JPEG")
    mime3, data3 = ApiClient._prepare_image(jpg_path, 2000)
    check("prep_jpeg_passthrough", mime3 == "image/jpeg", "mime=%s" % mime3)

    # str 入参也应工作（健壮性）
    mime4, _ = ApiClient._prepare_image(str(gif_path), 0)
    check("prep_str_input", mime4 == "image/png", "mime=%s" % mime4)
except Exception as e:
    check("prep_block", False, repr(e))

# ---------- 响应解析 ----------
check("ext_str", ApiClient._extract_content({"choices": [{"message": {"content": "hi"}}]}) == "hi")
check("ext_list", ApiClient._extract_content({"choices": [{"message": {"content": [
    {"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}]}) == "a" + chr(10) + "b")
check("ext_none", ApiClient._extract_content({"choices": [{"message": {"content": None}}]}) == "")
check("ext_empty", ApiClient._extract_content({}) == "")

print("")
print("RESULT: PASS=%d FAIL=%d" % (len(PASS), len(FAIL)))
if FAIL:
    print("FAILED:", ", ".join(FAIL))
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if FAIL else 0)
