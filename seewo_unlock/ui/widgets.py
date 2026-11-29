# -*- coding: utf-8 -*-
"""统一绘制抽象层（TkCanvasSurface & PillowSurface）与 Liquid Glass 矢量微图标。"""
from collections import OrderedDict
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

LOGICAL_W = 980
LOGICAL_H = 640


def _font_path(bold: bool = False, mono: bool = False) -> str | None:
    windir = os.environ.get("WINDIR", r"C:\Windows")
    fonts_dir = os.path.join(windir, "Fonts")
    if mono:
        cands = ("CascadiaMono.ttf", "consolab.ttf" if bold else "consola.ttf", "msyh.ttc")
    elif bold:
        cands = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "segoeuib.ttf")
    else:
        cands = ("msyh.ttc", "simhei.ttf", "segoeui.ttf")
    for name in cands:
        p = os.path.join(fonts_dir, name)
        if os.path.isfile(p):
            return p
    return None


class _FontCache:
    def __init__(self):
        self._fonts = {}

    def get(self, px: int, bold: bool = False, mono: bool = False):
        key = (px, bold, mono)
        if key not in self._fonts:
            path = _font_path(bold=bold, mono=mono)
            if path:
                try:
                    self._fonts[key] = ImageFont.truetype(path, size=max(9, px))
                except Exception:
                    self._fonts[key] = ImageFont.load_default()
            else:
                self._fonts[key] = ImageFont.load_default()
        return self._fonts[key]


_FONT_CACHE = _FontCache()


def draw_glyph(kind: str, size: int, color_rgba: tuple[int, int, int, int]) -> Image.Image:
    """用 2× 超采样绘制矢量级小图标（太阳/月亮/最小化/托盘/关闭/盾牌状态）。"""
    S = max(24, size * 2)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = S / 2.0, S / 2.0
    lw = max(2, round(S * 0.085))

    if kind == "sun":
        r = S * 0.20
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color_rgba, width=lw)
        import math
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x1 = cx + math.cos(rad) * S * 0.30
            y1 = cy + math.sin(rad) * S * 0.30
            x2 = cx + math.cos(rad) * S * 0.41
            y2 = cy + math.sin(rad) * S * 0.41
            d.line([(x1, y1), (x2, y2)], fill=color_rgba, width=lw)
    elif kind == "moon":
        d.pieslice((S * 0.18, S * 0.16, S * 0.82, S * 0.80), start=35, end=275, fill=color_rgba)
        d.ellipse((S * 0.35, S * 0.14, S * 0.88, S * 0.67), fill=(0, 0, 0, 0))
    elif kind == "minimize":
        d.line([(S * 0.25, cy), (S * 0.75, cy)], fill=color_rgba, width=lw)
    elif kind == "tray":
        d.rounded_rectangle((S * 0.22, S * 0.26, S * 0.78, S * 0.76), radius=int(S * 0.1), outline=color_rgba, width=lw)
        d.line([(S * 0.50, S * 0.36), (S * 0.50, S * 0.62)], fill=color_rgba, width=lw)
        d.line([(S * 0.38, S * 0.52), (S * 0.50, S * 0.64), (S * 0.62, S * 0.52)], fill=color_rgba, width=lw)
    elif kind == "close":
        d.line([(S * 0.28, S * 0.28), (S * 0.72, S * 0.72)], fill=color_rgba, width=lw)
        d.line([(S * 0.72, S * 0.28), (S * 0.28, S * 0.72)], fill=color_rgba, width=lw)
    elif kind == "shield_ok":
        pts = [
            (cx, S * 0.12), (S * 0.84, S * 0.23), (S * 0.81, S * 0.55),
            (S * 0.67, S * 0.78), (cx, S * 0.90), (S * 0.33, S * 0.78),
            (S * 0.19, S * 0.55), (S * 0.16, S * 0.23),
        ]
        fill_soft = (color_rgba[0], color_rgba[1], color_rgba[2], 46)
        d.polygon(pts, fill=fill_soft, outline=color_rgba, width=lw)
        d.line([(S * 0.35, S * 0.51), (S * 0.46, S * 0.63), (S * 0.66, S * 0.39)], fill=color_rgba, width=lw + 1)
    elif kind == "shield_alert":
        pts = [
            (cx, S * 0.12), (S * 0.84, S * 0.23), (S * 0.81, S * 0.55),
            (S * 0.67, S * 0.78), (cx, S * 0.90), (S * 0.33, S * 0.78),
            (S * 0.19, S * 0.55), (S * 0.16, S * 0.23),
        ]
        fill_soft = (color_rgba[0], color_rgba[1], color_rgba[2], 56)
        d.polygon(pts, fill=fill_soft, outline=color_rgba, width=lw)
        d.line([(cx, S * 0.34), (cx, S * 0.56)], fill=color_rgba, width=lw + 1)
        r_dot = lw * 0.65
        d.ellipse((cx - r_dot, S * 0.66 - r_dot, cx + r_dot, S * 0.66 + r_dot), fill=color_rgba)
    elif kind == "arrow":
        d.line([(S * 0.20, cy), (S * 0.78, cy)], fill=color_rgba, width=lw)
        d.line([(S * 0.60, S * 0.32), (S * 0.80, cy), (S * 0.60, S * 0.68)], fill=color_rgba, width=lw)
    elif kind == "user":
        hr = S * 0.16
        d.ellipse((cx - hr, S * 0.18, cx + hr, S * 0.18 + hr * 2), outline=color_rgba, width=lw)
        d.arc((S * 0.20, S * 0.54, S * 0.80, S * 1.06), start=195, end=345, fill=color_rgba, width=lw)
    elif kind == "repo":
        # 极简 Git 分支节点图标
        nr = S * 0.09
        d.ellipse((S * 0.26 - nr, S * 0.24 - nr, S * 0.26 + nr, S * 0.24 + nr), outline=color_rgba, width=lw)
        d.ellipse((S * 0.26 - nr, S * 0.76 - nr, S * 0.26 + nr, S * 0.76 + nr), outline=color_rgba, width=lw)
        d.ellipse((S * 0.72 - nr, S * 0.36 - nr, S * 0.72 + nr, S * 0.36 + nr), outline=color_rgba, width=lw)
        d.line([(S * 0.26, S * 0.34), (S * 0.26, S * 0.66)], fill=color_rgba, width=lw)
        d.line([(S * 0.72, S * 0.46), (S * 0.72, S * 0.56), (S * 0.26, S * 0.62)], fill=color_rgba, width=lw)
    elif kind == "folder":
        # 极简文件夹轮廓图标
        pts = [
            (S * 0.16, S * 0.26), (S * 0.42, S * 0.26), (S * 0.50, S * 0.34),
            (S * 0.84, S * 0.34), (S * 0.84, S * 0.76), (S * 0.16, S * 0.76),
        ]
        d.polygon(pts, outline=color_rgba, width=lw)

    return img.resize((size, size), Image.Resampling.LANCZOS)


