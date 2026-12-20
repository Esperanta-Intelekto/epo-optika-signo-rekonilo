# -*- coding: utf-8 -*-
"""图像扫描与输出路径映射：递归收集图像，镜像相对路径生成 .txt 目标。"""
import os
from pathlib import Path
from .config import IMAGE_EXTS


def scan_images(input_dir: str, exts=IMAGE_EXTS):
    """递归扫描目录下的图像文件，返回按相对路径排序的 Path 列表。"""
    root = Path(input_dir)
    ext_set = {e.lower() for e in exts}
    out = []
    if not root.is_dir():
        return out
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            p = Path(dirpath) / fn
            if p.suffix.lower() in ext_set:
                out.append(p)
    out.sort(key=lambda p: str(p).lower())
    return out


def map_output(input_dir: str, output_dir: str, src: Path) -> Path:
    """src 相对 input_dir 的路径镜像到 output_dir。

    输出名 = 原文件名（含扩展名）+ ".txt"，例如 img5.jpg -> img5.jpg.txt。
    保留扩展名可避免同目录同名不同扩展（如 a.jpg 与 a.png）映射到同一目标
    而互相覆盖、续传误跳过的问题。"""
    rel = src.relative_to(Path(input_dir))
    return Path(output_dir) / rel.parent / (rel.name + ".txt")


def build_tasks(input_dir: str, output_dir: str, exts=IMAGE_EXTS):
    """返回 [(src_path, out_path), ...]，按相对路径排序。"""
    return [(s, map_output(input_dir, output_dir, s)) for s in scan_images(input_dir, exts)]
