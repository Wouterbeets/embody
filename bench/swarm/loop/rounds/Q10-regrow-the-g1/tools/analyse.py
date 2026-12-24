#!/usr/bin/env python3
"""Tables for the report: analyse.py TRIALS.jsonl ARMS.json. The unit is the body; an arm is the mean of its four bodies."""
import itertools
import json
import statistics as st
import sys

rows = [json.loads(x) for x in open(sys.argv[1])]
arms = json.load(open(sys.argv[2]))         # {body name: arm}
fams = ["plain", "push", "payload", "slippery", "weak_leg"]
by = {}
for r in rows:
    by.setdefault(r["name"], {})[r["family"], r["seed"]] = r
want = set.union(*(set(v) for v in by.values()))
for name, v in by.items():
    if set(v) != want:
        sys.exit(f"{name} has {len(v)} of {len(want)} trials")
mean = {n: st.fmean(t["score"] for t in v.values()) for n, v in by.items()}


def paired(a, b):
    d = [by[a][k]["score"] - by[b][k]["score"] for k in want]
    return st.fmean(d), st.stdev(d) / len(d) ** .5


def exact(x, y):
    """Two-sided permutation test on the difference of two group means."""
    pool, n, seen = x + y, len(x), []
    for pick in itertools.combinations(range(len(pool)), n):
        a = [pool[i] for i in pick]
        b = [pool[i] for i in range(len(pool)) if i not in pick]
        seen.append(abs(st.fmean(a) - st.fmean(b)))
    return st.fmean(s >= abs(st.fmean(x) - st.fmean(y)) - 1e-12 for s in seen)


print("| body | arm | " + " | ".join(fams) + " | mean | falls | before 7 s | stands at | effort | against champion | against Q05 | crashes |")
print("|---|---|" + "---:|" * 13)
for n in sorted(by, key=lambda n: -mean[n]):
    v = by[n].values()
    f = [st.fmean(t["score"] for t in v if t["family"] == x) for x in fams]
    vs = ["" if n == b or b not in by else "{:+.3f} ± {:.3f}".format(*paired(n, b)) for b in ("champion", "q05")]
    g = lambda k: st.fmean(t["guards"][k] for t in v)
    print(f"| {n} | {arms.get(n, '')} | " + " | ".join(f"{x:.3f}" for x in f) + f" | **{mean[n]:.4f}** | {sum(t['guards']['falls'] for t in v):.0f} | "
          f"{sum(t.get('early_falls', 0) for t in v)} | {g('stand_s'):.2f} s | {g('effort'):.4f} | {vs[0]} | {vs[1]} | {sum('error' in t for t in v)} |")

group = {a: [mean[n] for n in mean if arms.get(n) == a] for a in ("notes", "none", "both", "code")}
if all(len(x) == 4 for x in group.values()):
    print("\n| arm | bodies | mean | lowest | highest | " + " | ".join(fams) + " | falls per trial |\n|---|---:|---:|---:|---:|" + "---:|" * 6)
    for a, x in group.items():
        mine = [t for n in by if arms.get(n) == a for t in by[n].values()]
        print(f"| {a} | {len(x)} | {st.fmean(x):.4f} | {min(x):.4f} | {max(x):.4f} | " + " | ".join(f"{st.fmean(t['score'] for t in mine if t['family'] == f):.3f}" for f in fams)
              + f" | {st.fmean(t['guards']['falls'] for t in mine):.2f} |")
    print()
    g = group
    for label, x, y in (("notes - both", g["notes"], g["both"]), ("notes - code", g["notes"], g["code"]), ("notes - none", g["notes"], g["none"]), ("both - code", g["both"], g["code"]),
                        ("having notes", g["notes"] + g["both"], g["none"] + g["code"]), ("having code", g["both"] + g["code"], g["notes"] + g["none"])):
        se = (st.variance(x) / len(x) + st.variance(y) / len(y)) ** .5
        print(f"{label}: {st.fmean(x) - st.fmean(y):+.4f} ± {se:.4f} (standard error over bodies), permutation p {exact(x, y):.3f}")
