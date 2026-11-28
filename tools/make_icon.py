# -*- coding: utf-8 -*-
"""生成 Liquid Glass 风格的 assets/app.ico 与 assets/app-icon.png。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from seewo_unlock.ui.icon import build_icon_image  # noqa: E402

OUT_ICO = os.path.join(ROOT, "assets", "app.ico")
OUT_PNG = os.path.join(ROOT, "assets", "app-icon.png")


def build(size=256):
    return build_icon_image(size=size)


def main():
    os.makedirs(os.path.dirname(OUT_ICO), exist_ok=True)
    img256 = build_icon_image(size=256)
    img256.save(
        OUT_ICO,
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    img256.save(OUT_PNG)
    print("icon ->", OUT_ICO)
    print("png  ->", OUT_PNG)


if __name__ == "__main__":
    main()
