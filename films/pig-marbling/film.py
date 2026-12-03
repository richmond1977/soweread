"""Picture for 'pig-marbling': render any time t to a PIL image."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

import marble
from canvas import (Canvas, arc_pts, back_out, clamp, ease_in, ease_in_out, ease_out, lerp, mix, rot,
                    seg)
from pig import INK, draw_pig
import timeline as T

W, H = T.W, T.H
SS = 2

# palette
NIGHT = (38, 26, 44)
CURTAIN = (112, 30, 48)
CURTAIN_DARK = (84, 20, 38)
FLOOR = (128, 82, 62)
FLOOR_LINE = (104, 64, 50)
CROWD = (24, 16, 28)
BANNER = (196, 48, 48)
CREAM = (250, 238, 214)
BARN = (214, 152, 96)
BARN_DARK = (186, 124, 76)
STRAW = (234, 196, 110)
WOOD = (150, 98, 58)
KITCHEN = (244, 230, 208)
BOARD = (196, 146, 96)

MON = (610, 34, 936, 262)  # monitor bezel box


OUT = 1  # output scale: 1 = 960x540, 2 = 1920x1080


def configure(ss, out=1):
    global SS, OUT, _cache
    SS, OUT = ss, out
    _cache = {}


_cache: dict = {}


def _pre():
    if _cache:
        return _cache
    # monitor scan window
    mx0, my0, mx1, my1 = MON
    ww, wh = int((mx1 - mx0 - 28) * SS), int((my1 - my0 - 46) * SS)
    g = marble.scan_gray(ww, wh, seed=3)
    yy, xx = np.mgrid[0:wh, 0:ww]
    ax, ay = ww / 2, -wh * 0.55
    ang = np.arctan2(xx - ax, yy - ay)
    r = np.hypot(xx - ax, yy - ay)
    fan = (np.abs(ang) < 0.52) & (r > wh * 0.62) & (r < wh * 1.55)
    fan = fan.astype(np.float32)
    rgb = np.stack([g * 0.9, g * 0.97, g], -1) * fan[..., None] + np.array([0.03, 0.04, 0.05]) * (1 - fan[..., None])
    _cache["mon_scan"] = marble.to_image(rgb)
    _cache["mon_fan"] = Image.fromarray((fan * 255).astype(np.uint8))
    _cache["mon_size"] = (ww, wh)
    # full-frame motif for act 5
    fw, fh = W * SS, H * SS
    sg = marble.scan_gray(fw, fh, seed=5)
    _cache["big_scan"] = marble.to_image(np.stack([sg * 0.9, sg * 0.97, sg], -1))
    _cache["big_slab"] = marble.to_image(marble.slab_rgb(fw, fh, seed=5))
    return _cache


# ============================================================================
# act 1-3: the auction stage
# ============================================================================

def stage_bg(cv: Canvas, t):
    cv.rect(0, 0, W, H, fill=NIGHT)
    # curtains
    for i in range(0, W + 60, 60):
        cv.rect(i, 0, i + 30, 330, fill=CURTAIN)
        cv.rect(i + 30, 0, i + 60, 330, fill=CURTAIN_DARK)
    cv.poly([(0, 0), (W, 0), (W, 40), (0, 40)], fill=CURTAIN_DARK)
    # runway floor in perspective
    cv.rect(0, 330, W, H, fill=FLOOR)
    for i in range(-8, 18):
        x_top = 480 + (i - 4.5) * 70
        x_bot = 480 + (i - 4.5) * 160
        cv.line([(x_top, 330), (x_bot, 540)], fill=FLOOR_LINE, width=2)
    cv.line([(0, 330), (W, 330)], fill=(70, 40, 34), width=4)


def spotlight(cv: Canvas, x, strength=1.0):
    """Additive-looking light pool: a translucent overlay."""
    s = cv.ss
    ov = Image.new("RGBA", cv.img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = int(55 * strength)
    d.polygon([((x - 60) * s, 0), ((x + 60) * s, 0), ((x + 230) * s, 440 * s), ((x - 230) * s, 440 * s)],
              fill=(255, 236, 190, a))
    d.ellipse([(x - 230) * s, 400 * s, (x + 230) * s, 480 * s], fill=(255, 236, 190, int(70 * strength)))
    cv.img.paste(Image.alpha_composite(cv.img.convert("RGBA"), ov).convert("RGB"))
    cv.d = ImageDraw.Draw(cv.img)


def banner(cv: Canvas, t):
    y = 70 - 140 * ease_in(seg(t, 3.6, 4.1))
    cv.rect(36, y - 30, 560, y + 30, fill=BANNER, outline=(120, 20, 24), width=4, r=8)
    cv.text(298, y, "優良種豬選拔暨拍賣會", 30, CREAM)


def crowd(cv: Canvas, t):
    up = ease_out(seg(t, *T.PADDLES_UP)) * (1 - ease_in(seg(t, 9.6, 10.0)))
    jump = math.sin(math.pi * seg(t, T.GAVEL_HIT, T.GAVEL_HIT + 0.35))
    heads = [(40, 0.0), (130, 0.6), (225, 1.7), (330, 2.2), (630, 0.9), (735, 1.3), (835, 2.9), (925, 0.4)]
    for i, (x, ph) in enumerate(heads):
        bob = math.sin(t * 2.2 + ph) * 3 - jump * (10 + 6 * (i % 3))
        y = 500 + (i % 2) * 14 + bob
        if i in (1, 4, 6):  # paddles
            py = lerp(560, 400 - (i % 3) * 18, up)
            cv.line([(x + 34, py + 70), (x + 34, py)], fill=(60, 44, 40), width=6)
            cv.rect(x + 6, py - 36, x + 62, py + 6, fill=CREAM, outline=CROWD, width=3, r=4)
            cv.text(x + 34, py - 15, str(12 + i * 7), 22, CROWD)
        cv.ellipse(x, y + 70, 62, 52, fill=CROWD)
        cv.ellipse(x, y, 34, 38, fill=CROWD)


def probe(cv: Canvas, t, back_y, x_rear, x_front):
    down = ease_out(seg(t, *T.PROBE_DOWN))
    up = ease_in(seg(t, *T.PROBE_UP))
    if down <= 0 or up >= 1:
        return None
    p = ease_in_out(T.probe_progress(t))
    x = lerp(x_rear, x_front, p)
    y = lerp(-80, back_y - 4, down) - 260 * up
    # cable
    cv.line([(x, y - 70), (x + 30, y - 160), (650, -20)], fill=(40, 40, 46), width=6)
    # wand
    cv.poly([(x - 16, y - 80), (x + 16, y - 80), (x + 22, y - 8), (x - 22, y - 8)], fill=(226, 230, 236),
            outline=(40, 40, 46), width=4)
    cv.rect(x - 26, y - 12, x + 26, y + 2, fill=(120, 190, 220), outline=(40, 40, 46), width=4, r=5)
    # gel glint while touching
    if 0 < T.probe_progress(t) < 1:
        cv.ellipse(x, y + 1, 30, 5, fill=(190, 230, 245))
    return x


def monitor(cv: Canvas, t):
    k = ease_out(seg(t, *T.MONITOR_IN))
    if k <= 0:
        return
    pre = _pre()
    dx = 420 * (1 - k)
    x0, y0, x1, y1 = MON
    x0 += dx
    x1 += dx
    cv.rect(x0, y0, x1, y1, fill=(52, 56, 64), outline=(20, 22, 26), width=5, r=14)
    cv.rect(x0 + 14, y0 + 14, x1 - 14, y1 - 32, fill=(8, 10, 12), r=4)
    # reveal scan columns up to the probe's progress
    p = T.probe_progress(t)
    ww, wh = pre["mon_size"]
    if p > 0:
        cut = int(ww * p)
        mask = pre["mon_fan"].copy()
        ImageDraw.Draw(mask).rectangle([cut, 0, ww, wh], fill=0)
        cv.paste(pre["mon_scan"], x0 + 14, y0 + 14, mask)
        # sweep line
        if p < 1:
            cv.line([(x0 + 14 + cut / cv.ss, y0 + 16), (x0 + 14 + cut / cv.ss, y1 - 34)],
                    fill=(140, 230, 255), width=2)
    # labels with leader lines (in the scan's own world)
    a_fat = seg(t, T.LABEL_FAT, T.LABEL_FAT + 0.25)
    a_imf = seg(t, T.LABEL_IMF, T.LABEL_IMF + 0.25)
    if a_fat > 0:
        c = mix((8, 10, 12), (255, 214, 102), a_fat)
        cv.text(x0 + 70, y1 - 16, "背脂", 22, c)
    if a_imf > 0:
        c = mix((8, 10, 12), (255, 140, 120), a_imf)
        cv.text(x0 + 200, y1 - 16, "肌內脂肪", 22, c)
    # power light
    cv.ellipse(x1 - 26, y1 - 16, 5, 5, fill=(90, 230, 120))


PODIUM_X = 830


def gavel(cv: Canvas, t):
    # podium on the right, under the monitor
    bx = PODIUM_X
    cv.rect(bx - 77, 300, bx + 77, 470, fill=(92, 56, 40), outline=(40, 24, 20), width=5, r=6)
    cv.rect(bx - 89, 288, bx + 89, 312, fill=(120, 74, 52), outline=(40, 24, 20), width=5, r=6)
    cv.ellipse(bx, 282, 46, 10, fill=(70, 44, 32), outline=(40, 24, 20), width=4)  # sound block
    raise_ = ease_out(seg(t, *T.GAVEL_RAISE))
    hit = ease_in(seg(t, T.GAVEL_HIT - 0.22, T.GAVEL_HIT))
    rebound = math.sin(math.pi * seg(t, T.GAVEL_HIT, T.GAVEL_HIT + 0.25)) * 0.25
    ang = 1.0 * raise_ * (1 - hit) + rebound  # 0 = head on the block
    px, py = bx + 136, 236  # pivot (hand), off to the right
    head_c = (bx, 252)
    hd = rot([head_c], px, py, ang)[0]
    hand = (px, py)
    cv.line([hand, hd], fill=(110, 64, 40), width=12)
    hx, hy = hd
    pts = [(hx - 46, hy - 20), (hx + 46, hy - 20), (hx + 46, hy + 20), (hx - 46, hy + 20)]
    cv.poly(rot(pts, hx, hy, ang + 0.0), fill=(130, 78, 48), outline=(40, 24, 20), width=5)
    # impact lines
    k = seg(t, T.GAVEL_HIT, T.GAVEL_HIT + 0.3)
    if 0 < k < 1:
        for a in (-2.4, -1.9, -1.2, -0.7):
            r0, r1 = 60 + 50 * k, 90 + 70 * k
            cv.line([(bx + r0 * math.cos(a), 270 + r0 * math.sin(a)),
                     (bx + r1 * math.cos(a), 270 + r1 * math.sin(a))], fill=(255, 226, 140), width=6)


def stamp(cv: Canvas, t):
    k = seg(t, T.GAVEL_HIT, T.GAVEL_HIT + 0.35)
    if k <= 0:
        return
    sc = back_out(k, 3.0)
    x, y = 470, 118
    w, h = 150 * sc, 70 * sc
    pts = [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]
    cv.poly(rot(pts, x, y, -0.12), fill=(255, 240, 220), outline=(204, 36, 40), width=9 * sc)
    cv.text(x, y + 2, "成交！", 88 * sc, (204, 36, 40))


def act_stage(t):
    cv = Canvas(W, H, SS, NIGHT)
    stage_bg(cv, t)
    x = T.boar_x(t)
    spotlight(cv, x, 1.0)
    banner(cv, t)
    monitor(cv, t)
    gavel(cv, t)
    phase, stride = T.boar_walk(t)
    hop = seg(t, *T.HOP)
    hop_y = -math.sin(math.pi * hop) * 70 if 0 < hop < 1 else 0
    squash = (-0.6 * math.sin(math.pi * hop) if 0 < hop < 1 else 0) + \
             0.8 * math.sin(math.pi * seg(t, T.HOP[1], T.HOP[1] + 0.2))
    scanning = T.PROBE_SLIDE[0] + 0.3 < t < T.PROBE_UP[0]
    floor_y = 420
    cy = floor_y - 105 * T.BOAR_S + hop_y
    info = draw_pig(cv, x, cy, s=T.BOAR_S, walk=phase, stride=stride, squash=squash, eye_closed=scanning)
    probe(cv, t, info["back_y"], x - 80 * T.BOAR_S, x + 80 * T.BOAR_S)
    stamp(cv, t)
    crowd(cv, t)
    # push into the monitor
    z = ease_in(seg(t, *T.TO_MONITOR))
    if z > 0:
        mx = (MON[0] + MON[2]) / 2
        my = (MON[1] + MON[3] - 18) / 2
        zoom = lerp(1, 3.05, z)
        fx, fy = lerp(480, mx, ease_in_out(z)), lerp(270, my, ease_in_out(z))
        cv.img = cv.zoomed(fx, fy, zoom)
        cv.d = ImageDraw.Draw(cv.img)
    return cv


# ============================================================================
# act 4-5: the barn, then the board
# ============================================================================

FLOOR_Y = 420
SACKS = [(250, "玉米", (240, 196, 60)), (480, "樹薯", (226, 210, 170)), (710, "糙米", (200, 160, 110))]
PIGLET_X = [235, 480, 725]


class Cam:
    def __init__(self, fx=480, fy=270, z=1.0):
        self.fx, self.fy, self.z = fx, fy, z

    def p(self, x, y):
        return ((x - self.fx) * self.z + W / 2, (y - self.fy) * self.z + H / 2)

    def s(self, v):
        return v * self.z


def piglet_scale(t):
    return lerp(0.36, 0.6, ease_in_out(seg(t, *T.GROW)))


def piglet_pose(t, i):
    """World (x, cy, s, walk, stride, head_dip) of piglet i."""
    s = piglet_scale(t)
    run = seg(t, *T.PIGLETS_RUN)
    xt = PIGLET_X[i]
    x0 = -160 - i * 120
    x = lerp(x0, xt, ease_out(run))
    walk = (x - x0) / (150 * 0.36) + i * 0.3
    stride = 1 - seg(t, T.PIGLETS_RUN[1] - 0.25 + i * 0.05, T.PIGLETS_RUN[1] + i * 0.05)
    eat = seg(t, T.PIGLETS_RUN[1], T.PIGLETS_RUN[1] + 0.3)
    nib = 0.5 + 0.5 * math.sin((t * 7 + i * 1.7))
    calm = 1 - 0.7 * seg(t, *T.ZOOM_PIG) if i == 1 else 1
    head_dip = eat * (0.75 + 0.25 * nib * calm)
    cy = FLOOR_Y - 105 * s
    return x, cy, s, walk, stride, head_dip


def barn(cv: Canvas, t, cam: Cam, body_fill_mid=None):
    P, S = cam.p, cam.s
    # wall planks
    cv.rect(0, 0, W, H, fill=BARN)
    for i in range(-10, 24):
        x0, _ = P(i * 64, 0)
        x1, _ = P(i * 64 + 4, 0)
        cv.rect(x0, 0, x1, H, fill=BARN_DARK)
    # window light
    wx0, wy0 = P(380, 40)
    wx1, wy1 = P(580, 150)
    cv.rect(wx0, wy0, wx1, wy1, fill=(255, 238, 190), outline=WOOD, width=S(8))
    mx, _ = P(480, 0)
    cv.line([(mx, wy0), (mx, wy1)], fill=WOOD, width=S(6))
    # floor
    _, fy = P(0, FLOOR_Y - 20)
    cv.rect(0, fy, W, H, fill=STRAW)
    for i in range(40):
        sx, sy = P((i * 97) % 980, FLOOR_Y + (i * 37) % 120)
        cv.line([(sx, sy), (sx + S(18), sy - S(5))], fill=(210, 170, 84), width=S(3))
    # sacks + pouring grain
    pour = seg(t, *T.POUR)
    for k, (sx_w, label, col) in enumerate(SACKS):
        tilt = 0.35 * ease_out(seg(t, T.POUR[0] - 0.3, T.POUR[0])) * (1 - seg(t, T.POUR[1], T.POUR[1] + 0.3))
        cx, cy = P(sx_w, 120)
        body = [(sx_w - 60, 40), (sx_w + 60, 40), (sx_w + 70, 170), (sx_w - 70, 170)]
        body = [P(*q) for q in rot(body, sx_w, 120, tilt * (1 if k % 2 == 0 else -1))]
        cv.poly(body, fill=(206, 176, 128), outline=(110, 80, 50), width=S(5))
        cv.text(cx, cy + S(12), label, S(30), (90, 60, 40))
        # mouth of the sack
        mx_w = sx_w + (1 if k % 2 == 0 else -1) * 40 * tilt / 0.35 * 0.6
        if 0 < pour < 1 or (t > T.POUR[0] and t < T.POUR[1] + 0.5):
            for j in range(70):
                ti = T.POUR[0] + j * 0.037
                if t < ti or ti > T.POUR[1]:
                    continue
                dt = t - ti
                y = 175 + 0.5 * 1800 * dt * dt
                if y > 405:
                    continue
                x = mx_w + math.sin(j * 12.9898) * 10
                gx, gy = P(x, y)
                cv.ellipse(gx, gy, S(5), S(4), fill=col, outline=(120, 90, 50), width=S(1))
    # piglets behind the trough
    for i in range(3):
        x, cy, s, walk, stride, dip = piglet_pose(t, i)
        px, py = P(x, cy)
        bf = body_fill_mid if i == 1 else None
        draw_pig(cv, px, py, s=S(s), walk=walk, stride=stride, head_dip=dip, body_fill=bf)
    # trough (foreground) with feed heap
    tx0, ty0 = P(110, 396)
    tx1, ty1 = P(850, 452)
    heap = ease_out(pour) * (1 - 0.4 * seg(t, 12.0, 14.0))
    for k, (sx_w, _, col) in enumerate(SACKS):
        hx, hy = P(sx_w, 398)
        cv.ellipse(hx, hy, S(110 * heap + 1), S(22 * heap + 1), fill=col, outline=(120, 90, 50), width=S(2))
    cv.poly([(tx0, ty0), (tx1, ty0), (tx1 - S(30), ty1), (tx0 + S(30), ty1)], fill=WOOD, outline=(80, 50, 30),
            width=S(6))
    cv.line([(tx0 + S(10), ty0 + S(12)), (tx1 - S(10), ty0 + S(12))], fill=(120, 76, 42), width=S(4))


def _motif_layer(t):
    """Act 5 motif as (rgb SS image, kind-mix) — scan becomes pork."""
    pre = _pre()
    m = ease_in_out(seg(t, *T.TO_SLAB))
    return Image.blend(pre["big_scan"], pre["big_slab"], m)


def act_barn(t):
    cv = Canvas(W, H, SS, BARN)
    # camera push into the middle piglet
    zk = ease_in_out(seg(t, *T.ZOOM_PIG))
    x, cy, s, *_ = piglet_pose(t, 1)
    z_target = 205 / (78 * s)
    cam = Cam(lerp(480, x, zk), lerp(270, cy, zk), lerp(1, z_target, zk))
    a_scan = seg(t, *T.SCAN_ON_BODY)

    def body_fill(cv2, bx, by, rx, ry):
        if a_scan <= 0:
            return
        S_ = cv2.ss
        mask = Image.new("L", cv2.img.size, 0)
        ImageDraw.Draw(mask).ellipse([(bx - rx) * S_, (by - ry) * S_, (bx + rx) * S_, (by + ry) * S_],
                                     fill=int(255 * a_scan))
        # the motif is fixed to the frame, centred on the body
        layer = _motif_layer(t)
        off = (int((bx - W / 2) * S_), int((by - H / 2) * S_))
        full = Image.new("RGB", cv2.img.size)
        full.paste(layer, off)
        cv2.img.paste(full, (0, 0), mask)
        cv2.d = ImageDraw.Draw(cv2.img)

    barn(cv, t, cam, body_fill_mid=body_fill)
    return cv


def board_scene(t):
    """After the dissolve: the motif alone, morphing to a slab and settling on a board."""
    pre = _pre()
    cv = Canvas(W, H, SS, KITCHEN)
    st = ease_in_out(seg(t, *T.SETTLE))
    # board appears under the slab
    by = lerp(620, 330, ease_out(seg(t, T.SETTLE[0] - 0.1, T.SETTLE[1])))
    cv.rect(480 - 300, by - 140, 480 + 300, by + 140, fill=BOARD, outline=(120, 80, 50), width=6, r=40)
    cv.ellipse(480 + 250, by - 100, 14, 14, fill=KITCHEN, outline=(120, 80, 50), width=4)
    # shape: ellipse (the body) -> slab rectangle
    m = ease_in_out(seg(t, *T.TO_SLAB))
    rx0, ry0 = 205 / 78 * 130, 205
    rx1, ry1 = 330, 150
    rx, ry = lerp(rx0, rx1, m), lerp(ry0, ry1, m)
    rad = lerp(ry0, 18, m)
    sc = lerp(1, 0.64, st)
    cx, cy = 480, lerp(270, 330, st)
    layer = _motif_layer(t)
    if sc != 1:
        layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.BICUBIC)
    mask = Image.new("L", cv.img.size, 0)
    S_ = cv.ss
    box = [(cx - rx * sc) * S_, (cy - ry * sc) * S_, (cx + rx * sc) * S_, (cy + ry * sc) * S_]
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=rad * sc * S_, fill=255)
    full = Image.new("RGB", cv.img.size)
    full.paste(layer, (int((cx * S_) - layer.width / 2), int((cy * S_) - layer.height / 2)))
    cv.img.paste(full, (0, 0), mask)
    cv.d = ImageDraw.Draw(cv.img)
    # title
    a = seg(t, T.TITLE, T.TITLE + 0.5)
    if a > 0:
        dy = 16 * (1 - ease_out(a))
        cv.text(480, 92 + dy, "好油花，選得出來，也養得出來", 46, mix(KITCHEN, INK, a))
        b = seg(t, T.TITLE + 0.5, T.TITLE + 1.0)
        cv.text(480, 506, "潤讀 So We Read｜soweread.com", 22, mix(KITCHEN, (120, 90, 70), b), bold=False)
    return cv


def iris(cv_new: Canvas, cv_old_img: Image.Image, k):
    """Open a circle of cv_new over the old image."""
    if k >= 1:
        return cv_new
    S_ = cv_new.ss
    r = ease_in_out(k) * 600
    mask = Image.new("L", cv_new.img.size, 0)
    ImageDraw.Draw(mask).ellipse([(480 - r) * S_, (300 - r) * S_, (480 + r) * S_, (300 + r) * S_], fill=255)
    out = cv_old_img.copy()
    out.paste(cv_new.img, (0, 0), mask)
    cv_new.img = out
    return cv_new


def render(t) -> Image.Image:
    if t < T.IRIS[0]:
        cv = act_stage(t)
    elif t < T.IRIS[1]:
        old = act_stage(min(t, T.TO_MONITOR[1]))
        cv = iris(act_barn(t), old.img, seg(t, *T.IRIS))
    elif t < T.DISSOLVE[0]:
        cv = act_barn(t)
    elif t < T.DISSOLVE[1]:
        a = act_barn(t)
        b = board_scene(t)
        k = ease_in_out(seg(t, *T.DISSOLVE))
        a.img = Image.blend(a.img, b.img, k)
        cv = a
    else:
        cv = board_scene(t)
    img = cv.img.resize((W * OUT, H * OUT), Image.LANCZOS)
    fade = seg(t, T.DUR - 0.35, T.DUR)
    if fade > 0:
        img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), fade)
    return img
