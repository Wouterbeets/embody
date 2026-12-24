"""python score_thin.py runs/thin-500-563      counts, exact sign tests and the call that PREREG-THIN.md fixes"""
import json
import sys
from math import comb
from pathlib import Path

ARMS = ("blind", "trust", "touch")
R = {}
for a in ARMS:
    for f in sorted((Path(sys.argv[1]) / a).glob("*.jsonl")):
        e = json.loads(f.read_text().splitlines()[-1])
        if e["name"] == "receipt":
            R[a, e["payload"]["seed"]] = e["payload"]
seeds = sorted({s for _, s in R})
kinds = sorted({r["target"] for r in R.values()})
gaps = [(a, s) for a in ARMS for s in range(500, 564) if (a, s) not in R]
print("runs:", len(R), "missing:", gaps or "none", "\n")
print("| arm | carried | finished | finished at the first try | falls | highest N: median, worst | " + " | ".join(kinds) + " |\n|" + "---|" * (6 + len(kinds)))
for a in ARMS:
    rs = [R[a, s] for s in seeds if (a, s) in R]
    n, p = len(rs), sorted(r["peak_N"] for r in rs)
    each = [f"{sum(r['carried'] for r in rs if r['target'] == k)} / {sum(r['target'] == k for r in rs)}" for k in kinds]
    print(f"| {a} | {sum(r['carried'] for r in rs)} / {n} | {sum(r['held'] for r in rs)} / {n} | {sum(r['held'] and len(r['tries']) == 1 for r in rs)} | {sum(r['falls'] for r in rs)} "
          f"| {p[n // 2]:.0f}, {p[-1]:.0f} | " + " | ".join(each) + " |")


def sign(a, b, key, only=None):
    both = [s for s in seeds if (a, s) in R and (b, s) in R and (only is None or R[a, s]["target"] in only)]
    up, down = [s for s in both if R[a, s][key] and not R[b, s][key]], [s for s in both if R[b, s][key] and not R[a, s][key]]
    n, m = len(up) + len(down), min(len(up), len(down))
    p = min(1.0, 2 * sum(comb(n, i) for i in range(m + 1)) / 2 ** n) if n else 1.0
    print(f"{key}, {a} against {b}, {'+'.join(only) if only else 'all'}, {len(both)} kitchens: only {a} {len(up)} {up}, only {b} {len(down)} {down}, p = {p:.4g}")
    return p < 0.05 and len(up) > len(down)


print("\nThe two tests:")
asked, fair = sign("touch", "blind", "carried"), sign("touch", "trust", "carried")
print("\nCALL:", "missing runs, no call" if gaps else "touch helps on thin objects" if asked and fair else
      "only better than the grasp with the faulty empty-hand rule; touch itself not shown to help" if asked else "touch not shown to help on thin objects")
print("\nNot part of the call:")
sign("trust", "blind", "carried")
for b in ("blind", "trust"):
    sign("touch", b, "held")
    for k in kinds:
        sign("touch", b, "carried", [k])
