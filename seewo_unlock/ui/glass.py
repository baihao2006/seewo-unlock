# -*- coding: utf-8 -*-
"""Liquid Glass 表面渲染引擎（中性矿物灰蓝与瓷白配色，零紫调、无塑料反光块）。"""
from collections import OrderedDict
import random

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

THEMES = {
    "dark": {
        "name": "dark",
        "label": "深色",
        "win_bg": "#0B0F16",
        "base_top": (11, 15, 22),
        "base_bot": (16, 22, 32),
        "orbs_calm": [
            ((0.18, 0.22, 0.36), (28, 92, 168, 76)),
            ((0.78, 0.22, 0.34), (48, 158, 204, 52)),
            ((0.50, 0.78, 0.42), (32, 118, 178, 48)),
            ((0.86, 0.80, 0.28), (94, 132, 172, 36)),
        ],
        "orbs_alert": [
            ((0.20, 0.24, 0.34), (218, 68, 76, 76)),
            ((0.76, 0.22, 0.34), (214, 132, 42, 48)),
            ((0.50, 0.78, 0.40), (36, 108, 168, 52)),
            ((0.86, 0.80, 0.28), (94, 132, 172, 34)),
        ],
        "orbs_working": [
            ((0.18, 0.22, 0.34), (10, 132, 255, 86)),
            ((0.78, 0.24, 0.34), (48, 209, 88, 58)),
            ((0.50, 0.78, 0.40), (56, 189, 248, 52)),
            ((0.86, 0.80, 0.28), (94, 132, 172, 36)),
        ],
        "card_fill": (26, 33, 45, 132),
        "card_fill_elevated": (33, 42, 57, 148),
        "card_fill_well": (14, 19, 28, 150),
        "rim_top": (255, 255, 255, 68),
        "rim_bot": (148, 176, 212, 22),
        "wash_alpha": 12,
        "shadow_color": (3, 6, 12, 120),
        "dwm_border": (52, 66, 88),
        "text_primary": "#F5F7FA",
        "text_secondary": "#9EA9BA",
        "text_muted": "#66748A",
        "accent": "#0A84FF",
        "accent_soft": "#5AC8FA",
        "emerald": "#30D158",
        "amber": "#FF9F0A",
        "coral": "#FF453A",
        "slate": "#94A3B8",
        "terminal_bg": (12, 17, 26, 175),
        "scrollbar_track": "#1A2230",
        "scrollbar_thumb": "#4E5D75",
        "divider": "#263143",
    },
    "light": {
        "name": "light",
        "label": "浅色",
        "win_bg": "#EEF2F7",
        "base_top": (242, 245, 249),
        "base_bot": (229, 236, 244),
        "orbs_calm": [
            ((0.18, 0.22, 0.34), (120, 196, 242, 78)),
            ((0.78, 0.22, 0.36), (170, 214, 236, 66)),
            ((0.50, 0.78, 0.42), (144, 218, 204, 54)),
            ((0.86, 0.80, 0.28), (186, 214, 236, 54)),
        ],
        "orbs_alert": [
            ((0.20, 0.24, 0.34), (242, 114, 124, 72)),
            ((0.76, 0.22, 0.34), (244, 182, 108, 56)),
            ((0.50, 0.78, 0.40), (144, 204, 236, 56)),
            ((0.86, 0.80, 0.28), (186, 214, 236, 48)),
        ],
        "orbs_working": [
            ((0.18, 0.22, 0.34), (88, 178, 248, 86)),
            ((0.78, 0.24, 0.34), (110, 218, 174, 68)),
            ((0.50, 0.78, 0.40), (144, 210, 240, 56)),
            ((0.86, 0.80, 0.28), (186, 214, 236, 48)),
        ],
        "card_fill": (255, 255, 255, 168),
        "card_fill_elevated": (255, 255, 255, 196),
        "card_fill_well": (226, 233, 242, 140),
        "rim_top": (255, 255, 255, 230),
        "rim_bot": (152, 174, 200, 74),
        "wash_alpha": 24,
        "shadow_color": (24, 42, 72, 34),
        "dwm_border": (190, 206, 224),
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#748398",
        "accent": "#007AFF",
        "accent_soft": "#0284C7",
        "emerald": "#1F9D55",
        "amber": "#C67D00",
        "coral": "#D9304F",
        "slate": "#64748B",
        "terminal_bg": (248, 250, 253, 206),
        "scrollbar_track": "#DCE4EE",
        "scrollbar_thumb": "#94A5BA",
        "divider": "#CFD9E5",
    },
}


