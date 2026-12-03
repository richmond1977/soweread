"""Shared drawing helpers: a supersampled Pillow canvas in output-pixel units."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = r"C:\Windows\Fonts\msjhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msjh.ttc"
_font_cache: dict = {}


def set_fonts(bold_path, reg_path=None):
    global FONT_BOLD, FONT_REG
    FONT_BOLD, FONT_REG = bold_path, reg_path or bold_path
    _font_cache.clear()


def font(size: float, bold: bool = True) -> ImageFont.FreeTypeFont:
    key = (round(size), bold)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REG, max(1, round(size)))
    return _font_cache[key]


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def seg(t, t0, t1):
    """0..1 progress of t through [t0, t1]."""
    return clamp((t - t0) / (t1 - t0))


def ease_in_out(x):
    return x * x * (3 - 2 * x)


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_in(x):
    return x ** 3


def back_out(x, k=1.70158):
    x -= 1
    return x * x * ((k + 1) * x + k) + 1


def lerp(a, b, x):
    return a + (b - a) * x


def mix(c1, c2, x):
    return tuple(int(round(lerp(a, b, x))) for a, b in zip(c1, c2))


class Canvas:
    """Draw in output pixels; stored at SS times the size for antialiasing."""

    def __init__(self, w, h, ss=3, bg=(0, 0, 0)):
        self.w, self.h, self.ss = w, h, ss
        self.img = Image.new("RGB", (w * ss, h * ss), bg)
        self.d = ImageDraw.Draw(self.img)

    # --- primitives -------------------------------------------------------
    def _p(self, pts):
        s = self.ss
        return [(x * s, y * s) for x, y in pts]

    def ellipse(self, cx, cy, rx, ry, fill=None, outline=None, width=0):
        s = self.ss
        self.d.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s],
                       fill=fill, outline=outline, width=int(round(width * s)))

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=0, r=0):
        s = self.ss
        box = [x0 * s, y0 * s, x1 * s, y1 * s]
        if r:
            self.d.rounded_rectangle(box, radius=r * s, fill=fill, outline=outline,
                                     width=int(round(width * s)))
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=int(round(width * s)))

    def poly(self, pts, fill=None, outline=None, width=0):
        self.d.polygon(self._p(pts), fill=fill, outline=outline,
                       width=int(round(width * self.ss)) if outline else 0)

    def line(self, pts, fill, width=1, joint="curve"):
        self.d.line(self._p(pts), fill=fill, width=max(1, int(round(width * self.ss))), joint=joint)
        # round caps
        r = width / 2
        for x, y in (pts[0], pts[-1]):
            self.ellipse(x, y, r, r, fill=fill)

    def text(self, x, y, s, size, fill, anchor="mm", bold=True, stroke=0, stroke_fill=None):
        self.d.text((x * self.ss, y * self.ss), s, font=font(size * self.ss, bold), fill=fill,
                    anchor=anchor, stroke_width=int(round(stroke * self.ss)), stroke_fill=stroke_fill)

    def paste(self, im, x, y, mask=None):
        """Paste an SS-resolution image at output coords."""
        self.img.paste(im, (int(round(x * self.ss)), int(round(y * self.ss))), mask)

    def zoomed(self, fx, fy, z):
        """New SS image: the canvas pushed in by z around output point (fx, fy)."""
        s = self.ss
        cw, ch = self.w * s / z, self.h * s / z
        x0 = fx * s - cw / 2
        y0 = fy * s - ch / 2
        return self.img.resize(self.img.size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))

    def finish(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def rot(pts, ox, oy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c) for x, y in pts]


def arc_pts(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]
