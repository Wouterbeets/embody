"""python score_fair.py runs/fair-700-795      counts, the exact sign test and the call that PREREG-FAIR.md fixes"""
import json
import sys
from math import comb
from pathlib import Path

ARMS, SEEDS = ("champion", "fair"), range(700, 796)
R = {}
for a in ARMS:
    for f in sorted((Path(sys.argv[1]) / a).glob("*.jsonl")):
        e = json.loads(f.read_text().splitlines()[-1])
        if e["name"] == "receipt":
            R[a, e["payload"]["seed"]] = e["payload"]
gaps = [(a, s) for a in ARMS for s in SEEDS if (a, s) not in R]
kinds = sorted({r["target"] for r in R.values()})
print("runs:", len(R), "missing:", gaps or "none", "\n")
print("| arm | finished | carried | finished at the first try | median s | falls | highest N: median, worst |\n" + "|---" * 7 + "|")
for a in ARMS:
    rs = [r for (x, _), r in sorted(R.items()) if x == a]
    n, p, t = len(rs), sorted(r["peak_N"] for r in rs), sorted(r["held_s"] for r in rs if r["held"])
    print(f"| {a} | {sum(r['held'] for r in rs)} / {n} | {sum(r['carried'] for r in rs)} / {n} | {sum(r['held'] and len(r['tries']) == 1 for r in rs)} | {t[len(t) // 2]} "
          f"| {sum(r['falls'] for r in rs)} | {p[n // 2]:.0f}, {p[-1]:.0f} |")
print("\nFinished by object:\n\n| arm | " + " | ".join(kinds) + " |\n" + "|---" * (1 + len(kinds)) + "|")
for a in ARMS:
    print(f"| {a} | " + " | ".join(f"{sum(r['held'] for (x, _), r in R.items() if x == a and r['target'] == k)} / {sum(x == a and r['target'] == k for (x, _), r in R.items())}" for k in kinds) + " |")
both = [s for s in SEEDS if all((a, s) in R for a in ARMS)]
up = [s for s in both if R["fair", s]["held"] and not R["champion", s]["held"]]
down = [s for s in both if R["champion", s]["held"] and not R["fair", s]["held"]]
n, m = len(up) + len(down), min(len(up), len(down))
p = min(1.0, 2 * sum(comb(n, i) for i in range(m + 1)) / 2 ** n) if n else 1.0
print(f"\nfinished, fair against champion, {len(both)} kitchens: only fair {len(up)} {up}, only champion {len(down)} {down}, p = {p:.4g}")
print("\nCALL:", "missing runs, no call" if gaps else "not shown either way" if p >= 0.05 else
      "the corrected grasp without touch beats the champion" if len(up) > len(down) else "the champion beats the corrected grasp without touch")
