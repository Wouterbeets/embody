"""How far may each number of a body move before it costs anything? ranges.py BODY.json OUT.json
Every number that isn't zero, times 0.8 and 1.2, on the same 24 trials with drawn delays. Trials differ by chance: a loss under 0.03 is nothing."""
import json
import sys

import numpy as np

import fast
import look
from names import NAMES

p = look.load(sys.argv[1])
ids = [i for i in np.flatnonzero(p) if i not in (204, 205) and i < 137 or i >= 186 and i < 204]
P = np.tile(p, (2 * len(ids) + 1, 1))
for k, i in enumerate(ids):
    P[2 * k, i] *= .8
    P[2 * k + 1, i] *= 1.2
trials = [(f, 740000 + 1000 * i + s) for i, f in enumerate(fast.FAMILIES) for s in range(4)]
score = fast.run(P, trials, 1)[..., fast.SCORE].mean(1)
out = {NAMES[i]: {"value": round(float(p[i]), 4), "x0.8": round(float(score[2 * k] - score[-1]), 3), "x1.2": round(float(score[2 * k + 1] - score[-1]), 3)} for k, i in enumerate(ids)}
json.dump({"score": round(float(score[-1]), 4), "change of score": out}, open(sys.argv[2], "w"), indent=1)
for n, v in sorted(out.items(), key=lambda x: min(x[1]["x0.8"], x[1]["x1.2"])):
    print(f"{n:22s} {v['value']:9.3f}  x0.8 {v['x0.8']:+.3f}  x1.2 {v['x1.2']:+.3f}")
