"""Score and effects for 'pig-marbling', synthesized on the film's clock -> out/score.wav"""
from __future__ import annotations

import wave

import numpy as np

import timeline as T

SR = 48000
N = int(T.DUR * SR)
rng = np.random.default_rng(7)
L = np.zeros(N)
R = np.zeros(N)
BUS_VERB = np.zeros(N)


def add(sig, t0, gain=1.0, pan=0.0, verb=0.15):
    i0 = int(t0 * SR)
    if i0 >= N:
        return
    sig = sig[: N - i0] * gain
    gl, gr = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    L[i0:i0 + len(sig)] += sig * gl
    R[i0:i0 + len(sig)] += sig * gr
    BUS_VERB[i0:i0 + len(sig)] += sig * verb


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


def hp(x, k):
    return x - smooth(x, k)


def osc(freq_fn, d, shape="sine"):
    t = tt(d)
    f = freq_fn(t) if callable(freq_fn) else np.full_like(t, freq_fn)
    ph = 2 * np.pi * np.cumsum(f) / SR
    if shape == "sine":
        return np.sin(ph)
    if shape == "saw":
        return 2 * ((ph / (2 * np.pi)) % 1) - 1
    if shape == "tri":
        return 2 * np.abs(2 * ((ph / (2 * np.pi)) % 1) - 1) - 1


def biquad_bp(x, f0, q):
    w = 2 * np.pi * f0 / SR
    al = np.sin(w) / (2 * q)
    b0, b2 = al, -al
    a0, a1, a2 = 1 + al, -2 * np.cos(w), 1 - al
    b0, b2, a1, a2 = b0 / a0, b2 / a0, a1 / a0, a2 / a0
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for n in range(len(x)):
        xn = x[n]
        yn = b0 * xn + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, xn, y1, yn
        y[n] = yn
    return y


def mtof(m):
    return 440 * 2 ** ((m - 69) / 12)


# --- instruments ---------------------------------------------------------------
def kick():
    return osc(lambda t: 45 + 90 * np.exp(-t / 0.03), 0.35) * env(0.35, 0.001, 0.12)


def clap():
    n = rng.standard_normal(int(0.2 * SR))
    e = np.zeros_like(n)
    for k, o in enumerate([0, 0.011, 0.022]):
        i = int(o * SR)
        e[i:] += np.exp(-np.arange(len(e) - i) / SR / (0.008 if k < 2 else 0.07))
    return hp(smooth(n, 3), 30) * e * 0.8


def hat(open_=False):
    d = 0.18 if open_ else 0.05
    return hp(rng.standard_normal(int(d * SR)), 4) * env(d, 0.001, d / 3) * 0.35


def bass(m, d=0.42):
    s = osc(mtof(m), d, "saw")
    s = smooth(s, 18)
    return s * env(d, 0.004, 0.16) * 0.9


def hoof():
    d = 0.07
    n = hp(rng.standard_normal(int(d * SR)), 6) * env(d, 0.001, 0.012)
    tone = osc(380, d) * env(d, 0.001, 0.02)
    return (n * 0.6 + tone * 0.5)


def beep(f):
    d = 0.07
    return osc(f, d) * env(d, 0.003, 0.03) * np.minimum(1, (d - tt(d)) / 0.01)


def sweep(f0, f1, d):
    t = tt(d)
    return osc(lambda t: f0 * (f1 / f0) ** (t / d), d) * np.sin(np.pi * t / d) ** 2


def gavel_knock():
    d = 0.5
    n = smooth(rng.standard_normal(int(d * SR)), 3) * env(d, 0.0005, 0.01)
    body = osc(190, d) * env(d, 0.001, 0.08) + 0.6 * osc(820, d) * env(d, 0.001, 0.03)
    return n * 1.4 + body