class BaseSurface:
    def __init__(self, scale: float = 1.0):
        self.scale = scale

    def s(self, v: float) -> int:
        return int(round(v * self.scale))

    def sbox(self, box) -> tuple[int, int, int, int]:
        return (self.s(box[0]), self.s(box[1]), self.s(box[2]), self.s(box[3]))

    def draw_image(self, img: Image.Image, pos: tuple[int, int]):
        raise NotImplementedError

    def draw_text(self, x: float, y: float, text: str, size: int = 13, color: str = "#FFFFFF",
                  bold: bool = False, anchor: str = "nw", mono: bool = False, max_width: int = 0):
        raise NotImplementedError

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: str, width: int = 1):
        raise NotImplementedError

    def draw_rect(self, x1: float, y1: float, x2: float, y2: float, fill=None, outline=None, radius: int = 0):
        raise NotImplementedError

    def begin_frame(self):
        pass

    def end_frame(self):
        pass

    def register_hit(self, box, callback=None, hover_key=None, cursor="hand2", drag_window=False):
        pass


class PillowSurface(BaseSurface):
    """离线高保真渲染表面（用于预览图导出与渲染校验）。"""

    def __init__(self, width: int, height: int, scale: float = 1.0):
        super().__init__(scale)
        self.image = Image.new("RGBA", (self.s(width), self.s(height)), (0, 0, 0, 255))
        self._draw = ImageDraw.Draw(self.image)

    def draw_image(self, img: Image.Image, pos: tuple[int, int]):
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        self.image.alpha_composite(img, (int(pos[0]), int(pos[1])))

    def _fit_text(self, text: str, font, max_px: int) -> str:
        if max_px <= 0 or self._draw.textlength(text, font=font) <= max_px:
            return text
        lo, hi = 1, len(text) - 1
        best = 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if self._draw.textlength(text[:mid] + "…", font=font) <= max_px:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        return text[:best] + "…"

    def draw_text(self, x: float, y: float, text: str, size: int = 13, color: str = "#FFFFFF",
                  bold: bool = False, anchor: str = "nw", mono: bool = False, max_width: int = 0):
        px = max(9, self.s(size))
        s_txt = str(text)
        use_mono = mono and all(ord(ch) < 128 for ch in s_txt)
        font = _FONT_CACHE.get(px, bold=bold, mono=use_mono)
        txt = self._fit_text(s_txt, font, self.s(max_width) if max_width else 0)
        sx, sy = self.s(x), self.s(y)

        bbox = self._draw.textbbox((0, 0), txt, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ox = bbox[0]
        oy = bbox[1]

        a = (anchor or "nw").lower()
        if a == "center":
            h_align, v_align = "c", "c"
        else:
            h_align = "e" if "e" in a else ("w" if "w" in a else "c")
            v_align = "s" if "s" in a else ("n" if "n" in a else "c")

        if h_align == "e":
            px_x = sx - tw - ox
        elif h_align == "w":
            px_x = sx - ox
        else:
            px_x = sx - tw / 2.0 - ox

        if v_align == "s":
            px_y = sy - th - oy
        elif v_align == "n":
            px_y = sy - oy
        else:
            px_y = sy - th / 2.0 - oy

        self._draw.text((px_x, px_y), txt, font=font, fill=color)

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: str, width: int = 1):
        self._draw.line([(self.s(x1), self.s(y1)), (self.s(x2), self.s(y2))],
                        fill=color, width=max(1, self.s(width)))

    def draw_rect(self, x1: float, y1: float, x2: float, y2: float, fill=None, outline=None, radius: int = 0):
        box = (self.s(x1), self.s(y1), self.s(x2), self.s(y2))
        if radius > 0:
            self._draw.rounded_rectangle(box, radius=self.s(radius), fill=fill, outline=outline)
        else:
            self._draw.rectangle(box, fill=fill, outline=outline)


