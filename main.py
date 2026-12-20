# -*- coding: utf-8 -*-
"""epo-optika-signo-rekognilo 程序入口。源码运行与 PyInstaller 冻结运行均可。"""
import os
import sys


def _bootstrap():
    """确保 app 包可导入：冻结时用解包目录，源码时用脚本目录。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    if base not in sys.path:
        sys.path.insert(0, base)


_bootstrap()

from app.gui import main  # noqa: E402  (须在 _bootstrap 之后导入)

if __name__ == "__main__":
    main()
