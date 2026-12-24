#!/usr/bin/env python3
"""Tables for the report: analyse.py TRIALS.jsonl [REFERENCE]. Every body must have the same trials. Pairs are compared trial by trial."""
import json
import statistics as st
import sys

FAMS = ["plain", "push", "payload", "slippery", "weak_leg", "spot", "hands"]
SEE, Z = .01, 1.960 + .8416         # the difference to see; two-sided 5 percent, 80 percent power
by = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    r["guards"].setdefault("sway", r["guards"].get("shake"))      # its name in the first comparison
    by.setdefault(r["name"], {})[r["family"], r["seed"]] = r
want = set.union(*(set(v) for v in by.values()))
missing = {n: len(want) - len(v) for n, v in by.items() if set(v) != want}
if missing:
    print(f"unfinished, using the trials all bodies have; missing: {missing}\n")
    want = set.intersection(*(set(v) for v in by.values()))
mean = {n: st.fmean(st.fmean(v[k]["score"] for k in want if k[0] == f) for f in FAMS) for n, v in by.items()}
order = sorted(by, key=lambda n: -mean[n])
ref = sys.argv[2] if len(sys.argv) > 2 else order[0]


def paired(a, b):
    """Mean difference, its standard error and the per-trial spread, with the families' own means taken out."""
    parts = [[by[a][k]["score"] - by[b][k]["score"] for k in want if k[0] == f] for f in FAMS]
    sd = st.fmean(st.variance(p) for p in parts) ** .5
    return st.fmean(map(st.fmean, parts)), sd / len(want) ** .5, sd


print(f"{len(want)} trials per body, {len(want) // len(FAMS)} per family\n")
print("| body | " + " | ".join(FAMS) + f" | mean | against {ref} | falls | worst sway | mean sway | stands at | effort | crashes |\n|---|" + "---:|" * (len(FAMS) + 8))
for n in order:
    v = [by[n][k] for k in want]
    g = [t["guards"] for t in v]
    fams = " | ".join(f"{st.fmean(t['score'] for t in v if t['family'] == f):.3f}" for f in FAMS)
    vs = "" if n == ref else "{:+.3f} ± {:.3f}".format(*paired(n, ref)[:2])
    print(f"| {n} | {fams} | **{mean[n]:.4f}** | {vs} | {sum(x['falls'] for x in g):.0f} | {max(x['sway'] for x in g):.2f} | {st.fmean(x['sway'] for x in g):.2f} | "
          f"{st.fmean(x['stand_s'] for x in g):.2f} s | {st.fmean(x['effort'] for x in g):.4f} | {sum('error' in t for t in v)} |")

print(f"\nTrials an exam needs to see +{SEE} (80 percent power, two-sided 5 percent):\n\n| pair | difference | spread of one paired trial | trials |\n|---|---:|---:|---:|")
for i, a in enumerate(order):
    for b in order[i + 1:]:
        if min(mean[a], mean[b]) > .5:
            d, se, sd = paired(a, b)
            print(f"| {a}, {b} | {d:+.3f} ± {se:.3f} | {sd:.3f} | {(Z * sd / SEE) ** 2:.0f} |")
