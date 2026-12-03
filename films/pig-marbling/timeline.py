"""One clock for picture and sound. All times in seconds."""
import math

from canvas import ease_out, seg

FPS = 24
DUR = 18.0
W, H = 960, 540

# --- act 1: the boar walks the runway -------------------------------------
WALK_T0, WALK_T1 = 0.0, 3.4
WALK_X0, WALK_X1 = 70.0, 470.0
BOAR_S = 0.85
STRIDE_LEN = 150.0 * BOAR_S  # px per walk cycle

# --- act 2: ultrasound -----------------------------------------------------
PROBE_DOWN = (3.7, 4.3)
PROBE_SLIDE = (4.3, 7.3)
PROBE_UP = (7.4, 7.9)
MONITOR_IN = (3.8, 4.3)
LABEL_FAT = 6.0
LABEL_IMF = 6.6

# --- act 3: sold -------------------------------------------------------------
PADDLES_UP = (7.8, 8.2)
GAVEL_RAISE = (7.9, 8.35)
GAVEL_HIT = 8.6
HOP = (8.7, 9.25)

# --- act 4: the next generation eats ----------------------------------------
TO_MONITOR = (9.4, 10.1)   # push into the monitor
IRIS = (10.0, 10.6)        # iris open on the barn
POUR = (10.6, 13.2)
PIGLETS_RUN = (10.7, 11.6)
GROW = (11.6, 13.5)

# --- act 5: the marbling, on the board ----------------------------------------
ZOOM_PIG = (13.5, 14.4)
SCAN_ON_BODY = (13.9, 14.5)
DISSOLVE = (14.6, 15.1)
TO_SLAB = (15.1, 15.8)     # scan colours -> pork, shape -> slab
SETTLE = (15.5, 16.1)
THUNK = 16.1
TITLE = 16.2


def boar_x(t):
    return WALK_X0 + (WALK_X1 - WALK_X0) * ease_out(seg(t, WALK_T0, WALK_T1))


def boar_walk(t):
    """(phase in turns, stride 0..1)."""
    x = boar_x(t)
    phase = (x - WALK_X0) / STRIDE_LEN
    stride = 1.0 - seg(t, WALK_T1 - 0.6, WALK_T1)
    return phase, stride


def hoof_times():
    """Times a hoof lands: every half cycle of the walk."""
    out, last = [], 0
    n = int(DUR * FPS * 8)
    for i in range(n):
        t = i / (FPS * 8)
        if t > WALK_T1:
            break
        ph, st = boar_walk(t)
        k = math.floor(ph * 2 + 0.25)
        if k > last and st > 0.15:
            out.append(t)
            last = k
    return out


def probe_progress(t):
    return seg(t, *PROBE_SLIDE)


def beep_times():
    t, out = PROBE_SLIDE[0], []
    while t < PROBE_SLIDE[1]:
        out.append(t)
        t += 0.25
    return out
