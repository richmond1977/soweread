"""小花: a Japanese-mascot-style pig (big head, sparkly eyes, ω mouth), plus kawaii UI pieces."""
from __future__ import annotations

import math

from canvas import Canvas, arc_pts, rot

LINE = (107, 70, 58)
PINK = (255, 198, 200)
PINK_SH = (246, 164, 176)
PINK_HI = (255, 230, 228)
BLUSH = (255, 140, 160)
EYE = (70, 40, 40)
HOOF = (214, 128, 140)
WHITE = (255, 255, 255)


def draw_xiaohua(cv: Canvas, cx, cy, s=1.0, walk=0.0, stride=0.0, facing=1, squash=0.0,
                 head_dip=0.0, mood="happy", look=(0.0, 0.0), blink=False, rosette=False,
                 body_fill=None, sweat=False):
    """cx, cy: centre of the body. s=1: body 210px wide, head 160px.

    mood: happy | wow | proud | eat.  look: pupil offset (-1..1, -1..1).
    """
    f = facing
    lw = 4.5 * s
    bob = -abs(math.sin(walk * 2 * math.pi)) * 7 * s * stride
    cy = cy + bob + 5 * s * squash
    brx, bry = 105 * s * (1 + 0.07 * squash), 74 * s * (1 - 0.09 * squash)

    def X(dx):
        return cx + f * dx

    # ---- stubby legs ---------------------------------------------------------
    leg_h = 34 * s * (1 - 0.2 * squash)
    top = cy + bry * 0.55
    for dx, off, far in [(-62, 0.5, True), (52, 0.0, True), (-78, 0.0, False), (38, 0.5, False)]:
        ang = math.sin((walk + off) * 2 * math.pi) * 0.38 * stride * f
        lx = X(dx * s)
        w = 19 * s
        pts = [(lx - w, top), (lx + w, top), (lx + w, top + leg_h), (lx - w, top + leg_h)]
        col = PINK_SH if far else PINK
        cv.poly(rot(pts, lx, top, ang), fill=col, outline=LINE, width=lw)
        foot = rot([(lx, top + leg_h)], lx, top, ang)[0]
        cv.ellipse(foot[0], foot[1], w * 1.02, 9 * s, fill=HOOF, outline=LINE, width=lw)
        cv.line([(foot[0], foot[1] - 6 * s), (foot[0], foot[1] + 7 * s)], fill=LINE, width=lw * 0.7)

    # ---- curly tail -------------------------------------------------------------
    tx, ty = X(-brx + 4 * s), cy - bry * 0.25
    wag = math.sin(walk * 4 * math.pi + 1) * 0.5 * max(stride, 0.3)
    tail = []
    for i in range(26):
        a = i / 25 * 2.2 * math.pi + wag
        r = 11 * s * (1 - i / 34)
        tail.append((tx - f * (i * 0.9 * s + r * math.cos(a) * 0.7), ty - r * math.sin(a) - i * 0.5 * s))
    cv.line(tail, fill=LINE, width=lw * 1.9)
    cv.line(tail, fill=PINK, width=lw * 0.8)

    # ---- body ---------------------------------------------------------------------
    cv.ellipse(cx, cy, brx, bry, fill=PINK, outline=LINE, width=lw)
    if body_fill is not None:
        body_fill(cv, cx, cy, brx, bry)
        cv.ellipse(cx, cy, brx, bry, outline=LINE, width=lw)
    else:
        cv.poly(arc_pts(cx, cy + 2 * s, brx * 0.9, bry * 0.88, 0.12 * math.pi, 0.88 * math.pi, 24), fill=PINK_SH)
        cv.ellipse(cx, cy - 4 * s, brx * 0.86, bry * 0.78, fill=PINK)
        cv.ellipse(X(-brx * 0.35), cy - bry * 0.52, 22 * s, 9 * s, fill=PINK_HI)

    # ---- head -----------------------------------------------------------------------
    hd = head_dip
    hx = X(brx * 0.62 + 10 * s * hd)
    hy = cy - bry * 0.62 + 52 * s * hd
    hr = 80 * s
    # ears
    for side in (-1, 1):
        ex = hx + side * hr * 0.58
        ear = [(ex - 26 * s, hy - hr * 0.62), (ex + side * 10 * s, hy - hr * 1.18), (ex + 26 * s, hy - hr * 0.62)]
        ear = rot(ear, ex, hy - hr * 0.7, side * 0.18)
        cv.poly(ear, fill=PINK, outline=LINE, width=lw)
        inner = rot([(ex - 13 * s, hy - hr * 0.7), (ex + side * 6 * s, hy - hr * 1.02), (ex + 13 * s, hy - hr * 0.7)],
                    ex, hy - hr * 0.7, side * 0.18)
        cv.poly(inner, fill=BLUSH)
    cv.ellipse(hx, hy, hr, hr * 0.9, fill=PINK, outline=LINE, width=lw)
    cv.ellipse(hx - hr * 0.35, hy - hr * 0.55, 16 * s, 7 * s, fill=PINK_HI)

    # face looks a little toward the facing side
    fx = hx + f * hr * 0.12
    # eyes
    for side in (-1, 1):
        ex, ey = fx + side * hr * 0.4, hy - hr * 0.08
        if blink or mood == "eat":
            cv.line(arc_pts(ex, ey + 2 * s, 11 * s, 8 * s, 1.1 * math.pi, 1.9 * math.pi, 10), fill=EYE, width=lw)
        elif mood == "wow":
            cv.ellipse(ex, ey, 13 * s, 16 * s, fill=WHITE, outline=EYE, width=lw)
            cv.ellipse(ex + look[0] * 3 * s, ey + look[1] * 3 * s, 6 * s, 7 * s, fill=EYE)
        else:
            cv.ellipse(ex, ey, 12 * s, 16 * s, fill=EYE)
            px, py = ex + look[0] * 2.5 * s, ey + look[1] * 3 * s
            cv.ellipse(px - 4 * s, py - 6 * s, 5 * s, 6 * s, fill=WHITE)
            cv.ellipse(px + 4 * s, py + 6 * s, 2.4 * s, 2.4 * s, fill=WHITE)
    # blush with hatch marks
    for side in (-1, 1):
        bx, by = fx + side * hr * 0.66, hy + hr * 0.2
        cv.ellipse(bx, by, 15 * s, 9 * s, fill=BLUSH)
        for k in (-1, 0, 1):
            cv.line([(bx + k * 6 * s - 2 * s, by + 4 * s), (bx + k * 6 * s + 2 * s, by - 4 * s)],
                    fill=(236, 100, 128), width=1.6 * s)
    # snout
    sx, sy = fx, hy + hr * 0.3
    cv.ellipse(sx, sy, 27 * s, 19 * s, fill=PINK_SH, outline=LINE, width=lw)
    cv.ellipse(sx - 9 * s, sy, 4.5 * s, 7 * s, fill=LINE)
    cv.ellipse(sx + 9 * s, sy, 4.5 * s, 7 * s, fill=LINE)
    # mouth
    my = sy + 24 * s
    if mood == "wow":
        cv.ellipse(sx, my + 3 * s, 8 * s, 10 * s, fill=(200, 80, 90), outline=LINE, width=lw * 0.8)
    elif mood == "eat":
        cv.ellipse(sx, my + 2 * s, 9 * s, 6 * s, fill=(200, 80, 90), outline=LINE, width=lw * 0.8)
    else:  # ω
        cv.line(arc_pts(sx - 6 * s, my, 6 * s, 6 * s, 0.05 * math.pi, 0.95 * math.pi, 10), fill=LINE, width=lw * 0.8)
        cv.line(arc_pts(sx + 6 * s, my, 6 * s, 6 * s, 0.05 * math.pi, 0.95 * math.pi, 10), fill=LINE, width=lw * 0.8)
    if sweat:
        dx, dy = hx + f * hr * 0.95, hy - hr * 0.45
        cv.poly([(dx, dy - 16 * s), (dx + 9 * s, dy + 2 * s), (dx - 9 * s, dy + 2 * s)], fill=(160, 210, 255))
        cv.ellipse(dx, dy + 3 * s, 9 * s, 9 * s, fill=(160, 210, 255))
    if rosette:
        rx_, ry_ = cx - f * 40 * s, cy + bry * 0.05
        for k in range(10):
            a = k / 10 * 2 * math.pi
            cv.ellipse(rx_ + math.cos(a) * 16 * s, ry_ + math.sin(a) * 16 * s, 9 * s, 9 * s, fill=(240, 80, 90))
        cv.poly([(rx_ - 12 * s, ry_ + 10 * s), (rx_ - 2 * s, ry_ + 10 * s), (rx_ - 10 * s, ry_ + 46 * s),
                 (rx_ - 16 * s, ry_ + 40 * s)], fill=(240, 80, 90))
        cv.poly([(rx_ + 2 * s, ry_ + 10 * s), (rx_ + 12 * s, ry_ + 10 * s), (rx_ + 16 * s, ry_ + 40 * s),
                 (rx_ + 10 * s, ry_ + 46 * s)], fill=(240, 80, 90))
        cv.ellipse(rx_, ry_, 15 * s, 15 * s, fill=(255, 214, 90), outline=LINE, width=lw * 0.6)
        cv.text(rx_, ry_, "1", 18 * s, LINE)
    return {"head": (hx, hy, hr), "body": (cx, cy, brx, bry), "back_y": cy - bry}


def sparkle(cv: Canvas, x, y, r, col=(255, 236, 140), a=0.0):
    pts = []
    for k in range(8):
        rr = r if k % 2 == 0 else r * 0.32
        ang = a + k * math.pi / 4
        pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
    cv.poly(pts, fill=col)


def heart(cv: Canvas, x, y, r, col=(255, 120, 150)):
    cv.ellipse(x - r * 0.5, y - r * 0.2, r * 0.55, r * 0.55, fill=col)
    cv.ellipse(x + r * 0.5, y - r * 0.2, r * 0.55, r * 0.55, fill=col)
    cv.poly([(x - r * 1.02, y - 0.05 * r), (x + r * 1.02, y - 0.05 * r), (x, y + r)], fill=col)
