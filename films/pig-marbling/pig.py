"""The subject: a side-view pig, drawn in flat shapes with a walk cycle."""
from __future__ import annotations

import math

from canvas import Canvas, arc_pts, rot

INK = (74, 38, 40)
PINK = (246, 172, 164)
PINK_DARK = (226, 136, 132)
PINK_LIGHT = (252, 205, 196)
HOOF = (92, 56, 52)


def draw_pig(cv: Canvas, cx, cy, s=1.0, walk=0.0, stride=1.0, facing=1, squash=0.0,
             head_dip=0.0, eye_closed=False, body_fill=None):
    """cx, cy: centre of the body; s: scale (1 = body 260px long).

    walk: cycle phase in turns; stride: 0 standing .. 1 full walk.
    squash: -1 stretched (jump) .. 1 squashed (landing).
    head_dip: 0..1 lowers the head toward a trough.
    body_fill: optional callable(cv, cx, cy, rx, ry) drawn over the body (cross-section reveal).
    """
    f = facing
    lw = 5 * s
    rx, ry = 130 * s * (1 + 0.06 * squash), 78 * s * (1 - 0.08 * squash)
    bob = -abs(math.sin(walk * 2 * math.pi)) * 5 * s * stride
    cy = cy + bob + 6 * s * squash

    def X(dx):
        return cx + f * dx

    # --- legs (far pair first, darker) ----------------------------------
    leg_len = 62 * s * (1 - 0.15 * squash)
    hip_y = cy + ry * 0.55
    legs = [(-78, 0.5, True), (70, 0.0, True), (-92, 0.0, False), (56, 0.5, False)]
    for dx, off, far in legs:
        ang = math.sin((walk + off) * 2 * math.pi) * 0.42 * stride * f
        hx, hy = X(dx * s), hip_y
        w = 20 * s
        pts = [(hx - w, hy), (hx + w, hy), (hx + w * 0.9, hy + leg_len), (hx - w * 0.9, hy + leg_len)]
        pts = rot(pts, hx, hy, ang)
        col = PINK_DARK if far else PINK
        cv.poly(pts, fill=col, outline=INK, width=lw)
        # hoof
        hpts = [(hx - w * 0.95, hy + leg_len - 12 * s), (hx + w * 0.95, hy + leg_len - 12 * s),
                (hx + w * 0.95, hy + leg_len + 2 * s), (hx - w * 0.95, hy + leg_len + 2 * s)]
        cv.poly(rot(hpts, hx, hy, ang), fill=HOOF, outline=INK, width=lw * 0.8)

    # --- tail ----------------------------------------------------------
    tx = X(-rx + 6 * s)
    ty = cy - ry * 0.35
    wag = math.sin(walk * 4 * math.pi) * 0.4 * stride
    tail = []
    for i in range(30):
        a = i / 29 * 2.6 * math.pi + wag
        r = 14 * s * (1 - i / 40)
        tail.append((tx - f * (i * 1.1 * s) - f * r * math.cos(a) * 0.6, ty - r * math.sin(a) - i * 0.4 * s))
    cv.line(tail, fill=INK, width=lw * 1.6)
    cv.line(tail, fill=PINK_DARK, width=lw * 0.7)

    # --- body ------------------------------------------------------------
    cv.ellipse(cx, cy, rx, ry, fill=PINK, outline=INK, width=lw)
    if body_fill is not None:
        body_fill(cv, cx, cy, rx, ry)
        cv.ellipse(cx, cy, rx, ry, outline=INK, width=lw)
    else:
        # belly shade and back highlight
        cv.poly(arc_pts(cx, cy + 4 * s, rx * 0.82, ry * 0.8, 0.25 * math.pi, 0.75 * math.pi),
                fill=PINK_LIGHT)
        cv.line(arc_pts(cx - f * 10 * s, cy - 6 * s, rx * 0.72, ry * 0.72, 1.18 * math.pi, 1.6 * math.pi, 16),
                fill=PINK_LIGHT, width=9 * s)
        # the ham: a sturdy rear thigh
        hx_, hy_ = X(-rx * 0.58), cy + ry * 0.22
        cv.line(arc_pts(hx_, hy_, rx * 0.36, ry * 0.62, -0.55 * math.pi, 0.45 * math.pi, 20) if f > 0 else
                arc_pts(hx_, hy_, rx * 0.36, ry * 0.62, 0.55 * math.pi, 1.55 * math.pi, 20),
                fill=PINK_DARK, width=lw * 0.9)

    # --- head --------------------------------------------------------------
    hd = head_dip
    hx, hy = X(rx * 0.92 + 18 * s * hd), cy - ry * 0.28 + 46 * s * hd
    hr = 58 * s
    # ear behind
    ear_far = [(hx - f * 18 * s, hy - hr * 0.75), (hx - f * 2 * s, hy - hr * 1.45), (hx + f * 14 * s, hy - hr * 0.7)]
    cv.poly(ear_far, fill=PINK_DARK, outline=INK, width=lw)
    cv.ellipse(hx, hy, hr, hr * 0.92, fill=PINK, outline=INK, width=lw)
    # snout
    sx, sy = hx + f * hr * 0.92, hy + hr * 0.18
    cv.ellipse(sx, sy, 20 * s, 26 * s, fill=PINK_DARK, outline=INK, width=lw)
    cv.ellipse(sx + f * 4 * s, sy - 8 * s, 4 * s, 6 * s, fill=INK)
    cv.ellipse(sx + f * 4 * s, sy + 8 * s, 4 * s, 6 * s, fill=INK)
    # eye
    ex, ey = hx + f * hr * 0.38, hy - hr * 0.22
    if eye_closed:
        cv.line(arc_pts(ex, ey - 2 * s, 9 * s, 7 * s, 0.1 * math.pi, 0.9 * math.pi, 10), fill=INK, width=lw * 0.9)
    else:
        cv.ellipse(ex, ey, 7 * s, 9 * s, fill=INK)
        cv.ellipse(ex + f * 2 * s, ey - 3 * s, 2.5 * s, 2.5 * s, fill=(255, 255, 255))
    # cheek
    cv.ellipse(hx + f * hr * 0.18, hy + hr * 0.3, 12 * s, 8 * s, fill=(240, 140, 140))
    # mouth
    cv.line(arc_pts(hx + f * hr * 0.6, hy + hr * 0.5, 12 * s, 6 * s, 0.1 * math.pi, 0.8 * math.pi, 8),
            fill=INK, width=lw * 0.7)
    # ear near (floppy)
    ear = [(hx - f * 30 * s, hy - hr * 0.55), (hx - f * 22 * s, hy - hr * 1.35), (hx + f * 4 * s, hy - hr * 0.72)]
    cv.poly(ear, fill=PINK, outline=INK, width=lw)
    cv.poly([(hx - f * 24 * s, hy - hr * 0.68), (hx - f * 21 * s, hy - hr * 1.12), (hx - f * 6 * s, hy - hr * 0.76)],
            fill=PINK_DARK)

    return {"back_y": cy - ry, "head": (hx, hy), "snout": (sx, sy), "rx": rx, "ry": ry, "cy": cy}
