"""The long cut (~97 s): 小花 explains how pork marbling is bred and fed. render(t) -> PIL image."""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw

import marble
import story as S
from canvas import Canvas, arc_pts, back_out, clamp, ease_in, ease_in_out, ease_out, lerp, mix, rot, seg, set_fonts
from kawaii import LINE, draw_xiaohua, heart, sparkle

set_fonts(os.path.join(S.HERE, "fonts", "jf-openhuninn-2.1.ttf"))

W, H = S.W, S.H
SS = 2
OUT = 1
_cache: dict = {}

CREAM = (255, 246, 234)
BROWN = LINE
RED = (236, 84, 96)
GREEN = (84, 184, 120)
CH_COL = {1: (255, 170, 150), 2: (214, 160, 230), 3: (130, 190, 240), 4: (250, 196, 90), 5: (255, 170, 150)}


def configure(ss, out=1):
    global SS, OUT, _cache
    SS, OUT = ss, out
    _cache = {}


def pre():
    if _cache:
        return _cache
    def img(a, w, h):
        return marble.to_image(a).resize((int(w * SS), int(h * SS)), Image.LANCZOS)
    _cache["slab_s"] = img(marble.slab_rgb(440, 240, seed=5), 200, 110)
    _cache["lean_s"] = img(marble.lean_rgb(440, 240), 200, 110)
    _cache["slab_icon"] = img(marble.slab_rgb(300, 300, seed=8), 120, 120)
    # monitor scan (fan)
    ww, wh = int(300 * SS), int(170 * SS)
    g = marble.scan_gray(ww, wh, seed=3)
    yy, xx = np.mgrid[0:wh, 0:ww]
    ax, ay = ww / 2, -wh * 0.55
    ang = np.arctan2(xx - ax, yy - ay)
    r = np.hypot(xx - ax, yy - ay)
    fan = ((np.abs(ang) < 0.52) & (r > wh * 0.62) & (r < wh * 1.55)).astype(np.float32)
    rgb = np.stack([g * 0.9, g * 0.97, g], -1) * fan[..., None] + np.array([0.05, 0.06, 0.08]) * (1 - fan[..., None])
    _cache["mon_scan"] = marble.to_image(rgb)
    _cache["mon_fan"] = Image.fromarray((fan * 255).astype(np.uint8))
    _cache["mon_size"] = (ww, wh)
    fw, fh = W * SS, H * SS
    sg = marble.scan_gray(fw, fh, seed=5)
    _cache["big_scan"] = marble.to_image(np.stack([sg * 0.9, sg * 0.97, sg], -1))
    _cache["big_slab"] = marble.to_image(marble.slab_rgb(fw, fh, seed=5))
    return _cache


# ============================================================================
# small helpers
# ============================================================================

def pop(t, t0, d=0.4):
    return back_out(seg(t, t0, t0 + d), 2.2) if t >= t0 else 0.0


def idle(t, ph=0.0):
    return math.sin(t * 2.6 + ph) * 2.2


def blinking(t, ph=0.0):
    return ((t + ph) % 3.3) < 0.13


def dots_bg(cv, col, dot, step=48):
    cv.rect(0, 0, W, H, fill=col)
    for j, y in enumerate(range(0, H + step, step)):
        for x in range(0, W + step, step):
            cv.ellipse(x + (step / 2 if j % 2 else 0), y, 4, 4, fill=dot)


def panel(cv, x0, y0, x1, y1, fill=(255, 255, 255), r=22, outline=BROWN, width=4, shadow=True):
    if shadow:
        cv.rect(x0 + 6, y0 + 8, x1 + 6, y1 + 8, fill=(0, 0, 0) if False else mix(fill, (120, 90, 80), 0.35), r=r)
    cv.rect(x0, y0, x1, y1, fill=fill, outline=outline, width=width, r=r)


def chip(cv, x, y, text, k, size=30, fill=(255, 255, 255), fg=BROWN, check=False, pad=18):
    """Rounded label popping in with scale k (0..~1.1)."""
    if k <= 0.01:
        return
    from canvas import font
    tw = font(size * cv.ss).getlength(text) / cv.ss
    extra = size * 1.1 if check else 0
    w2 = (tw + extra) / 2 + pad
    h2 = size * 0.78
    w2k, h2k = w2 * k, h2 * k
    cv.rect(x - w2k + 4, y - h2k + 6, x + w2k + 4, y + h2k + 6, fill=mix(fill, (120, 90, 80), 0.4), r=h2k)
    cv.rect(x - w2k, y - h2k, x + w2k, y + h2k, fill=fill, outline=fg, width=3.5 * k, r=h2k)
    if k > 0.5:
        sz = size * k
        if check:
            cx = x - (tw / 2) * k - 2 * k
            cv.ellipse(cx - extra * 0.35 * k, y, sz * 0.42, sz * 0.42, fill=GREEN)
            c0 = cx - extra * 0.35 * k
            cv.line([(c0 - sz * 0.2, y), (c0 - sz * 0.04, y + sz * 0.16), (c0 + sz * 0.22, y - sz * 0.16)],
                    fill=(255, 255, 255), width=sz * 0.1)
            cv.text(x + extra * 0.35 * k, y, text, sz, fg)
        else:
            cv.text(x, y, text, sz, fg)


def caption(cv, t):
    cur = None
    for vid, l_ in S.LINE.items():
        if l_["t0"] - 0.15 <= t < l_["t1"] + 0.45:
            cur = l_
    if cur is None:
        return
    k_in = ease_out(seg(t, cur["t0"] - 0.15, cur["t0"] + 0.15))
    k_out = ease_in(seg(t, cur["t1"] + 0.25, cur["t1"] + 0.45))
    k = k_in * (1 - k_out)
    if k <= 0:
        return
    from canvas import font
    size = 30
    tw = font(size * cv.ss).getlength(cur["cap"]) / cv.ss
    y = 494 + 40 * (1 - k)
    cv.rect(480 - tw / 2 - 26 + 3, y - 27 + 5, 480 + tw / 2 + 26 + 3, y + 27 + 5, fill=(150, 110, 100), r=27)
    cv.rect(480 - tw / 2 - 26, y - 27, 480 + tw / 2 + 26, y + 27, fill=(255, 255, 255), outline=BROWN, width=3.5, r=27)
    cv.text(480, y, cur["cap"], size, BROWN)


