"""Not in the plan, added after the result: does it matter whose mismatches a body learned from?
Every calibrated body (10 tries) walks in every final reality, 24 of the exam's walks each.   swap.py RUNS"""
import sys
from pathlib import Path

import numpy as np

import reality
from analyse import sign_flip
from sim import Pool, make_trial
from train import score

seeds = [int(s) for s in (Path(__file__).parent / "SEEDS.txt").read_text().split()]
bodies = [np.load(Path(sys.argv[1]) / f"final-{s}" / "calibrate.npz")["calibrate_10"] for s in seeds]
pool, table = Pool(), []
for s in seeds:
    a = score(pool, bodies, [reality.world("final", s)] * 24, [make_trial(f"exam:final:{s}:{i}") for i in range(24)])
    table.append(a.mean(1))
    print(s, a.mean(1)[:, 0].round(2), flush=True)
t = np.array(table)                                              # reality, body, (score, fell, effort)
own = t[np.arange(12), np.arange(12)]
other = (t.sum(1) - own) / 11
d = own[:, 0] - other[:, 0]
print(f"own {own[:, 0].mean():.3f}, falls {own[:, 1].mean():.2f}; bodies calibrated on another reality {other[:, 0].mean():.3f}, falls {other[:, 1].mean():.2f}")
print(f"difference {d.mean():+.3f} (se {d.std(ddof=1) / 12 ** .5:.3f}, p {sign_flip(d):.4f}, better in {(d > 0).sum()} of 12)", d.round(2))
