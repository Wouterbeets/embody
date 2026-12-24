#!/usr/bin/env python3
"""where_error.py OUT...: how far off the body's own pose was in visits played by visit_senses.py with lidar and IMU."""
import json, math, sys
from pathlib import Path

for out in sys.argv[1:]:
    rows, at = [json.loads(l) for l in open(Path(out) / "private/where.jsonl")], {}
    yaw = lambda q: math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
    xy, z, turn = [], [], []
    for r in rows:
        if not r["ready"]:
            continue
        t, m = r["true"], r["mine"]
        d = yaw(t[3:]) - yaw(m[3:])
        if r["ep"] not in at:                   # the body's frame has its own origin and is square to the walls, whichever quarter turn that is
            k = round(d / (math.pi / 2)) * math.pi / 2
            at[r["ep"]] = k, t[0] - (math.cos(k) * m[0] - math.sin(k) * m[1]), t[1] - (math.sin(k) * m[0] + math.cos(k) * m[1])
        k, ox, oy = at[r["ep"]]
        xy.append(1000 * math.hypot(math.cos(k) * m[0] - math.sin(k) * m[1] + ox - t[0], math.sin(k) * m[0] + math.cos(k) * m[1] + oy - t[1]))
        z.append(1000 * abs(m[2] - t[2]))
        turn.append(abs(math.degrees((d - k + math.pi) % (2 * math.pi) - math.pi)))
    q = lambda v, p: round(sorted(v)[int(p * (len(v) - 1))], 2)
    print(json.dumps({"visit": out, "seconds": round(rows[-1]["tick"] / 500), "frames": rows[-1]["frames"], "lost": rows[-1]["lost"],
                      **{n: {"median": q(v, 0.5), "p95": q(v, 0.95), "worst": q(v, 1)} for n, v in (("xy_mm", xy), ("z_mm", z), ("yaw_deg", turn))}}))
