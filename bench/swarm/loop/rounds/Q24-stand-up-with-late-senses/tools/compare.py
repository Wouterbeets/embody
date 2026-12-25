#!/usr/bin/env python3
"""Bodies with and without a delay that jitters: compare.py TRIALS.jsonl. The change is taken trial by trial against the same body's first jitter value."""
import json
import statistics as st
import sys

rows = [json.loads(x) for x in open(sys.argv[1])]
names, fams, levels = (list(dict.fromkeys(r[k] for r in rows)) for k in ("name", "family", "jitter"))
print("| body | jitter, ms | " + " | ".join(fams) + " | mean | change | falls | sway |\n|---|---:|" + "---:|" * (len(fams) + 4))
for n in names:
    at = {j: {(r["family"], r["seed"]): r for r in rows if r["name"] == n and r["jitter"] == j} for j in levels}
    for j in (j for j in levels if at[j]):          # not every body ran with every value
        mine, d = at[j], [r["score"] - at[levels[0]][k]["score"] for k, r in at[j].items()]
        change = "" if j == levels[0] else f"{st.fmean(d):+.3f} ± {st.stdev(d) / len(d) ** .5:.3f}"
        print(f"| {n} | {j:g} | " + " | ".join(f"{st.fmean(r['score'] for k, r in mine.items() if k[0] == f):.3f}" for f in fams)
              + f" | **{st.fmean(r['score'] for r in mine.values()):.3f}** | {change} | {sum(r['guards']['falls'] for r in mine.values())} | {st.fmean(r['guards']['sway'] for r in mine.values()):.2f} |")
