# -*- coding: utf-8 -*-
"""生成 assets/app.ico（黑白棋盘 + 蓝色块，和旧脚本托盘图标同风格）。"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "app.ico")


def build(size=64):
    img = Image.new("RGB", (size, size), "black")
    d = ImageDraw.Draw(img)
    h = size // 2
    d.rectangle((h, 0, size, h), fill="white")
    d.rectangle((0, h, h, size), fill="white")
    d.rectangle((size // 4, size // 4, size * 3 // 4, size * 3 // 4), fill=(0, 128, 255))
    return img


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    build().save(OUT, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon ->", OUT)


if __name__ == "__main__":
    main()