def cheer(d=1.4):
    n = rng.standard_normal(int(d * SR))
    n = smooth(n, 4) - smooth(n, 40)
    t = tt(d)
    e = np.minimum(1, t / 0.08) * np.exp(-np.maximum(0, t - 0.3) / 0.45)
    mod = 1 + 0.4 * smooth(rng.standard_normal(len(t)), 2400) * 20
    claps = np.zeros(len(t))
    for _ in range(60):
        i = int(rng.random() * len(t) * 0.8)
        c = hp(rng.standard_normal(600), 3) * np.exp(-np.arange(600) / 60)
        claps[i:i + 600] += c[: len(t) - i] * 0.5
    return (n * mod * 1.6 + claps) * e


def grain_click():
    d = 0.012
    return hp(rng.standard_normal(int(d * SR)), 3) * env(d, 0.0003, 0.002)


def oink(f0=210, d=0.28, squeal=False):
    t = tt(d)
    f = f0 * (1.0 + (0.5 if squeal else -0.25) * t / d) * (1 + 0.04 * np.sin(2 * np.pi * 28 * t))
    src = osc(lambda _t: f, d, "saw")
    voice = biquad_bp(src, 650 if not squeal else 1100, 3) + 0.7 * biquad_bp(src, 1250 if not squeal else 2200, 4)
    grunt = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 34 * t))  # throaty pulse
    e = np.sin(np.pi * np.minimum(1, t / d)) ** 0.6
    return voice * grunt * e * 2.2


def mallet(m, d=0.6):
    f = mtof(m)
    return (osc(f, d) + 0.25 * osc(f * 4, d) * env(d, 0.001, 0.05)) * env(d, 0.002, 0.25)


def pad(ms, d, attack=0.6):
    t = tt(d)
    s = np.zeros(len(t))
    for m in ms:
        for det in (-0.08, 0.0, 0.08):
            s += osc(mtof(m + det), d, "saw")
    s = smooth(smooth(s, 12), 12) / (len(ms) * 3)
    e = np.minimum(1, t / attack) * np.minimum(1, (d - t) / 0.8)
    return s * e


def thunk():
    d = 0.35
    return osc(lambda t: 70 + 60 * np.exp(-t / 0.02), d) * env(d, 0.001, 0.08) + \
        smooth(rng.standard_normal(int(d * SR)), 8) * env(d, 0.001, 0.015) * 0.8


# --- arrangement ---------------------------------------------------------------
BEAT = 0.5  # 120 bpm
groove_end = T.GAVEL_HIT  # the band stops on the gavel
bass_line = [36, 36, 43, 46, 36, 36, 41, 43]  # C strut
b = 0
t = 0.0
while t < groove_end - 0.01:
    beat = b % 4
    add(kick(), t, 0.9 if beat in (0, 2) else 0.0)
    if beat in (1, 3):
        add(clap(), t, 0.55, pan=0.1, verb=0.3)
    add(hat(), t, 0.5, pan=-0.3)
    add(hat(), t + BEAT / 2, 0.35, pan=0.3)
    add(bass(bass_line[b % 8]), t, 0.45)
    t += BEAT
    b += 1

for ht in T.hoof_times():
    add(hoof(), ht, 0.6, pan=(T.boar_x(ht) - 480) / 600, verb=0.1)

add(oink(170, 0.32), 1.5, 0.5, pan=-0.1)

for i, bt in enumerate(T.beep_times()):
    add(beep(1300 + 50 * i), bt, 0.28, pan=0.5, verb=0.1)
add(sweep(300, 900, T.PROBE_SLIDE[1] - T.PROBE_SLIDE[0]), T.PROBE_SLIDE[0], 0.18, pan=0.5)

# bidding: paddles up
add(cheer(0.6) * 0.4, T.PADDLES_UP[0], 0.4, verb=0.2)
add(gavel_knock(), T.GAVEL_HIT, 1.0, pan=0.0, verb=0.35)
add(cheer(1.6), T.GAVEL_HIT + 0.04, 0.55, verb=0.3)
add(oink(260, 0.22, squeal=True), T.HOP[0] + 0.05, 0.55)
add(pad([60, 64, 67, 72], 1.0, 0.02), T.GAVEL_HIT, 0.25, verb=0.4)

