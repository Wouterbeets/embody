"""python score.py runs/DIR...   counts per arm and exact sign tests, from the receipts in the event logs"""
import json
import sys
from math import comb
from pathlib import Path

R = {}
for d in sys.argv[1:]:
    for f in sorted(Path(d).glob("*-*.jsonl")):
        e = json.loads(f.read_text().splitlines()[-1])
        if e["name"] == "receipt":
            R[e["payload"]["arm"], e["payload"]["seed"]] = e["payload"]
arms = [a for a in ("champion", "blind", "touch") if any(k[0] == a for k in R)]
print("| arm | kitchens | finished | carried | finished at the first try | median s | falls | median peak N | highest N |\n|---|---|---|---|---|---|---|---|---|")
for a in arms:
    rs = [r for (x, _), r in sorted(R.items()) if x == a]
    t, p = sorted(r["held_s"] for r in rs if r["held"]), sorted(r["peak_N"] for r in rs)
    print(f"| {a} | {len(rs)} | {sum(r['held'] for r in rs)} | {sum(r['carried'] for r in rs)} | {sum(r['held'] and len(r['tries']) == 1 for r in rs)} "
          f"| {t[len(t) // 2]} | {sum(r['falls'] for r in rs)} | {p[len(p) // 2]:.0f} | {p[-1]:.0f} |")
for a, b, k in (("touch", "champion", "held"), ("touch", "blind", "carried"), ("touch", "blind", "held"), ("blind", "champion", "held")):
    both = [s for (x, s) in R if x == a and (b, s) in R]
    if not both:
        continue
    up, down = [s for s in both if R[a, s][k] and not R[b, s][k]], [s for s in both if R[b, s][k] and not R[a, s][k]]
    n, m = len(up) + len(down), min(len(up), len(down))
    p = min(1.0, 2 * sum(comb(n, i) for i in range(m + 1)) / 2 ** n) if n else 1.0
    print(f"\n{k}, {a} against {b} on {len(both)} kitchens: only {a} {sorted(up)}, only {b} {sorted(down)}, p = {p:.4f}")
for a in arms:
    print(f"\nmissed by {a}:", ", ".join(f"{s} {r['target']}" for (x, s), r in sorted(R.items()) if x == a and not r["held"]) or "none")
