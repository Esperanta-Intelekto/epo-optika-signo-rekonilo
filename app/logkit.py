# -*- coding: utf-8 -*-
"""日志系统：文件（轮转）+ GUI 队列 双通道。"""
import logging
import os
import queue
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "epo-optika-signo-rekognilo"


class QueueHandler(logging.Handler):
    """把日志行推入队列，供 GUI 主线程定时取用（线程安全、非阻塞）。"""

    def __init__(self, q: "queue.Queue[str]"):
        super().__init__()
        self.q = q

    def emit(self, record):
        try:
            self.q.put_nowait(self.format(record))
        except Exception:
            pass


def setup_logger(log_dir: str, gui_queue: "queue.Queue[str] | None" = None) -> logging.Logger:
    """初始化并返回全局 logger。重复调用安全（先清空旧 handler）。"""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(log_dir, exist_ok=True)
        fh = RotatingFileHandler(
            os.path.join(log_dir, "epo-optika-signo-rekognilo.log"),
            maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8",
        )
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        pass  # 日志目录不可写时不致命，继续用 GUI 通道
    if gui_queue is not None:
        qh = QueueHandler(gui_queue)
        qh.setFormatter(fmt)
        logger.addHandler(qh)
    logger.propagate = False
    return logger


def default_log_dir(output_dir: str) -> str:
    """日志默认放在输出目录下的 logs 子目录；输出目录为空则放程序目录 logs。"""
    if output_dir:
        return str(Path(output_dir) / "logs")
    return str(Path(__file__).resolve().parent.parent / "logs")
