#!/usr/bin/env python3
# sense: always
# resident: jsonl
import json
import sys

MISSING_AFTER = 6
KEEP = 60

known = {}
for line in sys.stdin:
    s = json.loads(line)
    t = s["tick"]
    known.setdefault(s["job"], [t, None])
    for r in s.get("receipts") or []:
        if r["job"] in known:
            known[r["job"]][1] = 1 if r["ok"] else 0
    for job in list(known):
        t0, v = known[job]
        if t - t0 > KEEP:
            del known[job]
        elif v is None and t - t0 >= MISSING_AFTER:
            known[job][1] = 2
    print(json.dumps({"rc": {j: v for j, (_, v) in known.items() if v is not None}}, separators=(",", ":")), flush=True)
