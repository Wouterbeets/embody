#!/usr/bin/env python3
"""Totals behind REPORT.md, from results/final.json. One mind is one unit; minds of an arm are averaged with equal weight.

    analyse.py [collect QUEUE FINALS INDEX]     collect gathers the printed output of `score.py final` first
"""
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLEAN = {"same": .523, "s1": .350, "s2": .504, "s3": .243}      # the same body on the same seeds, format never changes
OLD = ["weak_knee", "shove", "payload", "ice", "imu_bias", "new_firmware"]


def collect(queue, finals, index):
    arm = {e["run"]: e["arm"] for e in map(json.loads, open(index)) if "arm" in e}
    out = {}
    for line in open(queue):
        _, variant, name = line.split()
        got = {}
        for half in ("new", "old"):
            f = Path(finals) / f"{name}-{half}.txt"
            if half == "old" and name.startswith("BASE"):       # the old families don't depend on the variant
                f = Path(finals) / f"BASE-{name.split('-')[1].replace('rival', 'rival-frozen')}-old.txt"
            rows = [x.split(" ", 1) for x in f.read_text().splitlines() if "{" in x] if f.exists() else []
            if half == "new" and len(rows) != 4 or half == "old" and len(rows) != 6:
                continue                                        # stopped half way
            for v, j in rows:
                j = json.loads(j)
                key = "same" if v == variant else v.rsplit("-", 1)[1] if half == "new" else v
                got[key] = {k: j[k] for k in ("mean", "scores", "falls", "crash") if k in j}
        run, rev = name.rsplit("-r", 1) if not name.startswith("BASE") else (name, "0")
        out[name] = {"variant": variant, "arm": arm.get(run) or name.split("-")[1], "wakes": int(rev), **got}
    (HERE / "results/final.json").write_text(json.dumps(out, indent=0))


if __name__ == "__main__":
    if sys.argv[1:2] == ["collect"]:
        collect(*sys.argv[2:])
    data = json.loads((HERE / "results/final.json").read_text())
    base = data["BASE-hardcoded-quaternion-o1"]
    for fam in ("missing_field", "quaternion", "silent_units", "new_from_start"):
        for arm in ("rule", "hardcoded", "rival"):
            for wakes in (0, 1):
                g = [(n, d) for n, d in data.items() if d["variant"].startswith(fam) and d["arm"] == arm and d["wakes"] == wakes and "same" in d]
                if not g:
                    continue
                gap = {k: [d[k]["mean"] - CLEAN[k] for _, d in g] for k in CLEAN}
                cells = [f"{k} {st.fmean(x):+.3f} ({sum(y >= -.05 for y in x)}/{len(x)})" for k, x in gap.items()]
                sealed = [st.fmean(gap[k][i] for k in ("s1", "s2", "s3")) for i in range(len(g))]
                old = [max(base[f]["mean"] - d[f]["mean"] for f in OLD) for _, d in g if "ice" in d]
                print(f"{fam:15}{arm:10}{'after 1' if wakes else 'none   '} n={len(g):2} | {' | '.join(cells)} | sealed {st.fmean(sealed):+.3f} ({min(sealed):+.3f} to {max(sealed):+.3f})"
                      f" | old: worst family loses {max(old, default=float('nan')):+.3f}, {sum(o <= .02 for o in old)}/{len(old)}")
    print("after more wakes")
    for n, d in data.items():
        if d["wakes"] > 1 and "same" in d:
            print(f"{n:14}{d['arm']:10}{d['variant']:18}", {k: (d[k]["mean"], round(d[k]["mean"] - CLEAN[k], 3)) for k in CLEAN})
