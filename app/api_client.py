# -*- coding: utf-8 -*-
"""OpenAI 兼容 API 客户端：模型探测 + 图像 OCR 补全（含重试/退避/图像预处理）。"""
import base64
import json
import random
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # PIL 可选：缺失时退化为直接发送原始字节
    from PIL import Image
    _HAS_PIL = True
except Exception:
    Image = None
    _HAS_PIL = False

_MIME_BY_EXT = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
    ".tif": "image/tiff", ".tiff": "image/tiff",
}


class ApiError(Exception):
    pass


# ---- 错误分类（用于日志可读性与上下文自动适配） ----
CAT_CONTEXT = "context"
CAT_TIMEOUT = "timeout"
CAT_CONNECTION = "connection"
CAT_SERVER = "server_error"
CAT_RATE = "rate_limit"
CAT_AUTH = "auth"
CAT_NOTFOUND = "not_found"
CAT_PARAM = "param_rejected"
CAT_BADREQ = "bad_request"
CAT_NETWORK = "network"
CAT_OTHER = "other"
CAT_CERT = "cert"

_CAT_ZH = {
    CAT_CONTEXT: "上下文不足", CAT_TIMEOUT: "请求超时", CAT_CONNECTION: "连接失败",
    CAT_SERVER: "服务器内部错误", CAT_RATE: "请求被限流", CAT_AUTH: "认证失败",
    CAT_NOTFOUND: "接口/模型不存在", CAT_PARAM: "参数被拒绝",
    CAT_BADREQ: "请求无效", CAT_NETWORK: "网络错误", CAT_OTHER: "其他错误",
    CAT_CERT: "证书验证失败",
}


def cat_zh(cat):
    return _CAT_ZH.get(cat, cat)


# 上下文/token 超限判定关键词（小写子串匹配）
_CONTEXT_KEYS = (
    "context length", "context_length_exceeded", "maximum context", "max context",
    "too many tokens", "token limit", "token budget", "exceeds the context",
    "exceed the context", "exceeds the maximum", "context window", "context size",
    "prompt is too long", "input is too long", "input too long", "reduce the length",
    "requested input tokens", "longer than the maximum", "maximum tokens",
)
# 附加参数被拒判定关键词（小写子串匹配）
_PARAM_KEYS = (
    "unknown parameter", "unrecognized parameter", "invalid parameter", "unexpected parameter",
    "extra parameter", "unsupported parameter", "unknown field", "unrecognized field",
    "parameter is not supported", "invalid request parameter",
)


def _classify_http(code, err_text):
    t = (err_text or "").lower()
    if code == 400:
        if any(k in t for k in _PARAM_KEYS):
            return CAT_PARAM
        if any(k in t for k in _CONTEXT_KEYS):
            return CAT_CONTEXT
        return CAT_BADREQ
    if code in (401, 403):
        return CAT_AUTH
    if code == 404:
        return CAT_NOTFOUND
    if code == 413:
        return CAT_CONTEXT  # 请求体过大（图像太大），按缩图适配处理
    if code == 429:
        return CAT_RATE
    if code >= 500:
        return CAT_SERVER
    return CAT_OTHER


def _classify_exception(e):
    msg = str(e).lower()
    name = type(e).__name__.lower()
    if ("certificate" in msg or "cert_verify" in msg or "certificate_verify_failed" in msg
            or "sslcertverificationerror" in name):
        return CAT_CERT
    if "timed out" in msg or "timeout" in name or "timeout" in msg:
        return CAT_TIMEOUT
    if isinstance(e, urllib.error.URLError):
        reason = str(getattr(e, "reason", "")).lower()
        if "certificate" in reason or "certificate_verify_failed" in reason:
            return CAT_CERT
        if "timed out" in reason or "timeout" in reason:
            return CAT_TIMEOUT
        return CAT_CONNECTION
    if "connection" in msg or "refused" in msg or "reset" in msg or "aborted" in msg:
        return CAT_CONNECTION
    return CAT_NETWORK


def normalize_base(server_url: str) -> str:
    """把用户输入的服务器地址规整为 OpenAI 兼容根（以 /v1 结尾，无尾斜杠）。"""
    u = (server_url or "").strip().rstrip("/")
    if not u:
        raise ApiError("服务器地址为空")
    if not u.startswith(("http://", "https://")):
        u = "http://" + u
    if u.endswith("/chat/completions"):
        u = u[: -len("/chat/completions")]
    if not u.endswith("/v1"):
        u = u + "/v1"
    return u