def chapter_tag(cv, t):
    ch = S.chapter_at(t)
    if ch < 1 or ch > 4:
        return
    t0 = S.CH_SPAN[ch][0]
    k = pop(t, t0 + 0.4)
    if k <= 0:
        return
    col = CH_COL[ch]
    from canvas import font
    name = S.CHAPTERS[ch]
    tw = font(24 * cv.ss).getlength(name) / cv.ss
    x0, y0 = 18, 16
    w = 56 + tw + 18
    cv.rect(x0 + 3, y0 + 5, x0 + w * k + 3, y0 + 44 + 5, fill=mix(col, (120, 90, 80), 0.4), r=22)
    cv.rect(x0, y0, x0 + w * k, y0 + 44, fill=col, outline=BROWN, width=3, r=22)
    if k > 0.6:
        cv.ellipse(x0 + 24, y0 + 22, 15, 15, fill=(255, 255, 255), outline=BROWN, width=2.5)
        cv.text(x0 + 24, y0 + 23, str(ch), 20, BROWN)
        cv.text(x0 + 48 + tw / 2, y0 + 22, name, 24, BROWN)


def arrow(cv, x0, y0, x1, y1, col, width=8):
    cv.line([(x0, y0), (x1, y1)], fill=col, width=width)
    a = math.atan2(y1 - y0, x1 - x0)
    hl = width * 2.4
    cv.poly([(x1 + math.cos(a) * hl * 0.6, y1 + math.sin(a) * hl * 0.6),
             (x1 + math.cos(a + 2.3) * hl, y1 + math.sin(a + 2.3) * hl),
             (x1 + math.cos(a - 2.3) * hl, y1 + math.sin(a - 2.3) * hl)], fill=col)


def paste_img(cv, im, cx, cy, k=1.0, round_r=14, outline=True):
    if k <= 0.01:
        return
    w, h = im.size
    if k != 1.0:
        im = im.resize((max(1, int(w * k)), max(1, int(h * k))), Image.BICUBIC)
        w, h = im.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=round_r * cv.ss * k, fill=255)
    x0, y0 = cx - w / cv.ss / 2, cy - h / cv.ss / 2
    cv.paste(im, x0, y0, mask)
    if outline:
        cv.rect(x0, y0, x0 + w / cv.ss, y0 + h / cv.ss, outline=BROWN, width=3.5, r=round_r * k)


def confetti(cv, t, t0, n=40):
    k = t - t0
    if k <= 0 or k > 2.6:
        return
    cols = [(255, 120, 150), (255, 214, 90), (130, 200, 240), (150, 220, 150), (214, 160, 230)]
    for i in range(n):
        r1 = math.sin(i * 12.9898) * 43758.5453 % 1
        r2 = math.sin(i * 78.233) * 12543.123 % 1
        x = 480 + (r1 - 0.5) * 900 + math.sin(k * 3 + i) * 20
        y = -20 + k * (160 + 120 * r2) + 0.5 * 120 * k * k
        a = k * 5 + i
        pts = rot([(x - 7, y - 4), (x + 7, y - 4), (x + 7, y + 4), (x - 7, y + 4)], x, y, a)
        cv.poly(pts, fill=cols[i % len(cols)])


# ============================================================================
# 0. title
# ============================================================================

def scene_title(t):
    cv = Canvas(W, H, SS, CREAM)
    dots_bg(cv, (255, 238, 226), (255, 222, 206))
    k = pop(t, 0.0, 0.6)
    y = lerp(700, 330, clamp(k, 0, 1.2))
    draw_xiaohua(cv, 470, y + idle(t), s=1.1, mood="happy", blink=blinking(t, 1.0))
    for i, (x, yy) in enumerate([(250, 190), (700, 170), (760, 300), (210, 330)]):
        kk = pop(t, 0.5 + i * 0.12)
        sparkle(cv, x, yy, 22 * kk, a=t * 1.5 + i)
    kt = pop(t, 0.7, 0.5)
    if kt > 0:
        cv.text(480, 96, "豬肉油花怎麼養出來？", 58 * kt, BROWN, stroke=6 * kt, stroke_fill=(255, 255, 255))
    ks = pop(t, 1.3)
    chip(cv, 480, 168, "種豬選美 × 飼料大公開", ks, size=28, fill=(255, 214, 220))
    return cv


# ============================================================================
# 1. why marbling: the price
# ============================================================================

def tray(cv, x, y, im, label, price, k_tag):
    cv.ellipse(x, y + 62, 150, 22, fill=(230, 214, 200))
    cv.rect(x - 140, y - 70, x + 140, y + 66, fill=(255, 255, 255), outline=BROWN, width=4, r=26)
    paste_img(cv, im, x, y - 2)
    if k_tag > 0:
        tx, ty = x + 20, y - 128
        cv.line([(tx, ty + 30), (tx - 10, ty + 70)], fill=BROWN, width=4)
        w2, h2 = 74 * k_tag, 44 * k_tag
        pts = rot([(tx - w2, ty - h2), (tx + w2, ty - h2), (tx + w2, ty + h2), (tx - w2, ty + h2)], tx, ty, 0.08)
        cv.poly(pts, fill=(255, 250, 220), outline=BROWN, width=3.5)
        if k_tag > 0.5:
            cv.text(tx, ty - 16 * k_tag, label, 22 * k_tag, BROWN)
            cv.text(tx, ty + 16 * k_tag, price, 26 * k_tag, RED)


