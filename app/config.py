# -*- coding: utf-8 -*-
"""配置模型与持久化（JSON）。 portable：优先写在程序所在目录，失败回退 %APPDATA%。"""
import json
import os
import sys
from dataclasses import dataclass, asdict, fields, MISSING
from pathlib import Path

APP_NAME = "epo-optika-signo-rekognilo"

# 通用 OCR 提示词：逐字转录、保持阅读顺序、不翻译不评论；无正文时输出 [IMAGE] 行。
DEFAULT_PROMPT = (
    "You are a professional OCR engine. Transcribe ALL text visible in this image verbatim, "
    "preserving the original reading order, headings, column breaks and paragraph breaks. "
    "Do not translate, do not summarize, do not add commentary or descriptions. "
    "Output plain text only. If the image contains no readable body text, output a single line "
    "starting with [IMAGE] followed by a very short description."
)

# 支持识别的图像扩展名（小写，含点）。
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff")


@dataclass
class Config:
    input_dir: str = ""
    output_dir: str = ""
    server_url: str = "http://127.0.0.1:1234"
    model: str = ""
    workers: int = 2
    prompt: str = DEFAULT_PROMPT
    enable_thinking: bool = True
    max_tokens: int = 4000
    temperature: float = 0.0
    timeout: int = 480
    retries: int = 5
    # 最长边超过该像素则等比缩小后再送识别（降低超大图导致的失败）；0 表示不缩小。
    downscale_max: int = 2000
    # 上下文/token 超限时是否自动调小 max_tokens/缩图并重试；关闭则超限页直接失败（避免误判降级质量）。
    auto_adapt: bool = True
    # 跳过 HTTPS 证书验证（自签证书的内网服务器用；默认关闭，保持严格校验）
    skip_ssl_verify: bool = False


def _program_dir() -> Path:
    """程序所在目录：冻结(exe)时用 exe 目录，否则用本文件上上级。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def config_path() -> Path:
    """返回可写的配置文件路径；程序目录不可写时回退 %APPDATA%。"""
    primary = _program_dir() / "config.json"
    try:
        primary.parent.mkdir(parents=True, exist_ok=True)
        # 试写探测可写性
        probe = primary.parent / (".write_test_%d" % os.getpid())
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return primary
    except OSError:
        appdata = os.environ.get("APPDATA") or str(Path.home())
        fallback = Path(appdata) / APP_NAME / "config.json"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        return fallback


def load_config() -> Config:
    """读取配置；缺省/损坏时返回默认值（坏文件改名备份，不静默丢失）。"""
    p = config_path()
    cfg = Config()
    if not p.exists():
        return cfg
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        try:
            p.rename(p.with_suffix(".corrupt.json"))
        except OSError:
            pass
        return cfg
    known = {f.name for f in fields(Config)}
    for k, v in raw.items():
        if k in known:
            try:
                setattr(cfg, k, v)
            except Exception:
                pass
    return cfg


def save_config(cfg: Config) -> bool:
    """保存配置；成功返回 True。"""
    try:
        p = config_path()
        p.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False