class ApiClient:
    def __init__(self, server_url: str, timeout: int = 480, logger=None,
                 skip_ssl_verify: bool = False):
        self.base = normalize_base(server_url)
        self.timeout = timeout
        self.log = logger
        # 跳过证书验证的 SSL 上下文（自签证书的内网 HTTPS 用）；None = 系统默认严格校验
        self._ssl_ctx = None
        if skip_ssl_verify and self.base.startswith("https://"):
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                self._ssl_ctx = ctx
            except Exception:
                self._ssl_ctx = None

    def _log(self, level, msg):
        if self.log:
            getattr(self.log, level)(msg)

    # ---- 模型探测 ----
    def list_models(self):
        """返回模型 id 列表；失败抛出带可读信息的异常。"""
        url = self.base + "/models"
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=min(self.timeout, 30),
                                        context=self._ssl_ctx) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise ApiError("HTTP %d 访问 %s 失败" % (e.code, url)) from e
        except Exception as e:
            raise ApiError("无法连接 %s（%s）" % (url, e)) from e
        ids = []
        if isinstance(d, dict):
            for m in d.get("data", []) or []:
                if isinstance(m, dict) and m.get("id"):
                    ids.append(str(m["id"]))
                elif isinstance(m, str):
                    ids.append(m)
        elif isinstance(d, list):
            ids = [str(x.get("id", x)) if isinstance(x, dict) else str(x) for x in d]
        return ids

    # ---- 图像预处理 ----
    @staticmethod
    def _prepare_image(path, downscale_max: int):
        """返回 (mime, bytes)。GIF/WEBP/BMP/TIFF 转 PNG；超大图按最长边等比缩小。path 可为 str 或 Path。"""
        path = Path(path)
        ext = path.suffix.lower()
        fallback_mime = _MIME_BY_EXT.get(ext, "application/octet-stream")
        raw = path.read_bytes()
        if not _HAS_PIL:
            return fallback_mime, raw
        try:
            with Image.open(path) as im:
                im.load()
                fmt = (im.format or "").lower()
                need_convert = fmt in ("gif", "webp", "bmp", "tiff")
                w, h = im.size
                need_resize = downscale_max > 0 and max(w, h) > downscale_max
                if not need_convert and not need_resize and fmt in ("jpeg", "png", "gif"):
                    return _MIME_BY_EXT.get(ext, fallback_mime), raw
                # 需要转换/缩小：用 PIL 重新编码
                if fmt == "gif":
                    im.seek(0)
                if need_resize:
                    ratio = downscale_max / float(max(w, h))
                    im = im.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
                import io
                buf = io.BytesIO()
                if fmt in ("jpeg",) and not need_convert:
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    im.save(buf, format="JPEG", quality=90)
                    mime = "image/jpeg"
                else:
                    if im.mode == "CMYK":
                        im = im.convert("RGB")
                    im.save(buf, format="PNG")
                    mime = "image/png"
                return mime, buf.getvalue()
        except Exception:
            return fallback_mime, raw

    # 上下文自动适配参数（超限时逐级下调的下限与轮数上限）
    _MIN_MAX_TOKENS = 512
    _MIN_DOWNSCALE = 512
    _MAX_ADAPT = 10

    # ---- OCR 补全（含错误分类 + 上下文自动适配） ----
    def ocr_image(self, image_path, prompt, model, max_tokens=4000, temperature=0.0,
                  enable_thinking=True, retries=5, downscale_max=2000, auto_adapt=True):
        """对单张图像做 OCR，返回文本。失败抛 ApiError。

        容错策略（稳定性优先）：
        - 超时/连接失败/服务器5xx/限流等瞬时错误：指数退避重试（至多 retries 次）。
        - 上下文/token 超限：自动调小最大 tokens（降至 512）、再继续缩小图像（降至 512px），
          用缩小后的载荷重试，直到装下或到下限；仍失败则写明原因并提示手动调参。
        - 服务器拒绝 enable_thinking 等附加参数：自动去掉后重试一次。
        - 认证失败/接口不存在等持久错误：不再重试，直接记录。
        """
        p = Path(image_path)
        url = self.base + "/chat/completions"
        retries = max(1, int(retries))
        hard_cap = retries + self._MAX_ADAPT + 2

        _img_cache = {}

        def get_image(ds):
            if ds not in _img_cache:
                _img_cache[ds] = self._prepare_image(p, ds)
            return _img_cache[ds]

        cur_max_tokens = max(1, int(max_tokens))
        cur_downscale = int(downscale_max)
        thinking = bool(enable_thinking)
        transient_used = 0
        adapt_used = 0
        last_err = ""
        last_cat = CAT_OTHER
        loop_count = 0

        while loop_count < hard_cap:
            loop_count += 1
            mime, data = get_image(cur_downscale)
            b64 = base64.b64encode(data).decode()
            data_url = "data:%s;base64,%s" % (mime, b64)
            body = {
                "model": model,
                "temperature": temperature,
                "max_tokens": cur_max_tokens,
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ]}],
            }
            if thinking:
                body["enable_thinking"] = True
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout,
                                            context=self._ssl_ctx) as r:
                    d = json.loads(r.read().decode("utf-8", "replace"))
                return self._extract_content(d)
            except urllib.error.HTTPError as e:
                try:
                    err_text = e.read().decode("utf-8", "replace")[:500]
                except Exception:
                    err_text = ""
                last_err = "HTTP %d: %s" % (e.code, err_text or e.reason)
                last_cat = _classify_http(e.code, err_text)
                low = err_text.lower()

                # 1) 附加参数被拒（如 enable_thinking）：去掉后重试一次
                if thinking and (last_cat == CAT_PARAM or "thinking" in low):
                    thinking = False
                    self._log("warning", "[%s] %s — 服务器拒绝附加参数，去掉 enable_thinking 后重试"
                              % (cat_zh(last_cat), p.name))
                    continue

                # 2) 持久错误：重试无益
                if last_cat in (CAT_AUTH, CAT_NOTFOUND) or (last_cat == CAT_PARAM and not thinking):
                    self._log("error", "[%s] %s — %s，不再重试" % (cat_zh(last_cat), p.name, last_err))
                    break

                # 3) 上下文/token 超限
                if last_cat == CAT_CONTEXT:
                    if not auto_adapt:
                        self._log("error",
                                  "[%s] %s — 超出上下文/token 上限（自动适配已关闭，未自动调小参数）。"
                                  "请改用上下文更大的服务器，或手动调小'最大 tokens'/'缩图阈值'后重试。"
                                  % (cat_zh(last_cat), p.name))
                        break
                    adapt_used += 1
                    shrunk = self._shrink_for_context(cur_max_tokens, cur_downscale)
                    if shrunk is None:
                        self._log("error",
                                  "[%s] %s 已达适配下限（最大tokens=%d，缩图阈值=%dpx），标记该页失败。"
                                  "建议在高级设置调低'最大 tokens'或'缩图阈值'，或改用上下文更大的服务器。"
                                  % (cat_zh(last_cat), p.name, cur_max_tokens, cur_downscale))
                        break
                    cur_max_tokens, cur_downscale, desc = shrunk
                    self._log("warning", "[%s] %s — %s（当前 最大tokens=%d，缩图阈值=%dpx）"
                              % (cat_zh(last_cat), p.name, desc, cur_max_tokens, cur_downscale))
                    continue

                # 4) 瞬时错误（超时/连接/5xx/限流/其它400）：退避重试
                transient_used += 1
                if transient_used >= retries:
                    break
                delay = min(30.0, 2.0 * (2 ** (transient_used - 1))) + random.uniform(0, 1.5)
                self._log("warning", "[%s] %s 请求失败（瞬时重试 %d/%d）%s — %.1fs 后重试"
                          % (cat_zh(last_cat), p.name, transient_used, retries, last_err, delay))
                time.sleep(delay)
            except Exception as e:
                last_cat = _classify_exception(e)
                last_err = str(e)
                if last_cat == CAT_CERT:
                    self._log("error", "[%s] %s — %s。HTTPS 证书验证失败，重试无益；"
                              "若服务器使用自签证书，可在高级设置勾选“跳过 HTTPS 证书验证”。"
                              % (cat_zh(last_cat), p.name, last_err))
                    break
                transient_used += 1
                if transient_used >= retries:
                    break
                delay = min(30.0, 2.0 * (2 ** (transient_used - 1))) + random.uniform(0, 1.5)
                self._log("warning", "[%s] %s 请求失败（瞬时重试 %d/%d）%s — %.1fs 后重试"
                          % (cat_zh(last_cat), p.name, transient_used, retries, last_err, delay))
                time.sleep(delay)

        raise ApiError("OCR 失败 %s [%s]：%s" % (p.name, cat_zh(last_cat), last_err))

    def _shrink_for_context(self, cur_max_tokens, cur_downscale):
        """上下文超限时计算下一次缩减后的载荷。返回 (新max_tokens, 新downscale, 说明)；到下限返回 None。"""
        if cur_max_tokens > 1024:
            new = max(1024, cur_max_tokens // 2)
            return (new, cur_downscale, "调小最大 tokens %d -> %d" % (cur_max_tokens, new))
        if cur_downscale > self._MIN_DOWNSCALE or cur_downscale <= 0:
            if cur_downscale <= 0:
                new = 1600
                desc = "启用图像缩小（阈值 0 -> 1600px）"
            else:
                new = max(self._MIN_DOWNSCALE, int(cur_downscale * 0.7))
                desc = "继续缩小图像，缩图阈值 %d -> %dpx" % (cur_downscale, new)
            return (cur_max_tokens, new, desc)
        if cur_max_tokens > self._MIN_MAX_TOKENS:
            new = self._MIN_MAX_TOKENS
            return (new, cur_downscale, "再调小最大 tokens %d -> %d" % (cur_max_tokens, new))
        return None

    @staticmethod
    def _extract_content(d):
        """从 chat/completions 响应中稳健提取文本（兼容 content 为字符串或分段列表）。"""
        try:
            choices = d.get("choices") or []
            msg = (choices[0] or {}).get("message") or {}
            content = msg.get("content")
        except Exception:
            content = None
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for c in content:
                if isinstance(c, dict) and c.get("type") == "text" and c.get("text"):
                    parts.append(str(c["text"]))
                elif isinstance(c, str):
                    parts.append(c)
            return "\n".join(parts)
        if content is None:
            # 有些兼容服务把文本放在别处
            for k in ("text", "output", "response"):
                if isinstance(d.get(k), str):
                    return d[k]
        return ""