def scene_price(t):
    cv = Canvas(W, H, SS, CREAM)
    dots_bg(cv, (228, 244, 232), (210, 234, 218))
    n1, n2, n3 = S.LINE["n01"], S.LINE["n02"], S.LINE["n03"]
    p = pre()
    # counter
    cv.rect(0, 380, W, H, fill=(250, 222, 190))
    cv.rect(0, 372, W, 392, fill=(236, 196, 156), outline=BROWN, width=3)
    away = ease_in(seg(t, n3["t0"] - 0.3, n3["t0"] + 0.3))
    kin = ease_out(seg(t, n1["t0"] - 0.6, n1["t0"] + 0.2))
    ty = lerp(640, 290, kin) + 420 * away
    tray(cv, 200, ty, p["slab_s"], "五花肉", "297元/kg", pop(t, S.at("n02", 0.42)))
    tray(cv, 520, ty + 8, p["lean_s"], "瘦肉", "197元/kg", pop(t, S.at("n02", 0.62)))
    kb = pop(t, S.at("n02", 0.84)) * (1 - away)
    if kb > 0:
        cv.ellipse(360, 80, 78 * kb, 46 * kb, fill=RED, outline=BROWN, width=3.5)
        cv.text(360, 80, "+100元", 32 * kb, (255, 255, 255))
        for i in range(3):
            sparkle(cv, 270 + i * 90, 40 + (i % 2) * 70, 16 * kb, a=t * 2 + i)
    # 小花
    if t < n3["t0"] - 0.3:
        kx = ease_out(seg(t, n1["t0"] - 0.2, n1["t0"] + 0.6))
        x = lerp(1100, 840, kx)
        wow = t > S.at("n02", 0.84)
        draw_xiaohua(cv, x, 300 + idle(t), s=0.72, facing=-1, stride=1 - kx, walk=t * 2,
                     mood="wow" if wow else "happy", sweat=wow, blink=blinking(t))
        if not wow and t > n1["t0"] + 0.4:
            heart(cv, x - 40, 170 + math.sin(t * 3) * 6, 14 * pop(t, n1["t0"] + 0.4))
    else:
        kc = ease_in_out(seg(t, n3["t0"] - 0.3, n3["t0"] + 0.4))
        x = lerp(830, 300, kc)
        draw_xiaohua(cv, x, 300 + idle(t), s=lerp(0.72, 0.95, kc), facing=1 if kc > 0.5 else -1,
                     mood="proud", blink=True if (t % 2.5) < 1.4 else blinking(t))
        kt = pop(t, n3["t0"] + 0.4, 0.5)
        if kt > 0:
            # thought cloud with a slab of 五花
            for i, (bx, by, br) in enumerate([(470, 230, 10), (500, 200, 15)]):
                cv.ellipse(bx, by, br * kt, br * kt, fill=(255, 255, 255), outline=BROWN, width=3)
            cx, cy = 680, 170
            for dx, dy, r in [(-110, 10, 70), (-40, -40, 80), (50, -40, 80), (120, 10, 70), (0, 40, 90)]:
                cv.ellipse(cx + dx * kt, cy + dy * kt, r * kt, r * 0.8 * kt, fill=(255, 255, 255))
            for dx, dy, r in [(-110, 10, 70), (-40, -40, 80), (50, -40, 80), (120, 10, 70), (0, 40, 90)]:
                cv.ellipse(cx + dx * kt, cy + dy * kt, r * kt, r * 0.8 * kt, outline=BROWN, width=3.5)
            for dx, dy, r in [(-110, 10, 67), (-40, -40, 77), (50, -40, 77), (120, 10, 67), (0, 40, 87)]:
                cv.ellipse(cx + dx * kt, cy + dy * kt, r * kt, r * 0.8 * kt, fill=(255, 255, 255))
            paste_img(cv, p["slab_s"], cx, cy, k=kt)
            for i in range(4):
                sparkle(cv, cx - 120 + i * 80, cy - 90 + (i % 2) * 170, 16 * kt, a=t * 2 + i)
    return cv


# ============================================================================
# 2. the beauty pageant
# ============================================================================

def judge(cv, x, y, hair, t, ph, score, k_score):
    bob = math.sin(t * 2.4 + ph) * 2
    cv.ellipse(x, y + 70 + bob, 46, 40, fill=(140, 170, 220), outline=BROWN, width=3.5)
    cv.ellipse(x, y + bob, 38, 38, fill=(255, 226, 200), outline=BROWN, width=3.5)
    cv.poly(arc_pts(x, y - 4 + bob, 40, 36, math.pi, 2 * math.pi, 16) + [(x + 40, y + bob - 4)], fill=hair)
    for sx in (-12, 12):
        cv.ellipse(x + sx, y + 6 + bob, 3.5, 4.5, fill=BROWN)
    cv.line(arc_pts(x, y + 16 + bob, 7, 5, 0.15 * math.pi, 0.85 * math.pi, 8), fill=BROWN, width=2.5)
    cv.ellipse(x - 22, y + 16 + bob, 7, 4, fill=(255, 170, 170))
    cv.ellipse(x + 22, y + 16 + bob, 7, 4, fill=(255, 170, 170))
    if k_score > 0:
        sy = y - 70 - 20 * k_score + bob
        cv.line([(x, sy + 30), (x, y - 20)], fill=BROWN, width=4)
        cv.rect(x - 34 * k_score, sy - 26 * k_score, x + 34 * k_score, sy + 26 * k_score, fill=(255, 255, 255),
                outline=BROWN, width=3, r=8)
        cv.text(x, sy, score, 30 * k_score, RED)


def stage_bg(cv, t, banner_k=1.0, banner_away=0.0):
    cv.rect(0, 0, W, H, fill=(246, 226, 246))
    for i in range(0, W + 80, 80):
        cv.rect(i, 0, i + 40, 330, fill=(240, 208, 240))
    cv.rect(0, 330, W, H, fill=(252, 226, 206))
    cv.rect(-20, 318, W + 20, 336, fill=(240, 196, 170), outline=BROWN, width=3)
    # bunting
    for i in range(13):
        x = i * 80 + 10
        sag = 14 * math.sin(math.pi * (i % 4) / 4)
        cols = [(255, 160, 170), (255, 214, 120), (150, 210, 240), (180, 220, 170)]
        cv.poly([(x, 4 + sag * 0.3), (x + 60, 4 + sag * 0.3), (x + 30, 46 + sag * 0.3)], fill=cols[i % 4])
    if banner_k > 0:
        y = 92 - 160 * ease_in(banner_away)
        chip(cv, 480, y, "種豬選美比賽", banner_k, size=40, fill=(255, 120, 140), fg=(255, 255, 255))


