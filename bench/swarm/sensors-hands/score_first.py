"""python score_first.py OUT      counts, the exact sign test and the call that PREREG-FIRST.md fixes"""
import json
import sys
from math import comb
from pathlib import Path

ARMS, CAP = ("champion", "grasp", "push"), 120.0
VISITS = [(k, s) for k in (15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59) for s in (9101, 9102, 9103)]
if "--void" in sys.argv:                # the folder that void.py wrote: void starts are left out, the next sound seeds take their place
    sound = {k: json.loads((Path(sys.argv[sys.argv.index("--void") + 1]) / f"k{k}.json").read_text()) for k in dict.fromkeys(k for k, _ in VISITS)}
    print("void starts:", sum(not v for d in sound.values() for v in d.values()), "\n")
    VISITS = [(k, int(s)) for k, d in sound.items() for s in [s for s, ok in d.items() if ok][:3]]
R = {}
for a in ARMS:
    for k, s in VISITS:
        d = Path(sys.argv[1]) / a / f"k{k}-{s}"
        if not (d / "ended").exists():
            continue
        r, w = json.loads((d / "receipt.json").read_text()), json.loads((d / "watch.json").read_text())
        held, goes = r["held"] == 1, 0
        for line in open(d / "state/events.jsonl" if (d / "state").exists() else d / "events.jsonl"):
            e = json.loads(line)
            goes += e.get("name") == "task.phase" and e["payload"]["to"] == "ACT"
        R[a, k, s] = dict(held=held, first=held and goes <= 1, goes=goes, t=r["sim_s"] if held else CAP, falls=r["falls"], carried=held and (w["rim_z"] or 0) > 0.03,
                          thing=w["lang"].split("Pick the ")[1].split(" from the")[0])
full = [v for v in VISITS if all((a, *v) in R for a in ARMS)]
print("visits with all three bodies:", len(full), "missing:", [v for v in VISITS if v not in full] or "none", "\n")
print("| body | in the sink on the first go | finished | carried over the rim | median time when finished | falls |\n|---|---|---|---|---|---|")
for a in ARMS:
    rs = [R[(a, *v)] for v in full]
    t = sorted(r["t"] for r in rs if r["held"])
    print(f"| {a} | {sum(r['first'] for r in rs)} / {len(rs)} | {sum(r['held'] for r in rs)} | {sum(r['carried'] for r in rs)} | {t[len(t) // 2] if t else '-'} s | {sum(r['falls'] for r in rs)} |")


def sign(up, down):
    n, m = up + down, min(up, down)
    return min(1.0, 2 * sum(comb(n, i) for i in range(m + 1)) / 2 ** n) if n else 1.0


def versus(a, b, what):
    better = (lambda x, y: x["t"] < y["t"]) if what == "t" else (lambda x, y: x[what] and not y[what])
    up, down = sum(better(R[(a, *v)], R[(b, *v)]) for v in full), sum(better(R[(b, *v)], R[(a, *v)]) for v in full)
    return up, down, sign(up, down)


print()
for a, b in (("grasp", "champion"), ("push", "champion"), ("grasp", "push")):
    for what, say in (("first", "first go"), ("held", "finished"), ("t", "sooner")):
        up, down, p = versus(a, b, what)
        print(f"{a} against {b}, {say}: only {a} {up}, only {b} {down}, p = {p:.4g}")
up, down, p = versus("grasp", "champion", "first")
print("\nCALL:", "visits missing, no call" if len(full) < len(VISITS) else "not shown either way" if p >= 0.05 else
      "the new grasp lands more often on the first go than the champion" if up > down else "the champion lands more often on the first go than the new grasp")
print("\n| kitchen | seed | object | " + " | ".join(ARMS) + " |\n|---|---|---|---|---|---|")
say = lambda r: (f"{r['t']:.1f} s, " + ("first go" if r["first"] else f"{r['goes']} goes") if r["held"] else "no") + (", carried" if r["carried"] else "") + (f", {r['falls']} falls" if r["falls"] else "")
for v in full:
    print(f"| {v[0]} | {v[1]} | {R[('grasp', *v)]['thing']} | " + " | ".join(say(R[(a, *v)]) for a in ARMS) + " |")
