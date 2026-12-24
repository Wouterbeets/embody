"""Arms against the first one, kitchen by kitchen.   python compare.py base=DIR hands=DIR ...   (DIR/<seed>.json from plain_kitchen.py)"""
import json
import sys
from math import comb
from pathlib import Path


def load(d):
    out = {}
    for f in Path(d).glob("*.json"):
        text = f.read_text().strip()
        if text:
            r = json.loads(text.splitlines()[-1])
            out[r["seed"]] = r
    return out


arms = [(n, load(d)) for n, d in (a.split("=") for a in sys.argv[1:])]
seeds = sorted(set.intersection(*(set(r) for _, r in arms)))
missing = {n: len(r) - len(seeds) for n, r in arms if len(r) != len(seeds)}
print(f"{len(seeds)} kitchens played by every arm" + (f"; left out because another arm lacks them: {missing}" if missing else ""))
print(f"{'arm':14}{'held':>6}{'1st try':>9}{'median s':>10}{'falls':>7}{'won':>5}{'lost':>6}{'p':>8}")
first = arms[0][1]
for n, r in arms:
    held = [s for s in seeds if r[s]["held"]]
    won, lost = (sum(a[s]["held"] and not b[s]["held"] for s in seeds) for a, b in ((r, first), (first, r)))
    k, m = won + lost, min(won, lost)
    p = min(1.0, 2 * sum(comb(k, i) for i in range(m + 1)) / 2 ** k) if k else 1.0         # exact two-sided sign test on the kitchens that differ
    t = sorted(r[s]["held_s"] for s in held)
    print(f"{n:14}{len(held):6}{sum(r[s]['tries'] == 1 for s in held):9}{t[len(t) // 2] if t else 0:10.1f}{sum(r[s]['falls'] for s in seeds):7}{won:5}{lost:6}{p:8.3f}")