def scene_pageant(t):
    cv = Canvas(W, H, SS, CREAM)
    n4, n5, n6 = S.LINE["n04"], S.LINE["n05"], S.LINE["n06"]
    stage_bg(cv, t, pop(t, n4["t0"] - 0.6), seg(t, n6["t0"] - 0.4, n6["t0"]))
    # spotlight pool
    cv.ellipse(380, 440, 220, 46, fill=(255, 244, 214))
    # judges' desk
    kj = ease_out(seg(t, n4["t0"] + 1.0, n4["t0"] + 1.6))
    jx = lerp(1200, 0, kj)
    ks = pop(t, S.at("n05", 0.92))
    judge(cv, 690 + jx, 250, (110, 70, 50), t, 0, "10", ks)
    judge(cv, 790 + jx, 240, (60, 50, 60), t, 1.3, "9.5", pop(t, S.at("n05", 0.92) + 0.12))
    judge(cv, 890 + jx, 252, (220, 150, 80), t, 2.1, "10", pop(t, S.at("n05", 0.92) + 0.24))
    cv.rect(640 + jx, 300, 960 + jx, 400, fill=(255, 200, 150), outline=BROWN, width=4, r=10)
    cv.text(800 + jx, 350, "評審席", 30, BROWN)
    # 小花 walks the runway
    kw = ease_out(seg(t, n4["t0"] - 0.4, n4["t0"] + 3.4))
    x = lerp(-160, 380, kw)
    stride = 1 - seg(t, n4["t0"] + 2.6, n4["t0"] + 3.4)
    walk = (x + 160) / 120
    info = draw_xiaohua(cv, x, 352 + idle(t) * (1 - stride), s=0.95, walk=walk, stride=stride,
                        mood="happy", blink=blinking(t), look=(0.6, 0) if t > n5["t0"] else (0, 0))
    bx, by, brx, bry = info["body"]
    # call-outs
    k1 = pop(t, S.at("n05", 0.42))
    if k1 > 0:
        pts = arc_pts(bx - 10, by - 6, brx * 1.12, bry * 1.25, 1.08 * math.pi, 1.62 * math.pi, 20)
        for i in range(0, len(pts) - 1, 2):
            cv.line([pts[i], pts[i + 1]], fill=RED, width=5 * min(k1, 1))
        chip(cv, bx - 120, by - 120, "姿態", k1, size=28)
    k2 = pop(t, S.at("n05", 0.6))
    if k2 > 0:
        pts = arc_pts(bx, by + 4, brx * 1.18, bry * 1.32, 0, 2 * math.pi, 40)
        for i in range(0, len(pts) - 1, 2):
            cv.line([pts[i], pts[i + 1]], fill=(120, 140, 230), width=4 * min(k2, 1))
        chip(cv, bx - 150, by + 10, "骨架", k2, size=28)
    k3 = pop(t, S.at("n05", 0.8))
    if k3 > 0:
        cv.ellipse(bx - 10, by + bry + 32, 150 * min(k3, 1.1), 28 * min(k3, 1.1), outline=(250, 160, 40), width=5)
        chip(cv, bx + 190, by + bry + 20, "腳蹄", k3, size=28)
    # pedigree chips with checks
    for i, word in enumerate(["血統", "基因", "健康", "性情"]):
        k = pop(t, S.at("n06", 0.32 + i * 0.16))
        chip(cv, 170 + i * 175, 104, word, k, size=32, check=True, fill=(255, 255, 255))
    return cv


# ============================================================================
# 3. performance test, ultrasound, sold
# ============================================================================

def grid_bg(cv, col=(232, 242, 252), line=(210, 226, 244)):
    cv.rect(0, 0, W, H, fill=col)
    for x in range(0, W, 40):
        cv.line([(x, 0), (x, H)], fill=line, width=2)
    for y in range(0, H, 40):
        cv.line([(0, y), (W, y)], fill=line, width=2)


def icon_scale(cv, x, y, k, t):
    cv.rect(x - 60 * k, y + 20 * k, x + 60 * k, y + 50 * k, fill=(220, 220, 230), outline=BROWN, width=3, r=8)
    cv.ellipse(x, y - 10 * k, 46 * k, 46 * k, fill=(255, 255, 255), outline=BROWN, width=3.5)
    a = -math.pi / 2 + 0.9 * math.sin(t * 2) * 0.4 + 0.5
    cv.line([(x, y - 10 * k), (x + math.cos(a) * 32 * k, y - 10 * k + math.sin(a) * 32 * k)], fill=RED, width=4)
    arrow(cv, x + 70 * k, y + 10 * k, x + 70 * k, y - 50 * k, GREEN, width=8 * k)


def icon_backfat(cv, x, y, k):
    w, h = 70 * k, 50 * k
    cv.rect(x - w, y - h, x + w, y - h + 14 * k, fill=(240, 200, 170))
    cv.rect(x - w, y - h + 14 * k, x + w, y + 4 * k, fill=(255, 248, 236))
    cv.rect(x - w, y + 4 * k, x + w, y + h, fill=(220, 90, 96))
    cv.rect(x - w, y - h, x + w, y + h, outline=BROWN, width=3.5, r=8)
    bx = x + w + 16 * k
    cv.line([(bx, y - h + 14 * k), (bx, y + 4 * k)], fill=(250, 160, 40), width=5)
    cv.line([(bx - 8 * k, y - h + 14 * k), (bx + 8 * k, y - h + 14 * k)], fill=(250, 160, 40), width=5)
    cv.line([(bx - 8 * k, y + 4 * k), (bx + 8 * k, y + 4 * k)], fill=(250, 160, 40), width=5)


def icon_fcr(cv, x, y, k):
    # feed bag -> meat
    bx = x - 60 * k
    cv.poly([(bx - 30 * k, y - 40 * k), (bx + 30 * k, y - 40 * k), (bx + 38 * k, y + 40 * k), (bx - 38 * k, y + 40 * k)],
            fill=(230, 200, 150), outline=BROWN, width=3.5)
    cv.text(bx, y + 4 * k, "飼料", 20 * k, BROWN)
    arrow(cv, x - 14 * k, y, x + 18 * k, y, BROWN, width=6 * k)
    mx = x + 70 * k
    cv.ellipse(mx, y, 34 * k, 26 * k, fill=(236, 120, 120), outline=BROWN, width=3.5)
    cv.ellipse(mx - 8 * k, y - 4 * k, 10 * k, 7 * k, fill=(255, 240, 230))


def card(cv, cx, cy, k, title, sub, draw_icon, t):
    if k <= 0.01:
        return
    w, h = 132 * k, 150 * k
    panel(cv, cx - w, cy - h, cx + w, cy + h, fill=(255, 255, 255), r=26 * k)
    if k > 0.4:
        draw_icon(cv, cx, cy - 40 * k, k)
        cv.text(cx, cy + 66 * k, title, 34 * k, BROWN)
        if sub:
            cv.text(cx, cy + 108 * k, sub, 22 * k, (150, 110, 100))