# transition whoosh into the monitor
d = T.IRIS[1] - T.TO_MONITOR[0]
wh = smooth(rng.standard_normal(int(d * SR)), 6) * np.sin(np.pi * tt(d) / d) ** 2
add(wh, T.TO_MONITOR[0], 0.35, verb=0.3)

# barn: light mallet tune
tune = [72, 76, 79, 76, 74, 77, 81, 77, 72, 76, 79, 84, 83, 79, 76, 74]
t = T.IRIS[1]
k = 0
while t < T.ZOOM_PIG[1]:
    add(mallet(tune[k % len(tune)]), t, 0.32, pan=0.25 * np.sin(k), verb=0.3)
    if k % 2 == 0:
        add(mallet(48 + (0 if (k // 4) % 2 == 0 else 5), 0.9), t, 0.3, verb=0.2)
    t += BEAT / 2
    k += 1

# grain pouring
gt = T.POUR[0]
while gt < T.POUR[1] + 0.3:
    for pan in (-0.5, 0.0, 0.5):
        if rng.random() < 0.8:
            add(grain_click(), gt + rng.random() * 0.01, 0.25 + 0.15 * rng.random(), pan=pan, verb=0.05)
    gt += 0.008 + 0.01 * rng.random()

for i, ot in enumerate([10.95, 11.25, 11.55]):
    add(oink(300 + 40 * i, 0.18, squeal=True), ot, 0.4, pan=-0.6 + 0.2 * i)
# munching
mt = T.PIGLETS_RUN[1] + 0.2
while mt < T.ZOOM_PIG[0] + 0.3:
    add(smooth(rng.standard_normal(int(0.05 * SR)), 3) * env(0.05, 0.002, 0.012), mt, 0.25, pan=rng.uniform(-0.5, 0.5))
    mt += 0.14 + 0.05 * rng.random()
add(oink(200, 0.35), 13.0, 0.45, pan=0.0)

# the scan returns on the piglet, and becomes the slab
for i in range(6):
    add(beep(1500 + 80 * i), T.SCAN_ON_BODY[0] + i * 0.12, 0.22, verb=0.15)
d = T.TO_SLAB[1] - T.ZOOM_PIG[0]
add(sweep(220, 660, d), T.ZOOM_PIG[0], 0.2, verb=0.3)
add(pad([48, 55, 60, 64], T.THUNK - T.ZOOM_PIG[0] + 0.2, 1.2), T.ZOOM_PIG[0], 0.3, verb=0.4)
add(thunk(), T.THUNK, 0.9, verb=0.2)
# title chord
add(pad([53, 60, 64, 67, 72], T.DUR - T.TITLE, 0.25), T.TITLE, 0.5, verb=0.5)
for i, m in enumerate([72, 76, 79, 84]):
    add(mallet(m, 1.2), T.TITLE + i * 0.09, 0.3, pan=-0.3 + 0.2 * i, verb=0.5)

# --- reverb + master ---------------------------------------------------------
ir_len = int(1.3 * SR)
ir = rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / SR / 0.35)
ir = smooth(ir, 3)
ir /= np.sqrt(np.sum(ir ** 2))
nfft = 1 << int(np.ceil(np.log2(N + ir_len)))
verb = np.fft.irfft(np.fft.rfft(BUS_VERB, nfft) * np.fft.rfft(ir, nfft), nfft)[:N]
ir2 = np.roll(ir, 211)
verb2 = np.fft.irfft(np.fft.rfft(BUS_VERB, nfft) * np.fft.rfft(ir2, nfft), nfft)[:N]
L += verb * 0.5
R += verb2 * 0.5

# end fade matches the picture
fade = np.clip((T.DUR - np.arange(N) / SR) / 0.35, 0, 1)
L *= fade
R *= fade

st = np.stack([L, R], 1)
# gentle soft clip then normalise to -3 dBFS sample peak
st = np.tanh(st * 0.9) / 0.9
st *= 10 ** (-3 / 20) / np.max(np.abs(st))
pcm = (st * 32767).astype(np.int16)
with wave.open("out/score.wav", "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("wrote out/score.wav", pcm.shape[0] / SR, "s")
