# -*- coding: utf-8 -*-
"""Liquid Glass 表面渲染引擎（曜石深色 / 冷瓷浅色，克制通透、零紫调、无塑料反光块）。"""
from collections import OrderedDict
import random

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

THEMES = {
    "dark": {
        "name": "dark",
        "label": "深色",
        "win_bg": "#080C13",
        "base_top": (8, 12, 19),
        "base_bot": (13, 19, 29),
        "orbs_calm": [
            ((0.14, 0.16, 0.42), (24, 96, 184, 88)),
            ((0.84, 0.78, 0.40), (34, 132, 168, 56)),
            ((0.52, 0.08, 0.30), (120, 152, 196, 28)),
        ],
        "orbs_alert": [
            ((0.16, 0.18, 0.40), (196, 56, 68, 84)),
            ((0.82, 0.76, 0.38), (34, 108, 162, 48)),
            ((0.52, 0.10, 0.28), (196, 118, 54, 34)),
        ],
        "orbs_working": [
            ((0.15, 0.16, 0.40), (18, 126, 242, 92)),
            ((0.82, 0.76, 0.38), (38, 174, 146, 54)),
            ((0.50, 0.12, 0.28), (92, 168, 240, 32)),
        ],
        "card_fill": (18, 24, 35, 126),
        "card_fill_elevated": (22, 30, 44, 142),
        "card_fill_well": (10, 14, 22, 158),
        "rim_top": (255, 255, 255, 76),
        "rim_bot": (148, 178, 214, 18),
        "wash_alpha": 16,
        "shadow_color": (2, 5, 10, 134),
        "dwm_border": (44, 56, 76),
        "text_primary": "#F4F6FA",
        "text_secondary": "#94A1B5",
        "text_muted": "#5E6B80",
        "accent": "#2589FF",
        "accent_soft": "#64B5F6",
        "emerald": "#34D399",
        "amber": "#F59E0B",
        "coral": "#F87171",
        "slate": "#8A99B0",
        "terminal_bg": (10, 15, 23, 172),
        "scrollbar_track": "#161E2C",
        "scrollbar_thumb": "#465670",
        "divider": "#232E40",
    },
    "light": {
        "name": "light",
        "label": "浅色",
        "win_bg": "#EEF2F8",
        "base_top": (245, 248, 252),
        "base_bot": (231, 238, 247),
        "orbs_calm": [
            ((0.14, 0.16, 0.42), (128, 194, 246, 88)),
            ((0.84, 0.78, 0.40), (146, 212, 208, 66)),
            ((0.52, 0.08, 0.30), (192, 216, 242, 52)),
        ],
        "orbs_alert": [
            ((0.16, 0.18, 0.40), (240, 120, 132, 74)),
            ((0.82, 0.76, 0.38), (138, 198, 240, 62)),
            ((0.52, 0.10, 0.28), (242, 182, 118, 42)),
        ],
        "orbs_working": [
            ((0.15, 0.16, 0.40), (96, 178, 248, 88)),
            ((0.82, 0.76, 0.38), (118, 214, 178, 64)),
            ((0.50, 0.12, 0.28), (168, 212, 246, 48)),
        ],
        "card_fill": (255, 255, 255, 168),
        "card_fill_elevated": (255, 255, 255, 198),
        "card_fill_well": (220, 229, 240, 152),
        "rim_top": (255, 255, 255, 245),
        "rim_bot": (134, 156, 184, 96),
        "wash_alpha": 22,
        "shadow_color": (20, 38, 66, 28),
        "dwm_border": (188, 203, 222),
        "text_primary": "#0F172A",
        "text_secondary": "#4E5D73",
        "text_muted": "#7C8BA1",
        "accent": "#0071E3",
        "accent_soft": "#0284C7",
        "emerald": "#169C5E",
        "amber": "#C47800",
        "coral": "#DC3545",
        "slate": "#64748B",
        "terminal_bg": (249, 251, 254, 210),
        "scrollbar_track": "#DCE4EE",
        "scrollbar_thumb": "#94A5BA",
        "divider": "#D9E2EE",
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
    """克制的 1px 方向性玻璃折射边缘光。"""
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
        k = pow(t, 0.65)
        rim_boost = 1.14 if t > 0.9 else 1.0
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

    def __init__(self, max_cache: int = 420):
        self._max_cache = max_cache
        self._cache: OrderedDict = OrderedDict()
        self._noise_tile: Image.Image | None = None

    def _get_noise_tile(self) -> Image.Image:
        if self._noise_tile is not None:
            return self._noise_tile
        size = 128
        rng = random.Random(20260211)
        data = bytes(rng.randint(120, 136) for _ in range(size * size))
        noise = Image.frombytes("L", (size, size), data)
        self._noise_tile = Image.merge("RGBA", (noise, noise, noise, Image.new("L", (size, size), 8)))
        return self._noise_tile

    def _put_cache(self, key, value):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)

    def clear_cache(self):
        self._cache.clear()

    def scrim(self, width: int, height: int, theme: str = "dark") -> Image.Image:
        """半透明模态遮罩层（缓存复用，避免悬停重绘重复分配 PhotoImage）。"""
        key = ("scrim", width, height, theme)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        rgba = (4, 8, 16, 152) if theme == "dark" else (15, 23, 42, 76)
        img = Image.new("RGBA", (max(1, width), max(1, height)), rgba)
        self._put_cache(key, img)
        return img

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
        orb_layer = orb_layer.filter(ImageFilter.GaussianBlur(max(64, int(min(width, height) * 0.18))))
        img = Image.alpha_composite(img, orb_layer)

        self._put_cache(key, img)
        return img

    def _blur_crop(self, backdrop: Image.Image, box, blur_radius: int, vibrancy: float = 1.22) -> Image.Image:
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
        radius: int = 20,
        theme: str = "dark",
        mood: str = "calm",
        surface: str = "card",
        blur: int = 22,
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
        glass = self._blur_crop(backdrop, (x1, y1, x2, y2), blur_radius=blur, vibrancy=1.22)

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

        if surface != "well":
            wash = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            wd = ImageDraw.Draw(wash)
            wa = th["wash_alpha"]
            top_band = max(14, int(h * 0.24))
            for yy in range(top_band):
                a = int(wa * pow(1.0 - yy / top_band, 1.3))
                wd.line([(0, yy), (w, yy)], fill=(255, 255, 255, a))
            glass = Image.alpha_composite(glass, wash)

        glass = Image.alpha_composite(glass, self._tile_noise(w, h))

        mask = _aa_rounded_mask(w, h, radius)
        glass.putalpha(mask)

        rim_top = th["rim_top"]
        if surface == "card" and theme == "dark":
            rim_top = (255, 255, 255, 58)
        rim = _directional_rim(w, h, radius, rim_top, th["rim_bot"], width=1)
        glass = Image.alpha_composite(glass, rim)

        if not shadow or pad == 0:
            res = (glass, (x1, y1))
            self._put_cache(key, res)
            return res

        ow, oh = w + pad * 2, h + pad * 2
        out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        sh = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            (pad, pad + 4, pad + w - 1, pad + h + 3), radius=radius, fill=th["shadow_color"]
        )
        sh = sh.filter(ImageFilter.GaussianBlur(max(6, pad // 2)))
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
                (37, 137, 255, 232 if not hovered else 248) if is_dark else (0, 113, 227, 236 if not hovered else 250),
                (206, 234, 255, 165),
                (206, 234, 255, 42),
            ),
            "secondary": (
                (255, 255, 255, (30 if hovered else 15)) if is_dark else (238, 243, 249, (242 if hovered else 218)),
                (255, 255, 255, (96 if hovered else 64)) if is_dark else (138, 158, 184, (148 if hovered else 112)),
                (255, 255, 255, 22) if is_dark else (138, 158, 184, 88),
            ),
            "segmented_active": (
                (255, 255, 255, 38 if hovered else 28) if is_dark else (255, 255, 255, 248),
                (255, 255, 255, 118) if is_dark else (255, 255, 255, 255),
                (255, 255, 255, 30) if is_dark else (152, 174, 200, 92),
            ),
            "success": (
                (52, 211, 153, 46 if hovered else 30) if is_dark else (22, 156, 94, 38 if hovered else 24),
                (130, 238, 184, 110),
                (130, 238, 184, 32),
            ),
            "warning": (
                (245, 158, 11, 48 if hovered else 32) if is_dark else (196, 120, 0, 38 if hovered else 26),
                (255, 212, 128, 122),
                (255, 212, 128, 36),
            ),
            "danger": (
                (248, 113, 113, 58 if hovered else 36) if is_dark else (220, 53, 69, 44 if hovered else 28),
                (255, 162, 162, 128),
                (255, 162, 162, 36),
            ),
            "ghost": (
                (255, 255, 255, 20 if is_dark else 160),
                (255, 255, 255, 68 if is_dark else 190),
                (255, 255, 255, 18 if is_dark else 110),
            ),
        }
        fill_rgba, rim_top, rim_bot = palette.get(variant, palette["secondary"])

        pill = self._blur_crop(backdrop, (x1, y1, x2, y2), blur_radius=12, vibrancy=1.14)
        pill = Image.alpha_composite(pill, Image.new("RGBA", (w, h), fill_rgba))

        mask = _aa_rounded_mask(w, h, rad)
        pill.putalpha(mask)

        if rim_top[3] > 0:
            rim = _directional_rim(w, h, rad, rim_top, rim_bot)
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
            track_fill = (37, 137, 255, 224 if not hovered else 244) if is_dark else (0, 113, 227, 230 if not hovered else 246)
        else:
            track_fill = (255, 255, 255, 34 if hovered else 22) if is_dark else (148, 163, 184, 130 if hovered else 104)
        track = Image.alpha_composite(track, Image.new("RGBA", (w, h), track_fill))
        track.putalpha(_aa_rounded_mask(w, h, rad))

        rim_top = (192, 228, 255, 160) if on else ((255, 255, 255, 78) if is_dark else (255, 255, 255, 220))
        track = Image.alpha_composite(track, _directional_rim(w, h, rad, rim_top, (255, 255, 255, 28)))

        pad = 3
        kh = h - pad * 2
        kw = max(kh, int(kh * 1.18))
        kx1 = (w - pad - kw) if on else pad
        ky1 = pad
        kx2, ky2 = kx1 + kw, ky1 + kh

        k_sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(k_sh).rounded_rectangle(
            (kx1, ky1 + 1, kx2, ky2 + 2), radius=kh // 2, fill=(0, 0, 0, 68 if is_dark else 42)
        )
        k_sh = k_sh.filter(ImageFilter.GaussianBlur(2))
        track = Image.alpha_composite(track, k_sh)

        knob = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(knob).rounded_rectangle((kx1, ky1, kx2, ky2), radius=kh // 2, fill=(252, 253, 255, 252))
        track = Image.alpha_composite(track, knob)

        res = (track, (x1, y1))
        self._put_cache(key, res)
        return res

    def badge_dot(self, size: int, rgb: tuple[int, int, int], glow: bool = True) -> Image.Image:
        key = ("dot", size, rgb, glow)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        pad = 3 if glow else 1
        s = size + pad * 2
        up = 4
        su = s * up
        pu = pad * up
        img = Image.new("RGBA", (su, su), (0, 0, 0, 0))
        if glow:
            g = Image.new("RGBA", (su, su), (0, 0, 0, 0))
            ImageDraw.Draw(g).ellipse((pu - up, pu - up, su - pu + up - 1, su - pu + up - 1), fill=(*rgb, 115))
            g = g.filter(ImageFilter.GaussianBlur(2 * up))
            img = Image.alpha_composite(img, g)
        ImageDraw.Draw(img).ellipse((pu, pu, su - pu - 1, su - pu - 1), fill=(*rgb, 255))
        out = img.resize((s, s), Image.Resampling.LANCZOS)
        self._put_cache(key, out)
        return out

    def step_dot(
        self,
        diameter: int,
        core_rgba: tuple[int, int, int, int],
        ring_rgba: tuple[int, int, int, int],
        halo_rgba: tuple[int, int, int, int] | None = None,
    ) -> Image.Image:
        """极简流程节点：克制的玻璃光环 + 柔和实心圆点。"""
        d = max(12, int(diameter))
        key = ("step_dot", d, core_rgba, ring_rgba, halo_rgba)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        s = 2
        canvas = d * s
        img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        if halo_rgba is not None:
            dr.ellipse((2, 2, canvas - 3, canvas - 3), fill=halo_rgba, outline=ring_rgba, width=2)
        else:
            dr.ellipse((2, 2, canvas - 3, canvas - 3), outline=ring_rgba, width=2)
        inset = max(5, int(canvas * 0.27))
        dr.ellipse((inset, inset, canvas - inset - 1, canvas - inset - 1), fill=core_rgba)
        out = img.resize((d, d), Image.Resampling.LANCZOS)
        self._put_cache(key, out)
        return out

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
