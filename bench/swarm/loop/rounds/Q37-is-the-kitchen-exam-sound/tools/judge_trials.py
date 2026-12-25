#!/usr/bin/env python3
"""The judge's own trial() on practice trials, one after the other:  judge_trials.py BODY OUT_DIR FROM TO   (trial numbers within each family)"""
import json
import sys
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(LOOP))
import loop

body, out = Path(sys.argv[1]), Path(sys.argv[2])
spec = json.loads((LOOP / "kit/kitchen/track.json").read_text())
for s in range(int(sys.argv[3]), int(sys.argv[4])):
    for i, f in enumerate(spec["families"], 1):
        to = out / f"{f}-{1000 * i + s}.json"
        if not to.exists():
            got = loop.trial(spec, body, f, 1000 * i + s, out / "logs" / f"{f}-{1000 * i + s}.jsonl")
            print(json.dumps(got), flush=True)
            if not loop.failed(got):
                to.write_text(json.dumps(got))
