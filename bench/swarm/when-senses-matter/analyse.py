"""Every number in the report.  python analyse.py RESULTS.jsonl"""
import json
import sys
from collections import defaultdict

import numpy as np

LIMIT = 12.                     # seconds; the main score is the share of visits done by then
rng = np.random.default_rng(0)


def load(path):
    t = defaultdict(dict)
    for line in open(path):
        r = json.loads(line)
        t[r["arm"], r["hidden"]][r["place"]] = r["time"] or np.inf
    places = sorted(next(iter(t.values())))
    assert all(sorted(v) == places for v in t.values()), "arms played different places"
    return {k: np.array([v[p] for p in places]) for k, v in t.items()}, len(places)


T, N = load(sys.argv[1])
PICK = rng.integers(0, N, (10000, N))


def won(arm, h, limit=LIMIT):
    return (T[arm, h] <= limit).astype(float)


def show(label, x):
    """x: one number per place. Mean and 95% interval, resampling whole places."""
    lo, hi = np.percentile(x[PICK].mean(1), (2.5, 97.5))
    print(f"{label:74s} {100*x.mean():+6.1f} [{100*lo:+.1f}, {100*hi:+.1f}]")
    return x.mean(), lo, hi


def gain(joints, h, limit=LIMIT, note=""):
    return won(joints + "+touch" + note, h, limit) - won(joints + note, h, limit)


def note_gain(arm, h, note="+note"):
    return won(arm + note, h) - won(arm, h)


print(f"{N} places. Done within {LIMIT:.0f} s, %")
hs = sorted({h for _, h in T})
print(f"{'arm':34s}" + "".join(f"{int(100*h):>7d}%" for h in hs) + "   (how much is hidden)")
for arm in dict.fromkeys(a for a, _ in T):
    print(f"{arm:34s}" + "".join(f"{100*won(arm, h).mean():8.1f}" if (arm, h) in T else "       -" for h in hs))
print("\nEverything hidden: % done by each time limit, and median seconds")
print(f"{'arm':34s}" + "".join(f"{s:>7d}s" for s in (4, 6, 8, 10, 12, 15, 20, 30)) + "  median")
for arm in dict.fromkeys(a for a, _ in T):
    if (arm, 1.) in T:
        print(f"{arm:34s}" + "".join(f"{100*won(arm, 1., s).mean():8.1f}" for s in (4, 6, 8, 10, 12, 15, 20, 30)) + f"{np.median(T[arm, 1.]):8.1f}")

print("\nGain from touch, points [95% interval]")
for j in ("clean", "rough"):
    for h in hs:
        show(f"{j} joints, {int(100*h)}% hidden", gain(j, h))
print("\nThe call")
a = show("A  touch, rough joints, all hidden", gain("rough", 1.))
b = show("B  A minus the same with nothing hidden", gain("rough", 1.) - gain("rough", 0.))
c = show("C  A minus the same with clean joints", gain("rough", 1.) - gain("clean", 1.))
g = show("   touch, clean joints, all hidden", gain("clean", 1.))
matters, hiding = a[0] >= .10 and a[1] > 0, b[1] > 0
if not matters:
    call = "touch does not pay here at all: neither explanation is tested"
elif hiding and c[1] > 0 and -.08 < g[1] and g[2] < .08:
    call = "hidden AND said by no other channel"
elif hiding and g[0] >= .10 and g[1] > 0:
    call = "hiding is enough"
else:
    call = "unsettled"
print("CALL:", call)
print("\nSecondary")
show("D  touch gain at the limit minus gain at 30 s (rough, all hidden)", gain("rough", 1.) - gain("rough", 1., 30.))
show("E  touch with the search minus touch without it (rough, all hidden)", won("rough+touch", 1.) - won("rough+touch, never searches", 1.))
show("   touch without the search minus no touch", won("rough+touch, never searches", 1.) - won("rough", 1.))
for arm in ("clean", "clean+touch", "rough", "rough+touch"):
    for h in (0., .5, 1.):
        show(f"F  own note, {arm}, {int(100*h)}% hidden", note_gain(arm, h))
show("F  note gain, all hidden minus nothing hidden (rough)", note_gain("rough", 1.) - note_gain("rough", 0.))
show("G  note gain without touch minus with touch (rough, all hidden)", note_gain("rough", 1.) - note_gain("rough+touch", 1.))
for arm in ("clean", "clean+touch", "rough", "rough+touch"):
    show(f"H  another place's note, {arm}, all hidden", note_gain(arm, 1., "+wrong note"))
