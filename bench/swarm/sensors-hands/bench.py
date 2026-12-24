"""One seed, one arm, 90 s of PickPlaceCounterToSink in the plain kitchen, with an event log.

    python bench.py --body DIR --arm champion|blind|touch|nokey --seed 3 --out runs/dev

champion: the body as it is. blind, touch: the body with the grasp, without and with the cells. nokey: the body with the grasp in its
normal setting while state["senses"] is missing; it must do what the champion does, tick for tick.
Needs ../sensors on the path (PYTHONPATH) and MuJoCo 3.3.1. The truth below (heights, forces) is for the score only, no body sees it.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

import mujoco
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--body", required=True)
ap.add_argument("--arm", required=True, choices=("champion", "blind", "touch", "nokey"))
ap.add_argument("--seed", type=int, required=True)
ap.add_argument("--seconds", type=float, default=90)
ap.add_argument("--out", required=True)
a = ap.parse_args()
os.environ["GRASP"] = "blind" if a.arm == "blind" else "touch"
import plain_kitchen as K

w = K.PlainKitchen(a.seed, ("tactile",) if a.arm == "touch" else ())
p = K.Player(w, a.body, a.seed)
rung = p.body.ctx.modules["task"]
thing, (sx, sy) = w.things[0], w.scene["sink"]
rest = float(w.d.xpos[thing][2])
m = {"rim_z": None, "air_s": 0.0, "peak_N": 0.0, "far_z": 0.0}
notes, seen, sha = [], [None, 0], hashlib.sha256()
hand = np.array([bool(set(("hand", "wrist")) & set((w.m.body(b).name or "").split("_"))) for b in range(w.m.nbody)])
f = np.zeros(6)


def watch(w, state, bet):
    x, y, z = w.d.xpos[thing]
    up = z - rest
    m["air_s"] += (up > 0.03) * K.DT
    m["far_z"] = max(m["far_z"], float(up))
    if m["rim_z"] is None and abs(x - sx) < K.BASIN[0] and abs(y - sy) < K.BASIN[1]:
        m["rim_z"] = round(float(up), 3)                    # how high above its place on the worktop it crossed the rim
    push = 0.0
    for i in range(w.d.ncon):
        b1, b2 = w.m.geom_bodyid[w.d.contact[i].geom1], w.m.geom_bodyid[w.d.contact[i].geom2]
        if thing in (b1, b2) and hand[b1 + b2 - thing]:
            mujoco.mj_contactForce(w.m, w.d, i, f)
            push = max(push, float(f[0]))
    m["peak_N"] = max(m["peak_N"], push)
    if bet:
        sha.update(json.dumps(bet["act"]["q"]).encode())
    log = rung.servo.log if rung.servo.skill else []
    if log is not seen[0]:
        seen[:] = [log, 0]
    for e in log[seen[1]:]:
        notes.append((w.tick, "hand", [rung.servo.skill.get("id"), *e]))
    seen[1] = len(log)


out = p.run(a.seconds, watch)
tries = [r["id"] for _, k, r in p.log if k == "result" and r.get("role") == "attempt"]
kept = [r["id"] for _, k, r in p.log if k == "result" and r.get("role") == "attempt" and r["kept"]]
out.pop("tries")
row = {"seed": a.seed, "arm": a.arm, **out, "tries": tries, "by": (tries[-1] if out["held"] and tries else None),
       "carried": bool(out["held"] and m["rim_z"] is not None and m["rim_z"] > 0.03),
       **{k: round(v, 3) if isinstance(v, float) else v for k, v in m.items()}, "actions": sha.hexdigest()[:16]}
dst = Path(a.out)
dst.mkdir(parents=True, exist_ok=True)
with open(dst / f"{a.arm}-{a.seed:03d}.jsonl", "w") as fh:
    for t, k, e in sorted(p.log + notes, key=lambda e: e[0]):
        fh.write(json.dumps({"tick": t, "name": k, "payload": e}, default=float) + "\n")
    fh.write(json.dumps({"tick": w.tick, "name": "receipt", "payload": row}) + "\n")
print(json.dumps(row), flush=True)
w.close()