def monitor(cv, t, x0, y0, reveal, k_fat, k_imf):
    p = pre()
    x1, y1 = x0 + 330, y0 + 240
    cv.rect(x0 + 5, y0 + 8, x1 + 5, y1 + 8, fill=(150, 170, 200), r=22)
    cv.rect(x0, y0, x1, y1, fill=(200, 226, 250), outline=BROWN, width=4, r=22)
    cv.rect(x0 + 15, y0 + 15, x1 - 15, y0 + 15 + 170, fill=(14, 16, 22), r=8)
    ww, wh = p["mon_size"]
    if reveal > 0:
        cut = int(ww * reveal)
        mask = p["mon_fan"].copy()
        ImageDraw.Draw(mask).rectangle([cut, 0, ww, wh], fill=0)
        cv.paste(p["mon_scan"], x0 + 15, y0 + 15, mask)
    if k_fat > 0:
        chip(cv, x0 + 90, y1 - 26, "背脂", k_fat, size=22, fill=(255, 236, 170))
    if k_imf > 0:
        chip(cv, x0 + 226, y1 - 26, "肌內脂肪", k_imf, size=22, fill=(255, 200, 200))


def scene_test(t):
    cv = Canvas(W, H, SS, CREAM)
    grid_bg(cv)
    n7, n8, n9, n10 = (S.LINE[k] for k in ("n07", "n08", "n09", "n10"))
    # n07-n08: the clipboard and the three numbers
    if t < n9["t0"] - 0.2:
        away = ease_in(seg(t, n9["t0"] - 0.6, n9["t0"] - 0.2))
        oy = -600 * away
        kc = pop(t, n7["t0"] - 0.3, 0.5)
        to_top = ease_in_out(seg(t, n8["t0"] - 0.3, n8["t0"] + 0.3))
        if kc > 0:
            ty = lerp(250, 86, to_top) + oy
            chip(cv, 480, ty, "性能檢定", kc * lerp(1.6, 1.0, to_top), size=40, fill=(130, 190, 240), fg=BROWN)
        if to_top < 1:
            draw_xiaohua(cv, 480, 400 + 300 * to_top + idle(t), s=0.8, mood="wow" if t > n7["t0"] + 1 else "happy",
                         blink=blinking(t))
        card(cv, 180, 300 + oy, pop(t, S.at("n08", 0.28)), "日增重", "每天增加的體重",
             lambda c, x, y, k: icon_scale(c, x, y, k, t), t)
        card(cv, 480, 300 + oy, pop(t, S.at("n08", 0.45)), "背脂厚度", "背部脂肪多厚", icon_backfat, t)
        card(cv, 780, 300 + oy, pop(t, S.at("n08", 0.62)), "飼料換肉率", "", icon_fcr, t)
        kl = pop(t, S.at("n08", 0.85))
        if kl > 0:
            chip(cv, 780, 408 + oy, "越低越好 ↓", kl, size=24, fill=(255, 220, 120))
        return cv
    # n09-n10: ultrasound and the hammer
    kin = ease_out(seg(t, n9["t0"] - 0.2, n9["t0"] + 0.4))
    cv.rect(0, 380, W, H, fill=(214, 230, 246))
    cv.rect(110, 360, 520, 392, fill=(255, 255, 255), outline=BROWN, width=4, r=10)
    sold = S.at("n10", 0.55)
    hop = seg(t, sold + 0.1, sold + 0.6)
    hy = -math.sin(math.pi * hop) * 60 if 0 < hop < 1 else 0
    scanning = n9["t0"] + 0.4 < t < n9["t1"]
    info = draw_xiaohua(cv, 310, 290 + 300 * (1 - kin) + idle(t) + hy, s=0.95, mood="proud" if t > sold else "happy",
                        blink=scanning or blinking(t), rosette=t > sold + 0.2)
    # probe
    slide = ease_in_out(seg(t, n9["t0"] + 0.3, n9["t1"] - 0.6))
    down = ease_out(seg(t, n9["t0"], n9["t0"] + 0.4)) * (1 - ease_in(seg(t, n9["t1"], n9["t1"] + 0.4)))
    bx, by, brx, bry = info["body"]
    if down > 0:
        px = lerp(bx - brx * 0.7, bx + brx * 0.3, slide)
        py = lerp(-60, by - bry - 2, down)
        cv.line([(px, py - 70), (px + 40, py - 170), (640, 120)], fill=(90, 100, 120), width=6)
        cv.poly([(px - 16, py - 76), (px + 16, py - 76), (px + 22, py - 6), (px - 22, py - 6)], fill=(255, 255, 255),
                outline=BROWN, width=3.5)
        cv.rect(px - 26, py - 12, px + 26, py + 2, fill=(130, 200, 240), outline=BROWN, width=3.5, r=5)
    kmon = ease_out(seg(t, n9["t0"] - 0.1, n9["t0"] + 0.4))
    monitor(cv, t, lerp(1000, 590, kmon), 70, seg(t, n9["t0"] + 0.3, n9["t1"] - 0.6),
            pop(t, S.at("n09", 0.42)), pop(t, S.at("n09", 0.58)))
    kb = pop(t, S.at("n09", 0.82))
    if kb > 0 and t < n10["t0"] - 0.2:
        chip(cv, 755, 360, "≈ 人的體脂率", kb, size=28, fill=(255, 236, 170))
    # gavel
    kg = ease_out(seg(t, n10["t0"] - 0.3, n10["t0"] + 0.2))
    if kg > 0:
        gx, gy = 760, 420
        cv.rect(gx - 60, gy - 10, gx + 60, gy + 20, fill=(200, 140, 100), outline=BROWN, width=3.5, r=8)
        raise_ = ease_out(seg(t, n10["t0"], sold - 0.25))
        hit = ease_in(seg(t, sold - 0.25, sold))
        reb = math.sin(math.pi * seg(t, sold, sold + 0.25)) * 0.3
        ang = 1.1 * raise_ * (1 - hit) + reb
        piv = (gx + 170, gy - 60 + 400 * (1 - kg))
        head = rot([(gx, gy - 34 + 400 * (1 - kg))], piv[0], piv[1], ang)[0]
        cv.line([piv, head], fill=(170, 110, 70), width=12)
        hp = rot([(head[0] - 44, head[1] - 22), (head[0] + 44, head[1] - 22), (head[0] + 44, head[1] + 22),
                  (head[0] - 44, head[1] + 22)], head[0], head[1], ang)
        cv.poly(hp, fill=(190, 120, 80), outline=BROWN, width=4)
        k = seg(t, sold, sold + 0.3)
        if 0 < k < 1:
            for a in (-2.6, -2.0, -1.2, -0.6):
                r0, r1 = 70 + 40 * k, 100 + 60 * k
                cv.line([(gx + r0 * math.cos(a), gy + r0 * math.sin(a)), (gx + r1 * math.cos(a), gy + r1 * math.sin(a))],
                        fill=(255, 200, 80), width=6)
    ks = pop(t, sold, 0.35)
    if ks > 0:
        x, y = 755, 380
        pts = rot([(x - 120 * ks, y - 52 * ks), (x + 120 * ks, y - 52 * ks), (x + 120 * ks, y + 52 * ks),
                   (x - 120 * ks, y + 52 * ks)], x, y, -0.1)
        cv.poly(pts, fill=(255, 245, 235), outline=RED, width=8 * ks)
        cv.text(x, y + 2, "成交！", 70 * ks, RED)
    confetti(cv, t, sold)
    return cv


