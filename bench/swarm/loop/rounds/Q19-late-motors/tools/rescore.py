"""Score of practice runs at 2.5 m/s, from their raw logs: rescore.py PRACTICE_DIR...   (some runs were played before the track's pace went up)"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

FAMILIES = ("weak_knee", "shove", "payload", "ice", "imu_bias", "new_firmware")
for d in map(Path, sys.argv[1:]):
    got = []
    for f in sorted((d / "logs").glob("*.gz")):
        with gzip.open(f, "rt") as fh:
            got.append(json.loads(fh.readlines()[-1])["result"])
    score = [r["uptime"] * min(1, max(0, r["progress_m"] - r["skated_m"]) / 100) for r in got]
    by = {k: round(float(np.mean([s for s, r in zip(score, got) if r["family"] == k])), 3) for k in FAMILIES}
    guards = {k: round(float(np.mean([r["guards"][k] for r in got])), 3) for k in ("falls", "slide", "effort")}
    note = json.loads((d / "practice.json").read_text())["note"]
    print(f"{note}: {len(got)} trials, {np.mean(score):.4f}", by, guards, f"{np.mean([r['progress_m'] for r in got]) / 40:.2f} m/s along the route")
