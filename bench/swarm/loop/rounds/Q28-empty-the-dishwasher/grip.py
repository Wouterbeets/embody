#!/usr/bin/env python3
"""Added after the results: is a dropped plate the fault of the last stage, or of the grip it was handed?

    python grip.py [RUNS_DIR]     for each whole-job run: how deep the lift gripped, how the palm turned in the put, and the jobs done by plate mass
"""
import json
import sys
from pathlib import Path

import run
import stages
import washer

RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "runs"
heavy = [washer.draw(s)["mass"] >= .30 for s in run.CHAIN_FRESH]
print(f"hand-made lift: grips {stages.HAND['lift']['depth']} cm below the rim\n")
print("episodes run           grip depth  palm turn  put done, isolated  whole job  light plates  heavy plates")
for b in ("96", "480"):
    for f in sorted(RUNS.glob("chain-*.json")):
        _, arm, r = f.stem.split("-")
        done = [len(t) == 3 and t["put"]["success"] for t in json.loads(f.read_text())["chain"][b]]
        lift, put = (json.loads((RUNS / f"{st}-{arm}-{r}.json").read_text()) for st in ("lift", "put"))
        light = [d for d, h in zip(done, heavy) if not h]
        dark = [d for d, h in zip(done, heavy) if h]
        print(f"{b:>8} {arm:5} {r}  {stages.named('lift', lift['means'][b])['depth']:17.1f} {stages.named('put', put['means'][b])['roll']:10.0f} {put['fresh'][b]['success']:19d} {sum(done):10d}"
              f" {f'{sum(light)} of {len(light)}':>13} {f'{sum(dark)} of {len(dark)}':>13}")