# ============================================================================
# 4. how the next generation eats
# ============================================================================

FLOOR_Y = 430
PIG_X = [440, 640, 840]


class Cam:
    def __init__(self, fx=480, fy=270, z=1.0):
        self.fx, self.fy, self.z = fx, fy, z

    def p(self, x, y):
        return ((x - self.fx) * self.z + W / 2, (y - self.fy) * self.z + H / 2)

    def s(self, v):
        return v * self.z


def barn_bg(cv, cam):
    P, Sz = cam.p, cam.s
    cv.rect(0, 0, W, H, fill=(255, 236, 200))
    for i in range(-12, 26):
        x0, _ = P(i * 70, 0)
        cv.rect(x0, 0, x0 + Sz(5), H, fill=(246, 220, 176))
    wx0, wy0 = P(110, 60)
    wx1, wy1 = P(300, 190)
    cv.rect(wx0, wy0, wx1, wy1, fill=(200, 236, 255), outline=BROWN, width=Sz(5), r=Sz(12))
    cv.line([((wx0 + wx1) / 2, wy0), ((wx0 + wx1) / 2, wy1)], fill=BROWN, width=Sz(4))
    _, fy = P(0, FLOOR_Y - 30)
    cv.rect(0, fy, W, H, fill=(252, 220, 140))
    for i in range(30):
        sx, sy = P((i * 97) % 980, FLOOR_Y + (i * 37) % 110)
        cv.line([(sx, sy), (sx + Sz(16), sy - Sz(5))], fill=(232, 196, 110), width=Sz(3))


def piglet_scale(t):
    n15 = S.LINE["n15"]
    return lerp(0.42, 0.64, ease_in_out(seg(t, n15["t0"], S.at("n15", 0.5))))


def trough(cv, cam, heap):
    P, Sz = cam.p, cam.s
    x0, y0 = P(330, 420)
    x1, y1 = P(940, 470)
    if heap > 0:
        for x in (450, 640, 820):
            hx, hy = P(x, 422)
            cv.ellipse(hx, hy, Sz(85 * heap), Sz(18 * heap), fill=(255, 210, 80), outline=BROWN, width=Sz(2))
    cv.poly([(x0, y0), (x1, y0), (x1 - Sz(26), y1), (x0 + Sz(26), y1)], fill=(214, 150, 100), outline=BROWN, width=Sz(4))


