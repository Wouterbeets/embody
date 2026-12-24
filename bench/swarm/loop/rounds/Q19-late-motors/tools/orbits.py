"""How often a walker circles a waypoint instead of reaching it, without and with the cure: orbits.py BODY.json PER_FAMILY [drawn]"""
import sys

import numpy as np

import fast
import look
from names import ESCAPE

p, per = look.load(sys.argv[1]), int(sys.argv[2])
P = np.tile(p, (3, 1))
P[:, ESCAPE] = 0, 1, 2
trials = [(f, 750000 + 1000 * i + s) for i, f in enumerate(fast.FAMILIES) for s in range(per)]
r, tr = fast.run(P, trials, 1, threads=3, trace=True, delays=None if len(sys.argv) > 3 else (0., 0))
for name, x, t in zip(("without", "1 s", "2 s"), r, tr):
    # an orbit: the heading of the walking frame turns by more than 4.5 rad while the same waypoint stays the goal
    turns = np.array([max(np.ptp(np.unwrap(path[path[:, 11] == w, 8])) for w in np.unique(path[:, 11])) for path in t])
    lost = turns > 4.5
    print(f"{name:8s} score {x[:, fast.SCORE].mean():.4f} falls {x[:, fast.FALLS].mean():.3f}  trials that circle {lost.sum()} of {len(x)}, their score {x[lost, fast.SCORE].mean() if lost.any() else 0:.3f}; lowest {np.sort(x[:, fast.SCORE])[:5].round(3)}", flush=True)
