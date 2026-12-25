#!/usr/bin/env python3
"""table.py DIR...   per family: trials, held, score, touched, sank below the floor, falls, and how close a miss came"""
import gzip
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

rows = defaultdict(list)
for d in sys.argv[1:]:
    for p in Path(d).glob("*-*.json"):
        j = json.loads(p.read_text())
        if (path := p.with_name(p.stem + ".path.gz")).exists():
            z = [json.loads(x)["pos"][2] for x in gzip.open(path, "rt")]
            j["sank"] = sum(v < -.08 for v in z) >= 5
        rows[j.get("body", "judge"), j["family"]].append(j)
for (body, f), js in sorted(rows.items()):
    held = [j for j in js if j["score"]]
    print(f"{body:10} {f:17} {len(js):3} trials  held {len(held):2}  score {statistics.fmean(j['score'] for j in js):.3f}  touched {sum(bool(j.get('touched')) for j in js):2}  "
          f"sank {sum(j.get('sank', False) for j in js)}  falls {statistics.fmean(j['guards']['falls'] for j in js):.1f}  invalid {statistics.fmean(j['guards']['invalid'] for j in js):.0f}  "
          f"void {sum(bool(j.get('void')) for j in js)}  held: {[(j.get('task'), j.get('kitchen'), j.get('held_s')) for j in held] if body != 'champion' else ''}")
