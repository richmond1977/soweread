"""Sound for the long cut: narration + ducked music bed + effects on story's clock -> out/score2.wav"""
from __future__ import annotations

import wave

import numpy as np

import story as S

SR = S.SR
N = int(S.DUR * SR)
rng = np.random.default_rng(11)
MUS = np.zeros((N, 2))
SFX = np.zeros((N, 2))
VO = np.zeros(N)
VERB = np.zeros(N)


def tt(d):
    return np.arange(int(d * SR)) / SR


def env(d, a=0.002, decay=0.2):
    t = tt(d)
    return np.minimum(1, t / a) * np.exp(-t / decay)


def smooth(x, k):
    k = max(1, int(k))
    c = np.cumsum(np.concatenate([[0], x]))
    y = (c[k:] - c[:-k]) / k
    return np.concatenate([y, np.zeros(len(x) - len(y))])


def osc(f, d, shape="sine"):
    t = tt(d)
    fr = f(t) if callable(f) else np.full_like(t, f)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    if shape == "sine":
        return np.sin(ph)
    if shape == "tri":
        return 2 * np.abs(2 * ((ph / (2 * np.pi)) % 1) - 1) - 1
    return 2 * ((ph / (2 * np.pi)) % 1) - 1


def mtof(m):
    return 440 * 2 ** ((m - 69) / 12)


def put(bus, sig, t0, gain=1.0, pan=0.0, verb=0.15):
    i0 = int(t0 * SR)
    if i0 >= N or i0 < 0:
        return
    sig = sig[: N - i0] * gain
    bus[i0:i0 + len(sig), 0] += sig * np.sqrt(0.5 * (1 - pan))
    bus[i0:i0 + len(sig), 1] += sig * np.sqrt(0.5 * (1 + pan))
    VERB[i0:i0 + len(sig)] += sig * verb


# --- sounds ------------------------------------------------------------------------
def pop_snd(f0=500):
    d = 0.11
    return osc(lambda t: f0 * (1 + 2.2 * np.minimum(1, t / 0.05)), d) * env(d, 0.002, 0.035)


def ding(m=84):
    d = 0.9
    f = mtof(m)
    return (osc(f, d) + 0.4 * osc(f * 2.01, d) * env(d, 0.001, 0.15) + 0.2 * osc(f * 3.0, d) * env(d, 0.001, 0.08)) \
        * env(d, 0.002, 0.3)


def whoosh(d=0.5):
    n = rng.standard_normal(int(d * SR))
    n = smooth(n, 6) - smooth(n, 60)
    return n * np.sin(np.pi * tt(d) / d) ** 2 * 1.6


def step():
    d = 0.06
    return osc(lambda t: 260 - 900 * t, d) * env(d, 0.001, 0.015)


def beep(f):
    d = 0.07
    return osc(f, d) * env(d, 0.003, 0.03)


def knock():
    d = 0.4
    n = smooth(rng.standard_normal(int(d * SR)), 3) * env(d, 0.0005, 0.01)
    return n * 1.3 + osc(200, d) * env(d, 0.001, 0.07) + 0.5 * osc(840, d) * env(d, 0.001, 0.03)


def cheer(d=1.6):
    n = rng.standard_normal(int(d * SR))
    n = smooth(n, 4) - smooth(n, 40)
    t = tt(d)
    e = np.minimum(1, t / 0.08) * np.exp(-np.maximum(0, t - 0.3) / 0.45)
    claps = np.zeros(len(t))
    for _ in range(70):
        i = int(rng.random() * len(t) * 0.8)
        c = (rng.standard_normal(500) - smooth(rng.standard_normal(500), 3)) * np.exp(-np.arange(500) / 50)
        claps[i:i + 500] += c[: len(t) - i] * 0.6
    return (n * 1.2 + claps) * e


def oink(f0=420, d=0.2):
    t = tt(d)
    src = osc(lambda _t: f0 * (1 + 0.4 * _t / d) * (1 + 0.05 * np.sin(2 * np.pi * 30 * _t)), d, "saw")
    src = smooth(src, 4)
    pulse = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 36 * t))
    return src * pulse * np.sin(np.pi * t / d) ** 0.6 * 0.8


def buzz():
    d = 0.35
    return osc(150, d, "saw") * smooth(np.ones(int(d * SR)), 1) * env(d, 0.01, 0.2) * 0.5


def stamp():
    d = 0.3
    return smooth(rng.standard_normal(int(d * SR)), 10) * env(d, 0.001, 0.04) * 2 + osc(90, d) * env(d, 0.001, 0.08)


