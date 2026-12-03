"""The clock for the long cut: narration lengths decide when everything happens."""
from __future__ import annotations

import json
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 24
W, H = 960, 540
SR = 48000

INTRO = 3.4      # title card before the first line
GAP = 0.55       # between lines in a chapter
CH_GAP = 1.5     # extra breath (and the chapter transition) between chapters
END_HOLD = 4.0   # end card after the last line

CHAPTERS = {1: "為什麼要油花？", 2: "種豬選美", 3: "科技檢定", 4: "吃什麼長大？", 5: "好油花"}


def load_vo(vid):
    """Narration line as float mono, edge silence trimmed."""
    with wave.open(os.path.join(HERE, "out", "vo", f"{vid}.wav")) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768
    env = np.convolve(np.abs(a), np.ones(480) / 480, "same")
    idx = np.nonzero(env > 0.01)[0]
    i0 = max(0, idx[0] - 960)
    i1 = min(len(a), idx[-1] + 2400)
    return a[i0:i1]


with open(os.path.join(HERE, "narration.json"), encoding="utf-8") as f:
    LINES = json.load(f)

LINE = {}      # id -> dict(t0, t1, cap, ch)
CH_SPAN = {}   # ch -> [t0, t1]
_t = INTRO
_prev_ch = None
for ln in LINES:
    n = len(load_vo(ln["id"])) / SR
    if _prev_ch is not None and ln["ch"] != _prev_ch:
        CH_SPAN[_prev_ch][1] = _t
        _t += CH_GAP
    if ln["ch"] not in CH_SPAN:
        CH_SPAN[ln["ch"]] = [_t - (CH_GAP if _prev_ch else INTRO), None]
    LINE[ln["id"]] = {"t0": _t, "t1": _t + n, "cap": ln["cap"], "ch": ln["ch"]}
    _t += n + GAP
    _prev_ch = ln["ch"]
DUR = round(_t - GAP + END_HOLD, 2)
CH_SPAN[_prev_ch][1] = DUR
CH_SPAN[1][0] = INTRO - 0.6


def at(vid, frac):
    """A moment inside a line: frac 0..1 of its spoken length."""
    l_ = LINE[vid]
    return l_["t0"] + (l_["t1"] - l_["t0"]) * frac


def chapter_at(t):
    for ch, (a, b) in CH_SPAN.items():
        if a <= t < b:
            return ch
    return 0


if __name__ == "__main__":
    for k, v in LINE.items():
        print(k, v["ch"], f"{v['t0']:6.2f} - {v['t1']:6.2f}", v["cap"])
    print("chapters", {k: (round(a, 2), round(b, 2)) for k, (a, b) in CH_SPAN.items()})
    print("DUR", DUR)
