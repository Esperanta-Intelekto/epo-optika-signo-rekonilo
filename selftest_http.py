# -*- coding: utf-8 -*-
"""HTTP 集成自测：用本地 mock OpenAI 服务器验证 ApiClient 完整请求链路。
不触碰真实推理引擎（避免干扰正在运行的主流水线 / 引发 llama-swap 换模）。"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.api_client import ApiClient

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + (("  | " + str(detail)) if detail else ""))


STATE = {"fail_next": False, "last_req": None, "post_count": 0}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("/models"):
            self._send(200, {"data": [{"id": "mock-model-a"}, {"id": "mock-model-b"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        STATE["post_count"] += 1
        length = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            req = {}
        STATE["last_req"] = req
        if STATE["fail_next"]:
            STATE["fail_next"] = False
            self._send(500, {"error": "mock internal error"})
            return
        self._send(200, {"choices": [{"message": {"content": "MOCK_OCR_OK"}}]})


server = HTTPServer(("127.0.0.1", 0), Handler)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

try:
    client = ApiClient("http://127.0.0.1:%d" % port, timeout=10)

    # 1) 模型探测
    models = client.list_models()
    check("http_models", models == ["mock-model-a", "mock-model-b"], str(models))

    # 2) 生成一张小测试图
    tmp = tempfile.mkdtemp(prefix="ocrhttp_")
    img = os.path.join(tmp, "t.png")
    try:
        from PIL import Image
        Image.new("RGB", (60, 40), (120, 130, 140)).save(img, format="PNG")
    except Exception:
        with open(img, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")

    # 3) OCR happy path：验证请求体结构 + 响应解析
    STATE["post_count"] = 0
    res = client.ocr_image(img, "TESTPROMPT", "mock-model-a",
                           max_tokens=123, temperature=0.0, enable_thinking=True,
                           retries=1, downscale_max=0)
    check("http_result", res == "MOCK_OCR_OK", res)
    req = STATE["last_req"] or {}
    check("http_req_model", req.get("model") == "mock-model-a")
    check("http_req_maxtokens", req.get("max_tokens") == 123)
    check("http_req_thinking", req.get("enable_thinking") is True)
    has_img = False
    try:
        for part in req["messages"][0]["content"]:
            if part.get("type") == "image_url" and part["image_url"]["url"].startswith("data:image/png;base64,"):
                has_img = True
    except Exception:
        pass
    check("http_req_image", has_img)
    check("http_req_prompt", req["messages"][0]["content"][0]["text"] == "TESTPROMPT")

    # 4) 500 重试：首次失败，重试应成功
    STATE["fail_next"] = True
    STATE["post_count"] = 0
    t0 = time.time()
    res2 = client.ocr_image(img, "P", "mock-model-a", retries=3, downscale_max=0)
    check("http_retry_recovered", res2 == "MOCK_OCR_OK", res2)
    check("http_retry_attempts", STATE["post_count"] == 2, "posts=%d" % STATE["post_count"])

    # 5) enable_thinking=False 时不应携带该参数
    client.ocr_image(img, "P", "mock-model-b", enable_thinking=False, retries=1, downscale_max=0)
    check("http_no_thinking_param", "enable_thinking" not in (STATE["last_req"] or {}))
finally:
    server.shutdown()

print("")
print("RESULT: PASS=%d FAIL=%d" % (len(PASS), len(FAIL)))
if FAIL:
    print("FAILED:", ", ".join(FAIL))
sys.exit(1 if FAIL else 0)
