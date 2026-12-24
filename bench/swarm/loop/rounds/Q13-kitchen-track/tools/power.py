#!/usr/bin/env python3
"""How many trials does a kitchen exam need?   power.py '{"OpenDrawer": [held_rate, flip_rate], ...}' [GAIN]

held_rate: share of scenes the champion holds. flip_rate: how often the same scene comes out differently on a repeat.
Each scene gets its own chance p of being held, drawn from the Beta distribution with that mean and that flip rate, so two bodies agree
on easy and on hopeless scenes and differ by luck in between. The candidate turns a share of the champion's misses into holds.
The loop's rule is applied as written, with a normal approximation of the sign-flip test (first exam of a reign, p <= 0.05).
"""
import json
import sys

import numpy as np

SIMS, HELD, MIN_GAIN, Z = 4000, 0.93, 0.03, 1.645
rng = np.random.default_rng(0)


def scenes(mean, flip, shape):
    mean = min(max(mean, 0.02), 0.98)
    top = 2 * mean * (1 - mean)                 # the flip rate if every scene were equally uncertain
    share = min(max(flip / top, 0.02), 0.98)    # a + b = share / (1 - share)
    k = share / (1 - share)
    return rng.beta(mean * k, (1 - mean) * k, shape)


def promoted(tasks, n, extra, family_loss):
    """Share of exams passed. extra[task] is the chance that the candidate rescues a trial it would have missed."""
    gains, squares = [], 0.0
    for t, (mean, flip) in tasks.items():
        p = scenes(mean, flip, (SIMS, n))
        a = rng.random(p.shape) < p
        b = (rng.random(p.shape) < p) | (rng.random(p.shape) < extra[t])
        d = HELD * (b.astype(float) - a)
        gains.append(d.mean(1))
        squares = squares + (d ** 2).sum(1)
    g = np.array(gains)
    total = n * len(tasks)
    ok = (g.mean(0) >= MIN_GAIN) & (g.mean(0) * total >= Z * np.sqrt(squares + 1e-9)) & (g.min(0) >= -family_loss)
    return ok.mean()


def main(tasks, gain=0.05):
    room = {t: 1 - m for t, (m, _) in tasks.items()}
    spread = {t: gain / HELD / (sum(room.values()) / len(tasks)) for t in tasks}
    weak = sorted(room, key=room.get)[-2:]
    focus = {t: (min(1.0, gain * len(tasks) / HELD / sum(room[w] for w in weak)) if t in weak else 0.0) for t in tasks}
    none = {t: 0.0 for t in tasks}
    print(f"gain {gain:+.2f}; share of exams that promote")
    print("trials/task  total | " + " | ".join(f"family_loss {f:<5} no gain  spread  2 tasks" for f in (0.05, 0.10, 0.20)))
    for n in (12, 20, 30, 40, 60, 80, 120):
        cells = [" ".join(f"{promoted(tasks, n, e, f):7.3f}" for e in (none, spread, focus)) for f in (0.05, 0.10, 0.20)]
        print(f"{n:11d} {n * len(tasks):6d} | " + " | ".join(f"{'':17} {c}" for c in cells))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(json.loads(sys.argv[1]), *map(float, sys.argv[2:3]))
