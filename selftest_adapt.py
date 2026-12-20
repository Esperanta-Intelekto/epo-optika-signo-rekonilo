# -*- coding: utf-8 -*-
"""上下文自动适配 + 错误分类 自测（mock 服务器，不触碰真实引擎）。"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.api_client import ApiClient, ApiError

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + (("  | " + str(detail)) if detail else ""))


# ---------- 单元：_shrink_for_context ----------
c = ApiClient("http://x")
check("shrink_mt_4000", c._shrink_for_context(4000, 2000)[:2] == (2000, 2000), c._shrink_for_context(4000, 2000))
check("shrink_mt_2000", c._shrink_for_context(2000, 2000)[:2] == (1024, 2000), c._shrink_for_context(2000, 2000))
check("shrink_img", c._shrink_for_context(1024, 2000)[:2] == (1024, 1400), c._shrink_for_context(1024, 2000))
check("shrink_mt_floor", c._shrink_for_context(1024, 512)[:2] == (512, 512), c._shrink_for_context(1024, 512))
check("shrink_none", c._shrink_for_context(512, 512) is None, c._shrink_for_context(512, 512))
check("shrink_ds0", c._shrink_for_context(800, 0)[:2] == (800, 1600), c._shrink_for_context(800, 0))

# ---------- mock 服务器 ----------
STATE = {"mode": "ok", "fail_times": 0, "requests": []}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n).decode("utf-8"))
        STATE["requests"].append(req)
        mode = STATE["mode"]
        if mode == "context_if_big_mt":
            if req.get("max_tokens", 0) > 1024:
                self._send(400, {"error": {"message": "This model maximum context length is 4096 tokens, reduce it",
                                           "code": "context_length_exceeded"}})
                return
            self._send(200, {"choices": [{"message": {"content": "OK_SMALL_MT"}}]})
            return
        if mode == "thinking_reject":
            if "enable_thinking" in req:
                self._send(400, {"error": {"message": "Unknown parameter: enable_thinking"}})
                return
            self._send(200, {"choices": [{"message": {"content": "OK_NOTHINK"}}]})
            return
        if mode == "fail_then_ok":
            if STATE["fail_times"] > 0:
                STATE["fail_times"] -= 1
                self._send(500, {"error": "internal"})
                return
            self._send(200, {"choices": [{"message": {"content": "OK_AFTER_RETRY"}}]})
            return
        if mode == "auth":
            self._send(401, {"error": {"message": "invalid api key"}})
            return
        self._send(200, {"choices": [{"message": {"content": "OK"}}]})


srv = HTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % port

tmp = tempfile.mkdtemp(prefix="ocradapt_")
img = os.path.join(tmp, "t.png")
try:
    from PIL import Image
    Image.new("RGB", (60, 40), (10, 20, 30)).save(img, format="PNG")
except Exception:
    with open(img, "wb") as f:
        f.write(b"png")

cli = ApiClient(base, timeout=10)

# 场景1：上下文超限 -> 自动调小 max_tokens 直至装下
STATE["mode"] = "context_if_big_mt"; STATE["requests"] = []
res = cli.ocr_image(img, "P", "m", max_tokens=4000, retries=3, downscale_max=2000)
check("adapt_result", res == "OK_SMALL_MT", res)
mts = [r.get("max_tokens") for r in STATE["requests"]]
check("adapt_mt_sequence", mts == [4000, 2000, 1024], mts)

# 场景2：enable_thinking 被拒 -> 去掉后重试成功
STATE["mode"] = "thinking_reject"; STATE["requests"] = []
res = cli.ocr_image(img, "P", "m", max_tokens=100, enable_thinking=True, retries=2, downscale_max=0)
check("think_fallback", res == "OK_NOTHINK", res)
check("think_dropped", "enable_thinking" not in STATE["requests"][-1], list(STATE["requests"][-1].keys()))

# 场景3：500 瞬时错误 -> 退避重试后成功
STATE["mode"] = "fail_then_ok"; STATE["fail_times"] = 1; STATE["requests"] = []
res = cli.ocr_image(img, "P", "m", max_tokens=100, retries=3, downscale_max=0)
check("retry_500", res == "OK_AFTER_RETRY", res)
check("retry_500_attempts", len(STATE["requests"]) == 2, len(STATE["requests"]))

# 场景4：401 认证失败 -> 不重试，错误信息含分类
STATE["mode"] = "auth"; STATE["requests"] = []
try:
    cli.ocr_image(img, "P", "m", max_tokens=100, retries=5, downscale_max=0)
    check("auth_raises", False, "未抛异常")
except ApiError as e:
    check("auth_raises", "认证失败" in str(e), str(e))
check("auth_no_retry", len(STATE["requests"]) == 1, len(STATE["requests"]))

srv.shutdown()
print("")
print("RESULT: PASS=%d FAIL=%d" % (len(PASS), len(FAIL)))
if FAIL:
    print("FAILED:", ", ".join(FAIL))
sys.exit(1 if FAIL else 0)