def _aa_rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    s = 2
    mw, mh = max(2, w * s), max(2, h * s)
    r = max(1, min(radius * s, min(mw, mh) // 2))
    mask = Image.new("L", (mw, mh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mw - 1, mh - 1), radius=r, fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _directional_rim(w: int, h: int, radius: int, top_rgba, bot_rgba, width: int = 1) -> Image.Image:
    """135° 方向性玻璃边缘光：左上清晰白边，向右下柔和过渡并在底缘略微回亮。"""
    s = 2
    mw, mh = w * s, h * s
    r = max(2, min(radius * s, min(mw, mh) // 2))
    border = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle(
        (0, 0, mw - 1, mh - 1), radius=r, outline=(255, 255, 255, 255), width=max(2, width * s)
    )

    grad = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    tr, tg, tb, ta = top_rgba
    br, bg, bb, ba = bot_rgba
    for y in range(mh):
        t = y / max(1, mh - 1)
        k = pow(t, 0.68)
        # 接近底部边缘最后 10% 轻微回升一点折射边缘光
        rim_boost = 1.18 if t > 0.9 else 1.0
        cr = int(tr + (br - tr) * k)
        cg = int(tg + (bg - tg) * k)
        cb = int(tb + (bb - tb) * k)
        ca = min(255, int((ta + (ba - ta) * k) * rim_boost))
        gd.line([(0, y), (mw, y)], fill=(cr, cg, cb, ca))

    alpha = ImageChops.multiply(border.getchannel("A"), grad.getchannel("A"))
    grad.putalpha(alpha)
    return grad.resize((w, h), Image.Resampling.LANCZOS)


class GlassEngine:
    """带缓存的 Liquid Glass 表面渲染引擎。"""

    def __init__(self, max_cache: int = 360):
        self._max_cache = max_cache
        self._cache: OrderedDict = OrderedDict()
        self._noise_tile: Image.Image | None = None

    def _get_noise_tile(self) -> Image.Image:
        if self._noise_tile is not None:
            return self._noise_tile
        size = 128
        rng = random.Random(20260211)
        data = bytes(rng.randint(118, 138) for _ in range(size * size))
        noise = Image.frombytes("L", (size, size), data)
        self._noise_tile = Image.merge("RGBA", (noise, noise, noise, Image.new("L", (size, size), 10)))
        return self._noise_tile

    def _put_cache(self, key, value):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)

    def clear_cache(self):
        self._cache.clear()

    def render_backdrop(self, width: int, height: int, theme: str = "dark", mood: str = "calm") -> Image.Image:
        key = ("backdrop", width, height, theme, mood)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        th = THEMES.get(theme, THEMES["dark"])
        img = Image.new("RGBA", (width, height), (*th["base_top"], 255))
        d = ImageDraw.Draw(img)

        r1, g1, b1 = th["base_top"]
        r2, g2, b2 = th["base_bot"]
        for y in range(height):
            t = y / max(1, height - 1)
            d.line(
                [(0, y), (width, y)],
                fill=(int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t), 255),
            )

        orbs_key = f"orbs_{mood}" if f"orbs_{mood}" in th else "orbs_calm"
        orb_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        od = ImageDraw.Draw(orb_layer)
        for (fx, fy, fr), color in th[orbs_key]:
            cx, cy = int(width * fx), int(height * fy)
            rad = int(min(width, height) * fr)
            od.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=color)
        orb_layer = orb_layer.filter(ImageFilter.GaussianBlur(max(56, int(min(width, height) * 0.16))))
        img = Image.alpha_composite(img, orb_layer)

        self._put_cache(key, img)
        return img

    def _blur_crop(self, backdrop: Image.Image, box, blur_radius: int, vibrancy: float = 1.18) -> Image.Image:
        x1, y1, x2, y2 = box
        w, h = max(1, x2 - x1), max(1, y2 - y1)
        pad = blur_radius * 2
        bw, bh = backdrop.size
        cx1 = max(0, x1 - pad)
        cy1 = max(0, y1 - pad)
        cx2 = min(bw, x2 + pad)
        cy2 = min(bh, y2 + pad)
        crop = backdrop.crop((cx1, cy1, cx2, cy2))
        if blur_radius > 0:
            crop = crop.filter(ImageFilter.GaussianBlur(blur_radius))
        if vibrancy != 1.0:
            rgb = ImageEnhance.Color(crop.convert("RGB")).enhance(vibrancy)
            crop = rgb.convert("RGBA")
        ox, oy = x1 - cx1, y1 - cy1
        res = crop.crop((ox, oy, ox + w, oy + h))
        if res.size != (w, h):
            res = res.resize((w, h), Image.Resampling.BILINEAR)
        return res

    def _tile_noise(self, w: int, h: int) -> Image.Image:
        tile = self._get_noise_tile()
        tw, th = tile.size
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for yy in range(0, h, th):
            for xx in range(0, w, tw):
                out.paste(tile, (xx, yy))
        return out

    def glass_card(
        self,
        backdrop: Image.Image,
        box,
        radius: int = 18,
        theme: str = "dark",
        mood: str = "calm",
        surface: str = "card",
        blur: int = 20,
        tint_override=None,
        shadow: bool = True,
        pad_out: int = 12,
    ) -> tuple[Image.Image, tuple[int, int]]:
        x1, y1, x2, y2 = map(int, box)
        w, h = max(4, x2 - x1), max(4, y2 - y1)
        pad = pad_out if shadow else 0
        key = ("card", x1, y1, x2, y2, radius, theme, mood, surface, blur, tint_override, shadow, pad)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        th = THEMES.get(theme, THEMES["dark"])
        glass = self._blur_crop(backdrop, (x1, y1, x2, y2), blur_radius=blur, vibrancy=1.18)

        if tint_override is not None:
            fill_rgba = tint_override
        elif surface == "elevated":
            fill_rgba = th["card_fill_elevated"]
        elif surface == "well":
            fill_rgba = th["card_fill_well"]
        elif surface == "terminal":
            fill_rgba = th["terminal_bg"]
        else:
            fill_rgba = th["card_fill"]

        glass = Image.alpha_composite(glass, Image.new("RGBA", (w, h), fill_rgba))

        # 顶部极柔微光过渡（无塑料半圆切片）
        if surface != "well":
            wash = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            wd = ImageDraw.Draw(wash)
            wa = th["wash_alpha"]
            top_band = max(12, int(h * 0.22))
            for yy in range(top_band):
                a = int(wa * (1.0 - yy / top_band))
                wd.line([(0, yy), (w, yy)], fill=(255, 255, 255, a))
            glass = Image.alpha_composite(glass, wash)

        glass = Image.alpha_composite(glass, self._tile_noise(w, h))

        mask = _aa_rounded_mask(w, h, radius)
        glass.putalpha(mask)

        rim = _directional_rim(w, h, radius, th["rim_top"], th["rim_bot"], width=1)
        glass = Image.alpha_composite(glass, rim)

        if not shadow or pad == 0:
            res = (glass, (x1, y1))
            self._put_cache(key, res)
            return res

        ow, oh = w + pad * 2, h + pad * 2
        out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        sh = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            (pad, pad + 3, pad + w - 1, pad + h + 2), radius=radius, fill=th["shadow_color"]
        )
        sh = sh.filter(ImageFilter.GaussianBlur(max(5, pad // 2)))
        out = Image.alpha_composite(out, sh)
        out.alpha_composite(glass, (pad, pad))

        res = (out, (x1 - pad, y1 - pad))
        self._put_cache(key, res)
        return res

    def glass_pill(
        self,
        backdrop: Image.Image,
        box,
        theme: str = "dark",
        mood: str = "calm",
        variant: str = "secondary",
        hovered: bool = False,
        active: bool = False,
        radius: int | None = None,
    ) -> tuple[Image.Image, tuple[int, int]]:
        x1, y1, x2, y2 = map(int, box)
        w, h = max(8, x2 - x1), max(8, y2 - y1)
        rad = radius if radius is not None else max(4, h // 2)
        key = ("pill", x1, y1, x2, y2, theme, mood, variant, hovered, active, rad)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        is_dark = theme == "dark"
        if variant == "ghost" and not hovered and not active:
            res = (Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x1, y1))
            self._put_cache(key, res)
            return res

        palette = {
            "primary": (
                (10, 132, 255, 224 if not hovered else 244) if is_dark else (0, 122, 255, 228 if not hovered else 246),
                (190, 228, 255, 165),
            ),
            "secondary": (
                (255, 255, 255, (34 if hovered else 18) if is_dark else (240 if hovered else 192)),
                (255, 255, 255, (105 if hovered else 76) if is_dark else 235),
            ),
            "segmented_active": (
                (255, 255, 255, 42 if hovered else 30) if is_dark else (255, 255, 255, 240),
                (255, 255, 255, 128 if is_dark else 255),
            ),
            "success": (
                (48, 209, 88, 52 if hovered else 34) if is_dark else (31, 157, 85, 42 if hovered else 28),
                (130, 238, 164, 118),
            ),
            "warning": (
                (255, 159, 10, 56 if hovered else 36) if is_dark else (198, 125, 0, 44 if hovered else 30),
                (255, 212, 128, 128),
            ),
            "danger": (
                (255, 69, 58, 68 if hovered else 42) if is_dark else (217, 48, 79, 48 if hovered else 32),
                (255, 152, 148, 132),
            ),
            "ghost": (
                (255, 255, 255, 22 if is_dark else 160),
                (255, 255, 255, 84 if is_dark else 210),
            ),
        }
        fill_rgba, rim_top = palette.get(variant, palette["secondary"])

        pill = self._blur_crop(backdrop, (x1, y1, x2, y2), blur_radius=12, vibrancy=1.12)
        pill = Image.alpha_composite(pill, Image.new("RGBA", (w, h), fill_rgba))

        # 仅保留极细的 1px 顶部玻璃折射边线，不再画厚重半透明塑料块
        mask = _aa_rounded_mask(w, h, rad)
        pill.putalpha(mask)

        if rim_top[3] > 0:
            rim = _directional_rim(
                w, h, rad, rim_top,
                (rim_top[0], rim_top[1], rim_top[2], max(20, rim_top[3] // 4)),
            )
            pill = Image.alpha_composite(pill, rim)

        res = (pill, (x1, y1))
        self._put_cache(key, res)
        return res

    def glass_toggle(
        self,
        backdrop: Image.Image,
        box,
        theme: str = "dark",
        mood: str = "calm",
        on: bool = False,
        hovered: bool = False,
    ) -> tuple[Image.Image, tuple[int, int]]:
        x1, y1, x2, y2 = map(int, box)
        w, h = max(36, x2 - x1), max(20, y2 - y1)
        key = ("toggle", x1, y1, x2, y2, theme, mood, on, hovered)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        is_dark = theme == "dark"
        rad = h // 2
        track = self._blur_crop(backdrop, (x1, y1, x2, y2), blur_radius=10, vibrancy=1.12)

        if on:
            track_fill = (10, 132, 255, 220 if not hovered else 242) if is_dark else (0, 122, 255, 225 if not hovered else 245)
        else:
            track_fill = (255, 255, 255, 36 if hovered else 24) if is_dark else (148, 163, 184, 120 if hovered else 92)
        track = Image.alpha_composite(track, Image.new("RGBA", (w, h), track_fill))
        track.putalpha(_aa_rounded_mask(w, h, rad))

        rim_top = (180, 224, 255, 165) if on else ((255, 255, 255, 86) if is_dark else (255, 255, 255, 215))
        track = Image.alpha_composite(track, _directional_rim(w, h, rad, rim_top, (255, 255, 255, 32)))

        pad = 3
        kh = h - pad * 2
        kw = max(kh, int(kh * 1.24))
        kx1 = (w - pad - kw) if on else pad
        ky1 = pad
        kx2, ky2 = kx1 + kw, ky1 + kh

        k_sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(k_sh).rounded_rectangle(
            (kx1, ky1 + 1, kx2, ky2 + 2), radius=kh // 2, fill=(0, 0, 0, 72 if is_dark else 44)
        )
        k_sh = k_sh.filter(ImageFilter.GaussianBlur(2))
        track = Image.alpha_composite(track, k_sh)

        knob = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(knob).rounded_rectangle((kx1, ky1, kx2, ky2), radius=kh // 2, fill=(250, 252, 255, 252))
        track = Image.alpha_composite(track, knob)

        res = (track, (x1, y1))
        self._put_cache(key, res)
        return res

    def badge_dot(self, size: int, rgb: tuple[int, int, int], glow: bool = True) -> Image.Image:
        key = ("dot", size, rgb, glow)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        pad = 3 if glow else 0
        s = size + pad * 2
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        if glow:
            g = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            ImageDraw.Draw(g).ellipse((pad - 1, pad - 1, s - pad, s - pad), fill=(*rgb, 128))
            g = g.filter(ImageFilter.GaussianBlur(2))
            img = Image.alpha_composite(img, g)
        ImageDraw.Draw(img).ellipse((pad, pad, s - pad - 1, s - pad - 1), fill=(*rgb, 255))
        self._put_cache(key, img)
        return img

    def app_icon(self, size: int, status: str | None = None) -> Image.Image:
        key = ("app_icon", size, status)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        from .icon import build_icon_image
        img = build_icon_image(size=size, status=status)
        self._put_cache(key, img)
        return img

    def glyph(self, kind: str, size: int, color_rgba: tuple[int, int, int, int]) -> Image.Image:
        key = ("glyph", kind, size, color_rgba)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        from .widgets import draw_glyph
        img = draw_glyph(kind, size, color_rgba)
        self._put_cache(key, img)
        return img

    def node_circle(
        self,
        diameter: int,
        fill_rgba: tuple[int, int, int, int],
        border_rgba: tuple[int, int, int, int],
        line_width: int = 1,
    ) -> Image.Image:
        d = max(16, int(diameter))
        lw = max(1, int(line_width))
        key = ("node_circle", d, fill_rgba, border_rgba, lw)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        s = 2
        img = Image.new("RGBA", (d * s, d * s), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse(
            (s, s, d * s - s - 1, d * s - s - 1),
            fill=fill_rgba,
            outline=border_rgba,
            width=max(2, lw * s),
        )
        out = img.resize((d, d), Image.Resampling.LANCZOS)
        self._put_cache(key, out)
        return out
