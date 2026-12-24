#!/usr/bin/env python3
"""Get-ups that failed, by body and delay: getups.py TRIALS.jsonl. Failed: not standing at 6 s, a fall after standing, or not standing at the end."""
import json
import statistics as st
import sys

rows = [json.loads(x) for x in open(sys.argv[1])]
names, fams = list(dict.fromkeys(r["name"] for r in rows)), list(dict.fromkeys(r["family"] for r in rows))
BANDS = ((4, 8), (9, 12), (13, 16), (17, 20))
bad = lambda r: "error" in r or not r["at_6"] or not r["at_end"] or r["guards"]["falls"] > 0      # noqa: E731


def cell(rs):
    return f"{sum(map(bad, rs))} of {len(rs)}, {st.fmean(r.get('down_s', 8) for r in rs):.2f} s" if rs else ""


print("Failed get-ups, and mean seconds not standing in the first 8\n")
print("| body | all | not up at 6 s | " + " | ".join(f"{a} to {b} ms" for a, b in BANDS) + " | " + " | ".join(fams) + " |\n|---|" + "---|" * (2 + len(BANDS) + len(fams)))
for n in names:
    mine = [r for r in rows if r["name"] == n]
    print(f"| {n} | {cell(mine)} | {sum(not r.get('at_6') for r in mine)} | " + " | ".join(cell([r for r in mine if a <= r["late_ms"] <= b]) for a, b in BANDS)
          + " | " + " | ".join(cell([r for r in mine if r["family"] == f]) for f in fams) + " |")
