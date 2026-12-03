"""The film's one motif: the layered marbling, as an ultrasound scan and as pork belly.

Both looks are rendered from the same layer boundaries, so one can become the other.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

# Boundaries as fractions of height; layer 0 is the skin, then fat / lean alternate.
_BASE = [0.07, 0.15, 0.31, 0.40, 0.58, 0.66, 0.84]


def boundaries(w, h, seed=3):
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, w)
    out = []
    for i, b in enumerate(_BASE):
        amp = 0.012 + 0.02 * rng.random()
        y = b + amp * np.sin(2 * np.pi * (x * (1.2 + rng.random()) + rng.random()))
        y += 0.008 * np.sin(2 * np.pi * (x * (3.5 + 2 * rng.random()) + rng.random()))
        out.append(y * h)
    return np.array(out)  # (n, w)


def layer_index(w, h, seed=3):
    b = boundaries(w, h, seed)
    yy = np.arange(h)[:, None]
    idx = (yy[None, :, :] > b[:, None, :]).sum(axis=0)  # (h, w): 0..len(_BASE)
    return idx, b


def flecks(w, h, seed=9, density=0.0055):
    """Intramuscular fat flecks: small soft white streaks, as a 0..1 mask."""
    rng = np.random.default_rng(seed)
    m = np.zeros((h, w), np.float32)
    n = int(w * h * density / 40)
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(n):
        cx, cy = rng.random() * w, rng.random() * h
        lx, ly = (4 + rng.random() * 10) * w / 960 * 2, (1.2 + rng.random() * 1.8) * w / 960 * 2
        a = rng.normal(0, 0.25)
        x0, x1 = int(max(0, cx - lx * 2)), int(min(w, cx + lx * 2))
        y0, y1 = int(max(0, cy - lx * 2)), int(min(h, cy + lx * 2))
        if x1 <= x0 or y1 <= y0:
            continue
        X = xx[y0:y1, x0:x1] - cx
        Y = yy[y0:y1, x0:x1] - cy
        u = X * np.cos(a) + Y * np.sin(a)
        v = -X * np.sin(a) + Y * np.cos(a)
        m[y0:y1, x0:x1] = np.maximum(m[y0:y1, x0:x1], np.exp(-(u / lx) ** 2 - (v / ly) ** 2))
    return m


def slab_rgb(w, h, seed=3):
    """Raw pork belly cross-section, float RGB 0..1, shape (h, w, 3)."""
    idx, b = layer_index(w, h, seed)
    skin = np.array([0.86, 0.70, 0.56])
    fat = np.array([0.98, 0.95, 0.90])
    lean = np.array([0.80, 0.30, 0.32])
    img = np.zeros((h, w, 3))
    img[idx == 0] = skin
    is_fat = (idx % 2 == 1)
    img[is_fat] = fat
    img[(idx > 0) & ~is_fat] = lean
    # soft edges + subtle shading
    yy = np.arange(h)[:, None]
    for k in range(b.shape[0]):
        d = np.abs(yy - b[k][None, :])
        img *= (1 - 0.10 * np.exp(-(d / (h * 0.006)) ** 2))[..., None]
    fl = flecks(w, h, seed + 6) * ((idx > 0) & ~is_fat)
    img = img * (1 - fl[..., None]) + fat * fl[..., None]
    rng = np.random.default_rng(seed + 1)
    img *= 1 - 0.05 * rng.random((h, w))[..., None]
    return np.clip(img, 0, 1)


def lean_rgb(w, h, seed=4):
    """Lean pork: red with only a few flecks."""
    lean = np.array([0.80, 0.30, 0.32])
    img = np.ones((h, w, 3)) * lean
    fl = flecks(w, h, seed, density=0.0012)
    img = img * (1 - fl[..., None]) + np.array([0.98, 0.95, 0.90]) * fl[..., None]
    rng = np.random.default_rng(seed)
    img *= 1 - 0.05 * rng.random((h, w))[..., None]
    return np.clip(img, 0, 1)


def scan_gray(w, h, seed=3):
    """Ultrasound look of the same tissue: bright interfaces and flecks on speckle, 0..1."""
    idx, b = layer_index(w, h, seed)
    rng = np.random.default_rng(seed + 2)
    speckle = rng.random((h, w)) ** 3
    # light horizontal smear like an ultrasound
    k = 5
    sm = np.cumsum(speckle, axis=1)
    speckle = (sm[:, k:] - sm[:, :-k]) / k
    speckle = np.pad(speckle, ((0, 0), (k // 2, k - k // 2)), mode="edge")
    is_fat = (idx % 2 == 1)
    base = np.where(is_fat, 0.12, 0.30) * (0.5 + speckle)
    yy = np.arange(h)[:, None]
    lines = np.zeros((h, w))
    for k_ in range(b.shape[0]):
        d = np.abs(yy - b[k_][None, :])
        lines = np.maximum(lines, np.exp(-(d / (h * 0.007)) ** 2))
    fl = flecks(w, h, seed + 6) * ((idx > 0) & ~is_fat)
    g = base + 0.95 * lines + 0.8 * fl
    return np.clip(g, 0, 1)


def to_image(a):
    a = np.asarray(a)
    if a.ndim == 2:
        a = np.stack([a] * 3, -1)
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
