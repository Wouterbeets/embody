"""After the test: what each final reality was hiding, and how close the corrected numbers came.   truth.py RUNS"""
import json
import sys
from pathlib import Path

import numpy as np

import beliefs
import reality

errs = []
for i, s in enumerate((Path(__file__).parent / "SEEDS.txt").read_text().split()):
    d, notes = reality.draw("final", int(s)), json.loads((Path(sys.argv[1]) / f"final-{s}" / "calibrate.json").read_text())["notes"]
    t = np.r_[d["strength"][:12], min(d["strength"][12:]), d["delay"], d["payload"], d["payload"] * d["pay_x"], d["payload"] * d["pay_y"], d["grip"], d["stick"], d["damping"]]
    e = np.array([np.abs(np.array([v[0] for v in n["belief"].values()]) - t) / beliefs.SD for n in notes])
    errs.append(np.r_["0,2", np.abs(beliefs.MEAN - t) / beliefs.SD, e])
    print(i + 1, s, d["quirks"], {q: round(d[q], 3) for q in d["quirks"] if q in d and q != "encoder"}, "weakest leg motor", round(min(d["strength"][:12]), 2),
          "mean error at 0, 1, 3, 10, 30 tries", errs[-1].mean(1).round(2))
m = np.mean(errs, 0)
print("mean error in units of the first guess's spread; rows: 0, 1, 3, 10, 30 tries")
for g, c in (("all", slice(0, 20)), ("leg motors", slice(0, 12)), ("delay", 13), ("payload", 14), ("balance", slice(15, 17)), ("grip", 17), ("stick", 18), ("damping", 19)):
    print(f"{g:11s}", np.array([np.mean(r[c]) for r in m]).round(2))