def grain():
    d = 0.012
    n = rng.standard_normal(int(d * SR))
    return (n - smooth(n, 3)) * env(d, 0.0003, 0.002)


def rise(f0, f1, d):
    t = tt(d)
    return osc(lambda t: f0 * (f1 / f0) ** (t / d), d, "tri") * np.sin(np.pi * t / d) ** 2


def thunk():
    d = 0.35
    return osc(lambda t: 70 + 60 * np.exp(-t / 0.02), d) * env(d, 0.001, 0.08) + \
        smooth(rng.standard_normal(int(d * SR)), 8) * env(d, 0.001, 0.015)


def mallet(m, d=0.5):
    f = mtof(m)
    return (osc(f, d) + 0.25 * osc(f * 4, d) * env(d, 0.001, 0.05)) * env(d, 0.002, 0.22)


def pluck_bass(m, d=0.5):
    return smooth(osc(mtof(m), d, "tri"), 6) * env(d, 0.004, 0.2)


# --- music bed: gentle mallet loop, 100 bpm, I - vi - IV - V in C ---------------------
BEAT = 0.6
CHORDS = [[60, 64, 67], [57, 60, 64], [53, 57, 60], [55, 59, 62]]
ROOTS = [36, 33, 29, 31]
t = 0.0
k = 0
while t < S.DUR - 2.5:
    bar = (k // 4) % 4
    ch = CHORDS[bar]
    beat = k % 4
    note = ch[[0, 1, 2, 1][beat]] + 12
    put(MUS, mallet(note), t, 0.28, pan=-0.3 + 0.2 * beat, verb=0.25)
    put(MUS, mallet(ch[(beat + 2) % 3] + 24, 0.3), t + BEAT / 2, 0.12, pan=0.35, verb=0.3)
    if beat in (0, 2):
        put(MUS, pluck_bass(ROOTS[bar] + 12), t, 0.4)
    sh = rng.standard_normal(int(0.04 * SR))
    put(MUS, (sh - smooth(sh, 3)) * env(0.04, 0.001, 0.012), t + BEAT / 2, 0.12, pan=0.2, verb=0)
    t += BEAT
    k += 1
# ending chord
for i, m in enumerate([60, 64, 67, 72, 76]):
    put(MUS, mallet(m, 2.5), S.LINE["n16"]["t0"] + 0.2 + i * 0.08, 0.3, pan=-0.4 + 0.2 * i, verb=0.5)

# --- narration -------------------------------------------------------------------------
for vid, l_ in S.LINE.items():
    v = S.load_vo(vid)
    v = v / (np.sqrt(np.mean(v ** 2)) + 1e-9) * 0.12
    i0 = int(l_["t0"] * SR)
    VO[i0:i0 + len(v)] += v[: N - i0]

# --- effects ---------------------------------------------------------------------------
A = S.at
L = S.LINE
pops = []
# title
put(SFX, rise(300, 900, 0.5), 0.0, 0.25)
pops += [0.5, 0.62, 0.74, 0.86, 1.3]
# chapter transitions
for ch, (a, _) in S.CH_SPAN.items():
    if ch >= 1:
        put(SFX, whoosh(0.6), a, 0.35, verb=0.2)
# ch1
put(SFX, whoosh(0.5), L["n01"]["t0"] - 0.6, 0.3)
pops += [A("n02", 0.42), A("n02", 0.62), L["n03"]["t0"] + 0.4]
put(SFX, ding(88), A("n02", 0.84), 0.35, pan=-0.3, verb=0.3)
put(SFX, oink(520, 0.16), A("n02", 0.86), 0.5, pan=0.6)
# ch2
x = L["n04"]["t0"] - 0.4
while x < L["n04"]["t0"] + 2.8:
    put(SFX, step(), x, 0.45, pan=-0.4, verb=0.05)
    x += 0.3
put(SFX, whoosh(0.4), L["n04"]["t0"] + 1.0, 0.25, pan=0.5)
pops += [A("n05", 0.42), A("n05", 0.6), A("n05", 0.8)]
for i in range(3):
    put(SFX, pop_snd(700), A("n05", 0.92) + i * 0.12, 0.35, pan=0.5)
for i in range(4):
    put(SFX, ding(79 + [0, 4, 7, 12][i]), A("n06", 0.32 + i * 0.16), 0.3, pan=-0.5 + i * 0.3, verb=0.25)
# ch3
pops += [L["n07"]["t0"] - 0.3, A("n08", 0.28), A("n08", 0.45), A("n08", 0.62), A("n08", 0.85)]
x = L["n09"]["t0"] + 0.3
i = 0
while x < L["n09"]["t1"] - 0.6:
    put(SFX, beep(1300 + 30 * i), x, 0.16, pan=0.5, verb=0.1)
    x += 0.3
    i += 1
pops += [A("n09", 0.42), A("n09", 0.58), A("n09", 0.82)]
sold = A("n10", 0.55)
put(SFX, knock(), sold, 0.9, pan=0.4, verb=0.3)
put(SFX, cheer(), sold + 0.05, 0.5, verb=0.3)
for i, m in enumerate([72, 76, 79, 84]):
    put(SFX, mallet(m, 0.6), sold + 0.1 + i * 0.09, 0.4, verb=0.3)
# ch4
for i in range(3):
    pops.append(A("n11", 0.15 + i * 0.12))
    put(SFX, oink(480 + 60 * i, 0.15), A("n11", 0.2 + i * 0.12), 0.45, pan=0.1 + 0.3 * i)
put(SFX, buzz(), A("n12", 0.1), 0.35)
pops += [A("n12", 0.5)]
put(SFX, stamp(), A("n12", 0.62), 0.6)
x = A("n13", 0.0)
while x < A("n13", 0.85):
    for pan in (-0.3, 0.2, 0.6):
        if rng.random() < 0.7:
            put(SFX, grain(), x + rng.random() * 0.01, 0.25 * rng.random() + 0.1, pan=pan, verb=0.05)
    x += 0.012 + 0.012 * rng.random()
pops += [A("n13", 0.3), A("n13", 0.62), A("n13", 0.8)]
x = A("n13", 0.3)
while x < L["n14"]["t0"]:
    put(SFX, smooth(rng.standard_normal(int(0.04 * SR)), 3) * env(0.04, 0.002, 0.01), x, 0.18, pan=rng.uniform(-0.2, 0.7))
    x += 0.16 + 0.06 * rng.random()
put(SFX, whoosh(0.4), L["n14"]["t0"] - 0.4, 0.3)
pops += [L["n14"]["t0"], A("n14", 0.33), A("n14", 0.42), A("n14", 0.5)]
put(SFX, rise(400, 1200, A("n14", 0.92) - A("n14", 0.68)), A("n14", 0.68), 0.15)
put(SFX, ding(91), A("n14", 0.93), 0.3, verb=0.3)
# ch5
put(SFX, rise(200, 500, A("n15", 0.5) - L["n15"]["t0"]), L["n15"]["t0"], 0.2)
put(SFX, whoosh(0.6), A("n15", 0.55), 0.3)
for i in range(5):
    put(SFX, beep(1500 + 80 * i), A("n15", 0.8) + i * 0.1, 0.16)
put(SFX, thunk(), A("n16", 0.9), 0.8)
put(SFX, pop_snd(600), L["n16"]["t1"] + 0.6, 0.3)
for p in pops:
    put(SFX, pop_snd(450 + 300 * rng.random()), p, 0.4, pan=rng.uniform(-0.4, 0.4), verb=0.1)

# --- mix ----------------------------------------------------------------------------------
vo_env = smooth(np.abs(VO), int(0.25 * SR))
vo_env = np.convolve(vo_env, np.ones(int(0.2 * SR)) / int(0.2 * SR), "same")
duck = 1 - 0.55 * np.clip(vo_env / 0.05, 0, 1)
MUS *= duck[:, None]

ir_len = int(1.4 * SR)
ir = smooth(rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / SR / 0.4), 3)
ir /= np.sqrt(np.sum(ir ** 2))
nfft = 1 << int(np.ceil(np.log2(N + ir_len)))
FV = np.fft.rfft(VERB, nfft)
vl = np.fft.irfft(FV * np.fft.rfft(ir, nfft), nfft)[:N]
vr = np.fft.irfft(FV * np.fft.rfft(np.roll(ir, 233), nfft), nfft)[:N]

mix = MUS * 0.9 + SFX + np.stack([VO, VO], 1) * 1.0
mix[:, 0] += vl * 0.35
mix[:, 1] += vr * 0.35
fade = np.clip((S.DUR - np.arange(N) / SR) / 0.4, 0, 1)
mix *= fade[:, None]
mix = np.tanh(mix * 1.1) / 1.1
mix *= 10 ** (-3 / 20) / np.max(np.abs(mix))
pcm = (mix * 32767).astype(np.int16)
with wave.open("out/score2.wav", "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("wrote out/score2.wav", round(len(pcm) / SR, 2), "s")