class TkCanvasSurface(BaseSurface):
    """实时 Tkinter Canvas 表面（双缓冲无闪烁切换 + PhotoImage 强引用防地址复用）。"""

    def __init__(self, canvas, scale: float = 1.0):
        super().__init__(scale)
        self.canvas = canvas
        self._tk_photos = []
        self._next_photos = []
        self._photo_cache = OrderedDict()
        self._max_photo_cache = 360
        self._hits = []
        self._font_measure = {}
        self._frame_tag = "frame_next"

    def begin_frame(self):
        self.canvas.delete(self._frame_tag)
        self._next_photos = []
        self._hits.clear()

    def end_frame(self):
        self.canvas.delete("frame_curr")
        self.canvas.addtag_withtag("frame_curr", self._frame_tag)
        self.canvas.dtag(self._frame_tag, self._frame_tag)
        self._tk_photos = self._next_photos
        self._next_photos = []

    def clear_photo_cache(self):
        self._photo_cache.clear()
        self._tk_photos.clear()
        self._next_photos.clear()

    def draw_image(self, img: Image.Image, pos: tuple[int, int]):
        from PIL import ImageTk
        key = id(img)
        entry = self._photo_cache.get(key)
        if entry is not None and entry[0] is img:
            photo = entry[1]
            self._photo_cache.move_to_end(key)
        else:
            photo = ImageTk.PhotoImage(img)
            self._photo_cache[key] = (img, photo)
            self._photo_cache.move_to_end(key)
            while len(self._photo_cache) > self._max_photo_cache:
                self._photo_cache.popitem(last=False)
        self._next_photos.append(photo)
        self.canvas.create_image(
            int(pos[0]), int(pos[1]), image=photo, anchor="nw", tags=(self._frame_tag,),
        )

    def _tk_font(self, size: int, bold: bool, mono: bool):
        px = max(9, self.s(size))
        # Consolas 在所有 Windows 7/10/11 系统预装；中文消息走 Microsoft YaHei UI，避免缺字乱码
        fam = "Consolas" if mono else "Microsoft YaHei UI"
        weight = "bold" if bold else "normal"
        return (fam, -px, weight)

    def _fit_text(self, text: str, fnt_tuple, max_px: int) -> str:
        if max_px <= 0:
            return text
        import tkinter.font as tkfont
        kf = fnt_tuple
        tf = self._font_measure.get(kf)
        if tf is None:
            tf = tkfont.Font(family=fnt_tuple[0], size=fnt_tuple[1], weight=fnt_tuple[2])
            self._font_measure[kf] = tf
        if tf.measure(text) <= max_px:
            return text
        lo, hi = 1, len(text) - 1
        best = 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if tf.measure(text[:mid] + "…") <= max_px:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        return text[:best] + "…"

    def draw_text(self, x: float, y: float, text: str, size: int = 13, color: str = "#FFFFFF",
                  bold: bool = False, anchor: str = "nw", mono: bool = False, max_width: int = 0):
        fnt = self._tk_font(size, bold=bold, mono=mono)
        txt = self._fit_text(str(text), fnt, self.s(max_width) if max_width else 0)
        self.canvas.create_text(
            self.s(x), self.s(y), text=txt, fill=color, font=fnt, anchor=anchor,
            tags=(self._frame_tag,),
        )

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, color: str, width: int = 1):
        self.canvas.create_line(
            self.s(x1), self.s(y1), self.s(x2), self.s(y2),
            fill=color, width=max(1, self.s(width)), tags=(self._frame_tag,),
        )

    def draw_rect(self, x1: float, y1: float, x2: float, y2: float, fill=None, outline=None, radius: int = 0):
        self.canvas.create_rectangle(
            self.s(x1), self.s(y1), self.s(x2), self.s(y2),
            fill=fill or "", outline=outline or "", tags=(self._frame_tag,),
        )

    def register_hit(self, box, callback=None, hover_key=None, cursor="hand2", drag_window=False):
        self._hits.append({
            "box": self.sbox(box),
            "callback": callback,
            "hover_key": hover_key,
            "cursor": cursor,
            "drag_window": drag_window,
        })

    def hit_test(self, px: int, py: int):
        for h in reversed(self._hits):
            x1, y1, x2, y2 = h["box"]
            if x1 <= px <= x2 and y1 <= py <= y2:
                return h
        return None
