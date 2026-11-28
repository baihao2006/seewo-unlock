# -*- coding: utf-8 -*-
"""Liquid Glass 应用与托盘图标生成器（纯 Pillow 超采样渲染，无紫调）。"""
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def _shield_points(cx: float, cy: float, w: float, h: float):
    top = cy - h * 0.48
    mid = cy + h * 0.04
    bot = cy + h * 0.50
    hw = w * 0.50
    return [
        (cx, top),
        (cx + hw * 0.92, top + h * 0.14),
        (cx + hw * 0.88, mid),
        (cx + hw * 0.54, cy + h * 0.34),
        (cx, bot),
        (cx - hw * 0.54, cy + h * 0.34),
        (cx - hw * 0.88, mid),
        (cx - hw * 0.92, top + h * 0.14),
    ]


def build_icon_image(size: int = 256, status: str | None = None) -> Image.Image:
    """生成钛灰蓝海 Liquid Glass 盾锁图标（支持可选状态角标）。"""
    S = 512
    pad = 24
    inner = S - pad * 2
    radius = int(inner * 0.245)

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # 1. 钛黑曜石-深海蓝基底
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    for y in range(pad, S - pad):
        t = (y - pad) / max(1, inner)
        r = int(12 + 8 * t)
        g = int(19 + 13 * t)
        b = int(31 + 19 * t)
        td.line([(pad, y), (S - pad, y)], fill=(r, g, b, 250))

    # 克制的冷蓝-冰雾内部折射光斑（不含紫/薰衣草色）
    orbs = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    od = ImageDraw.Draw(orbs)
    od.ellipse((pad - 30, pad - 20, pad + 300, pad + 290), fill=(10, 132, 255, 118))
    od.ellipse((pad + 140, pad + 150, S - pad + 40, S - pad + 40), fill=(56, 189, 248, 86))
    od.ellipse((pad + 170, pad + 20, S - pad + 10, pad + 250), fill=(148, 210, 242, 62))
    orbs = orbs.filter(ImageFilter.GaussianBlur(68))
    tile = Image.alpha_composite(tile, orbs)

    # 极克制的左上微薄光学高光（非塑料半圆块）
    wash = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wash)
    wd.rectangle((pad, pad, S - pad, pad + int(inner * 0.22)), fill=(255, 255, 255, 18))
    wash = wash.filter(ImageFilter.GaussianBlur(28))
    tile = Image.alpha_composite(tile, wash)

    mask_full = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask_full).rounded_rectangle((pad, pad, S - pad, S - pad), radius=radius, fill=255)
    tile.putalpha(ImageChops.multiply(tile.getchannel("A"), mask_full))

    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (pad + 2, pad + 10, S - pad - 2, S - pad + 10), radius=radius, fill=(4, 8, 16, 128)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas = Image.alpha_composite(canvas, tile)

    # 2. 135° 方向性玻璃倒角边缘光
    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        (pad + 1, pad + 1, S - pad - 1, S - pad - 1),
        radius=radius, outline=(255, 255, 255, 130), width=4,
    )
    rim_grad = Image.new("L", (S, S), 0)
    rgd = ImageDraw.Draw(rim_grad)
    for y in range(S):
        alpha_v = int(235 - 175 * (y / S))
        rgd.line([(0, y), (S, y)], fill=max(42, alpha_v))
    rim.putalpha(ImageChops.multiply(rim.getchannel("A"), rim_grad))
    canvas = Image.alpha_composite(canvas, rim)

    # 3. 中心图腾：冷白玻璃盾牌 + 开启锁环
    cx, cy = S / 2.0, S / 2.0 + 4
    pts = _shield_points(cx, cy, 240, 272)

    halo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(halo).polygon(pts, fill=(56, 189, 248, 96))
    halo = halo.filter(ImageFilter.GaussianBlur(28))
    canvas = Image.alpha_composite(canvas, halo)

    shield = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shield).polygon(pts, fill=(232, 244, 255, 42), outline=(242, 248, 255, 240), width=10)
    canvas = Image.alpha_composite(canvas, shield)

    glyph = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glyph)

    bw, bh = 96, 76
    bx1, by1 = cx - bw / 2, cy + 6
    bx2, by2 = cx + bw / 2, by1 + bh

    arc_box = (cx - 32, by1 - 62, cx + 48, by1 + 16)
    gd.arc(arc_box, start=182, end=330, fill=(104, 216, 255, 255), width=15)
    gd.line([(cx - 32, by1 - 24), (cx - 32, by1 + 10)], fill=(104, 216, 255, 255), width=15)

    gd.rounded_rectangle((bx1, by1, bx2, by2), radius=18, fill=(246, 250, 255, 246))

    kr = 11
    kcx, kcy = cx, (by1 + by2) / 2 - 4
    gd.ellipse((kcx - kr, kcy - kr, kcx + kr, kcy + kr), fill=(15, 36, 62, 248))
    gd.rounded_rectangle((kcx - 5, kcy + 4, kcx + 5, kcy + 23), radius=4, fill=(15, 36, 62, 248))

    canvas = Image.alpha_composite(canvas, glyph)

    # 4. 托盘状态角标
    if status:
        palette = {
            "safe": (48, 209, 88, 255),
            "alert": (255, 69, 58, 255),
            "working": (10, 132, 255, 255),
        }
        dot_color = palette.get(status)
        if dot_color:
            dx, dy, dr = S - 88, S - 88, 54
            dot_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            dd = ImageDraw.Draw(dot_layer)
            dd.ellipse((dx - dr - 10, dy - dr - 10, dx + dr + 10, dy + dr + 10), fill=(12, 18, 28, 242))
            dd.ellipse((dx - dr, dy - dr, dx + dr, dy + dr), fill=dot_color)
            canvas = Image.alpha_composite(canvas, dot_layer)

    if size != S:
        return canvas.resize((size, size), Image.Resampling.LANCZOS)
    return canvas
