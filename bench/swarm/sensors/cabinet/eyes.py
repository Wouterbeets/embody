#!/usr/bin/env python3
"""How far the handle the body reaches for lies from the true one, at its first reach. eyes.py DIR... (runs of watch.py)
Error in the door's axes, cm: right, deeper, up. `other`: nearest true handle is not in reach, it went for another cabinet."""
import json, math, sys
HANDLE = 0.045
for run in sys.argv[1:]:
    rows = [json.loads(l) for l in open(run + "/private/doors.jsonl")]
    f = None
    for l in open(run + "/state/events.jsonl"):
        e = json.loads(l)
        if e.get("name") == "task.phase" and e["payload"]["to"] == "ACT":
            f = e["payload"]["frame"]; break
    if not f:
        print(run.split("/")[-1], "never reached out"); continue
    c, s, best = math.cos(f[3]), math.sin(f[3]), None
    for h in rows[0]["doors"]:
        dx = {"l": HANDLE, "r": -HANDLE}[h["hinge"]]
        x, y, z = h["at"][0] + c * dx, h["at"][1] + s * dx, h["at"][2]
        ex, ey = f[0] - x, f[1] - y
        e = (c * ex + s * ey, -s * ex + c * ey, f[2] - z)
        if best is None or math.hypot(*e) < math.hypot(*best): best = e
    print(run.split("/")[-1], "%5.1f %5.1f %5.1f" % tuple(100 * v for v in best), "other cabinet" if math.hypot(*best) > .25 else "")
