"""Mean score and wakes per version and world. Usage: table.py ROWS [ROWS...]"""
import json
import sys
from collections import defaultdict

cells, worlds, versions = defaultdict(list), [], []
for path in sys.argv[1:]:
    for r in map(json.loads, open(path)):
        cells[r["version"], r["world"]].append(r)
        r["world"] in worlds or worlds.append(r["world"])
        r["version"] in versions or versions.append(r["version"])
print("| version | " + " | ".join(worlds) + " | mean | wakes |")
print("|---" * (len(worlds) + 3) + "|")
for v in versions:
    means, wakes, line = [], [], []
    for w in worlds:
        rows = cells[v, w]
        if not rows:
            line.append("-")
            continue
        m, k = (sum(r.get(x, 0) for r in rows) / len(rows) for x in ("score", "wakes"))
        means.append(m), wakes.append(k)
        line.append(f"{m:.2f} ({k:.0f})")
    print(f"| {v} | " + " | ".join(line) + f" | {sum(means) / len(means):.3f} | {sum(wakes):.0f} |")
