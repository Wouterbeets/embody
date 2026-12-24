"""Does a solution pass the point or hold it? For each untaught and badly told search: hip bend per pose, when the hand is closest, and
how long it stays within 4 cm (medians over 20 of the fresh trials)."""
import json
import sys

import numpy as np

sys.path.insert(0, "kit/lowrack")
from reach import HOLD, T0, play                    # noqa: E402

for arm in ("alone", "told_wrong"):
    for r in range(5):
        p = json.load(open(f"runs/{arm}-{r}.json"))["fresh"]["1920"]["params"]
        a, b = T0 + p[18] + p[19], T0 + p[18] + p[19] + HOLD
        near, when = [], []
        for s in range(5_000_000, 5_000_020):
            t = play(p, s)[1]
            when.append(min(t, key=lambda x: x["gap"])["t"])
            near.append(sum(x["gap"] <= .04 for x in t) * .05)
        out = sum(not a <= w <= b for w in when)
        print(f"{arm}-{r}: hip bend transit {p[0]:.0f}, low {p[6]:.0f}, high {p[12]:.0f}; closest at {np.median(when):.1f} s, "
              f"hold window {a:.1f} to {b:.1f} s, outside it in {out} of 20; within 4 cm for {np.median(near):.2f} s")