def scene_barn(t, cam=None, body_fill=None, show_xiaohua=True):
    cam = cam or Cam()
    cv = Canvas(W, H, SS, CREAM)
    barn_bg(cv, cam)
    P, Sz = cam.p, cam.s
    n11, n12, n13, n14 = (S.LINE[k] for k in ("n11", "n12", "n13", "n14"))
    eating = S.at("n13", 0.1)
    # 小花, the parent, on the left
    if show_xiaohua:
        hx, hy = P(170, FLOOR_Y - 100)
        draw_xiaohua(cv, hx, hy + idle(t), s=Sz(0.8), mood="happy", blink=blinking(t), rosette=True)
    # piglets
    s = piglet_scale(t)
    for i, x in enumerate(PIG_X):
        k = pop(t, S.at("n11", 0.15 + i * 0.12), 0.45)
        if i != 1 and t > S.at("n15", 0.5):
            k *= 1 - ease_in(seg(t, S.at("n15", 0.5), S.at("n15", 0.62)))
        if k <= 0.02:
            continue
        dip = ease_out(seg(t, eating, eating + 0.4)) * (0.8 + 0.2 * math.sin(t * 7 + i))
        cy = FLOOR_Y - 80 * s
        px, py = P(x, cy - 30 * (1 - min(k, 1)))
        draw_xiaohua(cv, px, py + idle(t, i), s=Sz(s * min(k, 1.05)), mood="eat" if dip > 0.3 else "happy",
                     head_dip=dip * 0.6, blink=blinking(t, i * 0.9), body_fill=body_fill if i == 1 else None)
        hk = pop(t, S.at("n11", 0.2 + i * 0.12))
        if 0 < t - S.at("n11", 0.2 + i * 0.12) < 2.0:
            heart(cv, px + Sz(20), py - Sz(110 * s) - (t - S.at("n11", 0.2 + i * 0.12)) * 30, Sz(12 * hk))
    # feed
    heap = ease_out(seg(t, S.at("n13", 0.0), S.at("n13", 0.5)))
    trough(cv, cam, heap)
    # n12: food waste banned
    if n12["t0"] - 0.4 < t < n13["t0"] + 0.2:
        out_ = ease_in(seg(t, n13["t0"] - 0.3, n13["t0"] + 0.2))
        kp = ease_out(seg(t, n12["t0"] - 0.4, n12["t0"] + 0.1))
        ox, oy = 0, -500 * out_ + 300 * (1 - kp)
        pxc, pyc = 210, 200 + oy
        panel(cv, 40, 70 + oy, 920, 330 + oy, fill=(255, 255, 255), r=28)
        # pot of food waste
        cv.rect(pxc - 80, pyc - 20, pxc + 80, pyc + 70, fill=(170, 170, 180), outline=BROWN, width=4, r=14)
        cv.rect(pxc - 96, pyc - 34, pxc + 96, pyc - 14, fill=(150, 150, 160), outline=BROWN, width=4, r=8)
        cv.text(pxc, pyc + 26, "廚餘", 30, BROWN)
        for j in range(3):
            sy = pyc - 50 - ((t * 40 + j * 20) % 50)
            cv.line(arc_pts(pxc - 30 + j * 30, sy, 8, 14, -0.5 * math.pi, 0.5 * math.pi, 8), fill=(200, 200, 210), width=4)
        kx = pop(t, S.at("n12", 0.62), 0.3)
        if kx > 0:
            for a in (0.785, -0.785):
                cv.line(rot([(pxc - 90 * kx, pyc + 20), (pxc + 90 * kx, pyc + 20)], pxc, pyc + 20, a), fill=RED, width=16)
        kv = pop(t, S.at("n12", 0.1))
        if kv > 0:
            # warning sign
            wx, wy = 470, 140 + oy
            cv.poly([(wx, wy - 46 * kv), (wx + 52 * kv, wy + 40 * kv), (wx - 52 * kv, wy + 40 * kv)], fill=(255, 210, 80),
                    outline=BROWN, width=4)
            cv.text(wx, wy + 10 * kv, "!", 44 * kv, BROWN)
            chip(cv, 650, 140 + oy, "非洲豬瘟", kv, size=32, fill=(255, 220, 220))
        k27 = pop(t, S.at("n12", 0.5))
        if k27 > 0:
            chip(cv, 600, 250 + oy, "2027年起 全面禁止廚餘養豬", k27, size=30, fill=RED, fg=(255, 255, 255))
    # n13: what they eat now
    if n13["t0"] - 0.2 < t < n14["t0"] + 0.3:
        pour = seg(t, S.at("n13", 0.0), S.at("n13", 0.9))
        for j in range(60):
            ti = S.at("n13", 0.0) + j * 0.06
            if t < ti or ti > S.at("n13", 0.8):
                continue
            dt = t - ti
            for x0 in (450, 640, 820):
                y = 40 + 0.5 * 1400 * dt * dt
                if y > 415:
                    continue
                gx, gy = P(x0 + math.sin(j * 12.9898 + x0) * 14, y)
                cv.ellipse(gx, gy, Sz(6), Sz(5), fill=(255, 206, 60), outline=BROWN, width=Sz(1.2))
        items = [("玉米配方飼料", 0.3, (255, 226, 120)), ("益生菌", 0.62, (200, 236, 255)), ("中草藥", 0.8, (200, 240, 190))]
        for i, (word, fr, col) in enumerate(items):
            k = pop(t, S.at("n13", fr)) * (1 - ease_in(seg(t, n14["t0"] - 0.2, n14["t0"] + 0.2)))
            chip(cv, 250 + i * 240, 92, word, k, size=30, fill=col)
            if k > 0 and i > 0:
                # the additive drops into the trough
                d = seg(t, S.at("n13", fr) + 0.3, S.at("n13", fr) + 1.0)
                if 0 < d < 1:
                    x = 250 + i * 240
                    y = lerp(130, 410, ease_in(d))
                    if i == 1:
                        cv.rect(x - 22, y - 11, x + 22, y + 11, fill=(130, 190, 240), outline=BROWN, width=3, r=11)
                        cv.rect(x, y - 11, x + 22, y + 11, fill=(255, 255, 255), outline=BROWN, width=3, r=11)
                    else:
                        cv.poly([(x - 20, y), (x, y - 20), (x + 20, y), (x, y + 20)], fill=(120, 200, 110), outline=BROWN,
                                width=3)
    # n14: the new formula
    if n14["t0"] - 0.4 < t < n14["t1"] + 0.6:
        kp = ease_out(seg(t, n14["t0"] - 0.4, n14["t0"] + 0.1))
        out_ = ease_in(seg(t, n14["t1"] + 0.2, n14["t1"] + 0.6))
        oy = -420 * (1 - kp) - 500 * out_
        panel(cv, 40, 30 + oy, 920, 360 + oy, fill=(255, 255, 255), r=28)
        chip(cv, 480, 76 + oy, "畜產試驗所 新配方", pop(t, n14["t0"]), size=30, fill=(250, 196, 90))
        # scoops
        def scoop(x, y, col, label, n, k):
            if k <= 0:
                return
            for j in range(n):
                sx = x + (j - (n - 1) / 2) * 70
                cv.ellipse(sx, y, 30 * k, 22 * k, fill=col, outline=BROWN, width=3)
                cv.line([(sx + 26 * k, y - 6 * k), (sx + 54 * k, y - 26 * k)], fill=BROWN, width=6)
            cv.text(x, y + 52 * k, label, 28 * k, BROWN)
        scoop(220, 160 + oy, (246, 236, 214), "樹薯粉", 1, pop(t, S.at("n14", 0.33)))
        scoop(500, 160 + oy, (220, 180, 130), "碎糙米", 2, pop(t, S.at("n14", 0.42)))
        kr = pop(t, S.at("n14", 0.5))
        if kr > 0:
            cv.text(360, 160 + oy, "＋", 40 * kr, BROWN)
            cv.text(760, 160 + oy, "1 : 2", 64 * kr, RED, stroke=4, stroke_fill=(255, 255, 255))
        kbar = ease_in_out(seg(t, S.at("n14", 0.68), S.at("n14", 0.92)))
        if t > S.at("n14", 0.64):
            bx0, by0 = 140, 318 + oy
            cv.rect(bx0, by0 - 20, bx0 + 600, by0 + 20, fill=(240, 236, 230), outline=BROWN, width=3, r=20)
            if kbar > 0:
                cv.rect(bx0, by0 - 20, bx0 + 600 * 0.75 * kbar, by0 + 20, fill=(250, 180, 70), outline=BROWN, width=3, r=20)
            cv.text(bx0 + 690, by0, f"{round(75 * kbar)}%", 34, BROWN)
            cv.text(bx0 + 300, by0 - 38, "最多可取代的飼料比例", 22, (150, 110, 100))
    return cv


# ============================================================================
# 5. marbling: the motif, then the board
# ============================================================================

