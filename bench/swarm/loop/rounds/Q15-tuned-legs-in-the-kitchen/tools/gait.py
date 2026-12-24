#!/usr/bin/env python3
"""Compare the walking itself: seconds and metres of every walk that arrived. gait.py OUT_DIR

Which spot a walk aims at depends on what the eyes saw, so whole trials differ for reasons that have nothing to do with legs. A single walk
of a given length does not. Fits seconds = a + b x metres over the champion's arriving walks and shows how far each body is from that line.
"""
import json
import statistics as st
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_trials import DT, events_of  # noqa: E402

walks = {}
for f in sorted(Path(sys.argv[1]).glob("*.json")):
    body = json.loads(f.read_text())["body"]
    with tarfile.open(f.with_suffix(".tgz")) as t:
        files = {m.name: t.extractfile(m).read() for m in t if m.isfile() and ("state/" in m.name or "history/" in m.name)}
    pose = {}
    for line in files["./history/ticks.jsonl"].decode().splitlines():
        h = json.loads(line)
        pose[h["tick"]] = h["pos"][:2]
    mark = 0
    for e in events_of(files):
        if e["name"] != "embody.result":
            continue
        tick, r = e["payload"]["tick"], e["payload"]["result"]
        if r["id"] == "nav_walk" and r["kept"]:
            p = [pose[k] for k in range(-(-mark // 50) * 50, tick + 1, 50) if k in pose]
            length = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 for a, b in zip(p, p[1:]))
            walks.setdefault(body, []).append((length, (tick - mark) * DT, f.stem))
        mark = tick
ref = walks["champion"]
mx, my = st.mean(w[0] for w in ref), st.mean(w[1] for w in ref)
b = sum((w[0] - mx) * (w[1] - my) for w in ref) / sum((w[0] - mx) ** 2 for w in ref)
a = my - b * mx
print(f"champion line: {a:.2f} s + {b:.2f} s per metre")
for body, ws in walks.items():
    by = {}
    for x, y, trial in ws:
        by.setdefault(trial, []).append(y - a - b * x)
    m = [st.mean(v) for v in by.values()]          # one number per trial, because walks of one trial are alike
    print(f"{body:10} {len(ws):4} walks in {len(m)} trials, mean {st.mean(w[1] for w in ws):.2f} s, {st.mean(w[0] for w in ws):.2f} m, "
          f"off the line {st.mean(m):+.3f} s (se {st.stdev(m) / len(m) ** .5:.3f})")
