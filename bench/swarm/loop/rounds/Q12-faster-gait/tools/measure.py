"""Everything the report says about a gait beyond its score: measure.py FOUND.json|champion [trials per family] [first seed]"""
import json
import sys

import numpy as np

import fast

p = fast.P0 if sys.argv[1] == "champion" else np.array(json.load(open(sys.argv[1]))["p"])
n, seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 20, int(sys.argv[3]) if len(sys.argv) > 3 else 740000
trials = [(f, seed0 + 1000 * k + i) for k, f in enumerate(fast.FAMILIES) for i in range(n)]
r, trace = fast.run(p, trials, trace=True)
r, trace = r[0], trace[0]
print(fast.table(r, trials))
up = trace[:, 30:, 10] == 0                                     # from 3 s on, upright
speed = np.hypot(trace[:, 30:, 6], trace[:, 30:, 7])[up]
print(f"speed while upright: median {np.median(speed):.2f} m/s, tenth {np.quantile(speed, .1):.2f}, ninetieth {np.quantile(speed, .9):.2f}")
fell = r[:, fast.FALLS] > 0
print(f"{fell.sum()} of {len(r)} trials with a fall, mean score there {r[fell, fast.SCORE].mean() if fell.any() else 1:.3f}, elsewhere {r[~fell, fast.SCORE].mean():.3f}")
for t, x in zip(trials, r):
    if x[fast.SCORE] < .6:
        print(f"low: {t[0]} {t[1]} score {x[fast.SCORE]:.3f} falls {x[fast.FALLS]:.0f} at {x[fast.FALL_T:][:int(min(4, x[fast.FALLS]))].round(1).tolist()} s, went {x[fast.PROGRESS]:.0f} m")
