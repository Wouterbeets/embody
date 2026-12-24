"""python score_real.py runs/real-13-59      counts, the exact sign test and the call that PREREG-REAL.md fixes"""
import json
import sys
from math import comb
from pathlib import Path

ARMS, KITCHENS, CAP = ("champion", "fair"), [k for k in range(13, 60) if k % 6], 120.0
R = {}
for a in ARMS:
    for k in KITCHENS:
        d = Path(sys.argv[1]) / a / f"k{k}"
        if (d / "ended").exists():
            r, w = json.loads((d / "receipt.json").read_text()), json.loads((d / "watch.json").read_text())
            held = r["held"] == 1
            R[a, k] = dict(held=held, t=r["sim_s"] if held else CAP, falls=r["falls"], carried=held and (w["rim_z"] or 0) > 0.03, far=w["far_z"],
                           thing=w["lang"].split("Pick the ")[1].split(" from the")[0])
both = [k for k in KITCHENS if all((a, k) in R for a in ARMS)]
print("kitchens with both visits:", len(both), "missing:", [k for k in KITCHENS if k not in both] or "none", "\n")
print("| body | finished | carried over the rim | median time when finished | falls |\n|---|---|---|---|---|")
for a in ARMS:
    rs = [R[a, k] for k in both]
    t = sorted(r["t"] for r in rs if r["held"])
    print(f"| {a} | {sum(r['held'] for r in rs)} / {len(rs)} | {sum(r['carried'] for r in rs)} | {t[len(t) // 2] if t else '-'} s | {sum(r['falls'] for r in rs)} |")


def sign(up, down):
    n, m = len(up) + len(down), min(len(up), len(down))
    return min(1.0, 2 * sum(comb(n, i) for i in range(m + 1)) / 2 ** n) if n else 1.0


up, down = [k for k in both if R["fair", k]["held"] and not R["champion", k]["held"]], [k for k in both if R["champion", k]["held"] and not R["fair", k]["held"]]
p = sign(up, down)
print(f"\nfinished: only the grasp {len(up)} {up}, only the champion {len(down)} {down}, p = {p:.4g}")
print("\nCALL:", "kitchens missing, no call" if len(both) < len(KITCHENS) else "not shown either way" if p >= 0.05 else
      "the grasp without touch beats the champion" if len(up) > len(down) else "the champion beats the grasp without touch")
q, s = [k for k in both if R["fair", k]["t"] < R["champion", k]["t"]], [k for k in both if R["fair", k]["t"] > R["champion", k]["t"]]
print(f"\nNot part of the call: the grasp was done sooner in {len(q)} kitchens, the champion in {len(s)} (not finished counts as {CAP:.0f} s), p = {sign(q, s):.4g}")
print("\n| kitchen | object | champion | grasp |\n|---|---|---|---|")
say = lambda r: (f"{r['t']:.1f} s" + (", carried" if r["carried"] else "") if r["held"] else f"no, raised {100 * r['far']:.0f} cm") + (f", {r['falls']} falls" if r["falls"] else "")
for k in both:
    print(f"| {k} | {R['fair', k]['thing']} | {say(R['champion', k])} | {say(R['fair', k])} |")
