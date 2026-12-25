#!/usr/bin/env python3
"""Added after the first results came in: who puts a heavy plate down? Successes of the put stage by plate mass, and the way the palm faces.

    python mass.py [RUNS_DIR]     (needs the raw runs, with one row per fresh trial)
"""
import json
import sys
from pathlib import Path

import practice
import stages
import washer

RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "runs"
EDGES = (.22, .26, .30, .34, .38)
mass = [washer.draw(s)["mass"] for s in practice.FRESH]
bins = [[i for i, m in enumerate(mass) if a <= m < b] for a, b in zip(EDGES, EDGES[1:])]
print("put stage after 480 episodes; successes by plate mass (kg)")
print("run".ljust(13), "palm turn", *(f"{a:.2f}-{b:.2f} (n={len(k)})" for a, b, k in zip(EDGES, EDGES[1:], bins)))
for f in sorted(RUNS.glob("put-*-*.json")):
    r = json.loads(f.read_text())
    e = r["fresh"]["480"]["each"]
    print(f.stem.ljust(13), f"{stages.named('put', r['means']['480'])['roll']:9.0f}", *(f"{sum(e[i][1] for i in k):16d}" for k in bins))