def motif(t):
    p = pre()
    m = ease_in_out(seg(t, S.at("n16", 0.0), S.at("n16", 0.5)))
    return Image.blend(p["big_scan"], p["big_slab"], m)


def scene_finale(t):
    n15, n16 = S.LINE["n15"], S.LINE["n16"]
    zoom0, zoom1 = S.at("n15", 0.55), S.at("n15", 0.95)
    dis0, dis1 = n15["t1"] + 0.1, n16["t0"]
    if t < dis1:
        zk = ease_in_out(seg(t, zoom0, zoom1))
        s = piglet_scale(t)
        x, cy = PIG_X[1], FLOOR_Y - 80 * s
        z_target = 205 / (74 * s)
        cam = Cam(lerp(480, x, zk), lerp(270, cy, zk), lerp(1, z_target, zk))
        a_scan = seg(t, S.at("n15", 0.8), n15["t1"])

        def body_fill(cv2, bx, by, rx, ry):
            if a_scan <= 0:
                return
            S_ = cv2.ss
            mask = Image.new("L", cv2.img.size, 0)
            ImageDraw.Draw(mask).ellipse([(bx - rx) * S_, (by - ry) * S_, (bx + rx) * S_, (by + ry) * S_],
                                         fill=int(255 * a_scan))
            full = Image.new("RGB", cv2.img.size)
            full.paste(motif(t), (int((bx - W / 2) * S_), int((by - H / 2) * S_)))
            cv2.img.paste(full, (0, 0), mask)
            cv2.d = ImageDraw.Draw(cv2.img)

        a = scene_barn(t, cam, body_fill)
        if t < dis0:
            return a
        b = board(t)
        a.img = Image.blend(a.img, b.img, ease_in_out(seg(t, dis0, dis1)))
        return a
    return board(t)


def board(t):
    n16 = S.LINE["n16"]
    cv = Canvas(W, H, SS, CREAM)
    dots_bg(cv, (255, 238, 226), (255, 222, 206))
    st = ease_in_out(seg(t, S.at("n16", 0.3), S.at("n16", 0.9)))
    by = lerp(640, 300, ease_out(seg(t, S.at("n16", 0.2), S.at("n16", 0.9))))
    cv.rect(480 - 300 + 6, by - 130 + 8, 480 + 300 + 6, by + 130 + 8, fill=(200, 150, 110), r=40)
    cv.rect(480 - 300, by - 130, 480 + 300, by + 130, fill=(236, 186, 130), outline=BROWN, width=5, r=40)
    cv.ellipse(480 + 250, by - 92, 13, 13, fill=CREAM, outline=BROWN, width=4)
    m = ease_in_out(seg(t, S.at("n16", 0.0), S.at("n16", 0.5)))
    rx0, ry0 = 205 / 74 * 105, 205
    rx1, ry1 = 330, 150
    rx, ry = lerp(rx0, rx1, m), lerp(ry0, ry1, m)
    rad = lerp(ry0, 22, m)
    sc = lerp(1, 0.68, st)
    cx, cy = 480, lerp(270, 300, st)
    layer = motif(t)
    if sc != 1:
        layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.BICUBIC)
    S_ = cv.ss
    mask = Image.new("L", cv.img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([(cx - rx * sc) * S_, (cy - ry * sc) * S_, (cx + rx * sc) * S_,
                                            (cy + ry * sc) * S_], radius=rad * sc * S_, fill=255)
    full = Image.new("RGB", cv.img.size)
    full.paste(layer, (int(cx * S_ - layer.width / 2), int(cy * S_ - layer.height / 2)))
    cv.img.paste(full, (0, 0), mask)
    cv.d = ImageDraw.Draw(cv.img)
    if st > 0.5:
        cv.rect(cx - rx * sc, cy - ry * sc, cx + rx * sc, cy + ry * sc, outline=BROWN, width=4, r=rad * sc)
    # 小花 cheers from the side
    kx = pop(t, S.at("n16", 0.7), 0.5)
    if kx > 0:
        draw_xiaohua(cv, lerp(1100, 840, min(kx, 1)), 400 + idle(t), s=0.6, facing=-1, mood="happy", blink=blinking(t))
        for i in range(3):
            sparkle(cv, 720 + i * 60, 250 - (i % 2) * 40, 14 * kx, a=t * 2 + i)
    kt = pop(t, n16["t0"] + 0.2, 0.5)
    if kt > 0:
        cv.text(480, 82, "好油花，選得出來，也養得出來", 46 * kt, BROWN, stroke=5 * kt, stroke_fill=(255, 255, 255))
    ke = pop(t, n16["t1"] + 0.6)
    if ke > 0:
        chip(cv, 480, 492, "潤讀 So We Read｜soweread.com", ke, size=26, fill=(255, 255, 255))
    return cv


# ============================================================================

def scene_for(ch, t):
    if ch == 0:
        return scene_title(t)
    if ch == 1:
        return scene_price(t)
    if ch == 2:
        return scene_pageant(t)
    if ch == 3:
        return scene_test(t)
    if ch == 4:
        return scene_barn(t)
    return scene_finale(t)


WIPE = 0.6


def render(t) -> Image.Image:
    ch = S.chapter_at(t)
    cv = scene_for(ch, t)
    t0 = S.CH_SPAN[ch][0] if ch else 0
    k = seg(t, t0, t0 + WIPE)
    if ch >= 1 and k < 1:
        old = scene_for(ch - 1, t)
        S_ = cv.ss
        r = ease_in_out(k) * 600
        mask = Image.new("L", cv.img.size, 0)
        d = ImageDraw.Draw(mask)
        d.ellipse([(480 - r) * S_, (270 - r) * S_, (480 + r) * S_, (270 + r) * S_], fill=255)
        ring = old.img.copy()
        dr = ImageDraw.Draw(ring)
        rr = r + 14
        dr.ellipse([(480 - rr) * S_, (270 - rr) * S_, (480 + rr) * S_, (270 + rr) * S_], fill=CH_COL.get(ch, (255, 200, 200)))
        ring.paste(cv.img, (0, 0), mask)
        cv.img = ring
        cv.d = ImageDraw.Draw(cv.img)
    chapter_tag(cv, t)
    caption(cv, t)
    img = cv.img.resize((W * OUT, H * OUT), Image.LANCZOS)
    fade = seg(t, S.DUR - 0.4, S.DUR)
    if fade > 0:
        img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), fade)
    return img
