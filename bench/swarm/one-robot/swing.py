"""The underarm lob as numbers: joint targets for the waist, the right arm and hand over time. Standard library only: the body and the search share it.

A throw starts with the ball in the closed hand at READY, winds up, swings, and opens the fingers at `release`. The legs are not part of it:
they stay with the learned balance.
"""
import math

JOINTS = (12, 13, 14, 22, 23, 24, 25, 26, 27, 28)          # waist yaw, roll, pitch; right shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw
READY = (0., 0., 0., -.35, -.25, 0., .35, 1.5, 0., 0.)     # forearm out in front, palm up
LEFT = (.2, .3, 0., .6, 0., 0., 0.)                        # the other arm, out of the way
CLOSE = (0., -.6, -1.5, 1.3, 1.5, 1.3, 1.5)                # right hand: thumb 0 1 2, middle 0 1, index 0 1
OPEN = (0., .7, 0., 0., 0., 0., 0.)
KP = (150., 150., 150., 120., 120., 100., 120., 60., 30., 30.)
KD = (5., 5., 5., 3., 3., 2.5, 3., 1.5, .8, .8)
FINGER = (25., .5)
WIND, PAUSE, SWING, BACK = .8, .15, (.10, .19, .28, .40), .9     # s; the swing's knots count from its start
START = WIND + PAUSE


def smooth(t):
    t = min(1., max(0., t))
    return t * t * (3. - 2. * t)


def knots(p):
    """[(time, ten targets)]. p: {"wound": 10, "swing": 4 x 10, "release": s after the swing starts, "stretch": x}."""
    s = p.get("stretch", 1.)
    return [(START, p["wound"])] + [(START + s * t, k) for t, k in zip(SWING, p["swing"])]


def end(p):
    return START + p.get("stretch", 1.) * SWING[-1] + BACK


def release(p):
    return START + p.get("stretch", 1.) * p["release"]


def targets(p, t, turn=0.):
    """(ten joint targets, open?) at time t after the throw began. `turn` aims by twisting the waist."""
    K = knots(p)
    if t <= START:
        k = smooth(t / WIND)
        q = [a + (b - a) * k for a, b in zip(READY, p["wound"])]
        w = k
    elif t >= K[-1][0]:
        k = smooth((t - K[-1][0]) / BACK)
        q = [a + (b - a) * k for a, b in zip(K[-1][1], READY)]
        w = 1. - k
    else:
        i = next(i for i in range(1, len(K)) if t <= K[i][0])
        (a, x), (b, y) = K[i - 1], K[i]
        q, w = [u + (v - u) * (t - a) / (b - a) for u, v in zip(x, y)], 1.
    q[0] += turn * w
    return q, t >= release(p)


def terms(ds, turn):
    """What the landing point is linear in: a quadratic in the stretch (beyond the learned one) and the turn."""
    return 1., ds, turn, ds * ds, ds * turn, turn * turn


def aim(chart, x, y):
    """(stretch change, turn) whose charted landing is nearest to x ahead, y left."""
    at = lambda ds, tu: tuple(sum(c * t for c, t in zip(chart[k], terms(ds, tu))) for k in "xy")
    lo, hi, tm = *chart["ds"], chart["turn"]
    best = min(((lo + (hi - lo) * i / 40, tm * (j / 20 - 1)) for i in range(41) for j in range(41)), key=lambda u: math.dist(at(*u), (x, y)))
    for step in (.5, .25, .12, .06, .03):
        a, b = step * (hi - lo) / 40, step * tm / 20
        best = min(((min(hi, max(lo, best[0] + i * a)), min(tm, max(-tm, best[1] + j * b))) for i in range(-2, 3) for j in range(-2, 3)), key=lambda u: math.dist(at(*u), (x, y)))
    return best
