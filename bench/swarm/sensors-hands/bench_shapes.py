"""One seed with a real RoboCasa object in the plain kitchen, stopped when the first grasp is over.

    PYTHONPATH=../sensors python bench_shapes.py --body DIR --seeds 2000-2007 --out runs/x [--all]     # one JSON line per seed; --all plays the whole 90 s

first: how the first attempt ended. `rise` is the most the object was above its place during it. The truth below is for the score, no body sees it.
"""
import argparse
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plain_kitchen as K
import real_shapes as S

ap = argparse.ArgumentParser()
ap.add_argument("--body", required=True)
ap.add_argument("--seeds", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--all", action="store_true")
a = ap.parse_args()
lo, hi = (int(v) for v in (a.seeds.split("-") * 2)[:2])


class Over(Exception):
    pass


def play(seed):
    w = S.kitchen(seed)
    p = K.Player(w, a.body, seed)
    rung, thing, (sx, sy) = p.body.ctx.modules["task"], w.things[0], w.scene["sink"]
    rest, start = float(w.d.xpos[thing][2]), w.d.xpos[thing].copy()
    r = dict(seed=seed, thing=w.scene["target"], size=w.scene["size"], file=w.scene["file"], first=None, aim_mm=None, rise=0.0, rim_z=None, held=False, held_s=None, log=[], hits={})
    f = np.zeros(6)

    def watch(w, state, bet):
        sv, pos = rung.servo, w.d.xpos[thing]
        up = float(pos[2]) - rest
        if rung.acting and r["first"] is None:
            r["first"], r["start_s"] = rung.acting, round(w.tick * K.DT, 1)
            fr = rung.frame
            r["aim_mm"] = [round(1000 * float(v)) for v in (fr.x - pos[0], fr.y - pos[1], fr.z - pos[2])]
        if rung.acting == r["first"] and r["first"]:
            r["log"] = [list(e) for e in sv.log]
            r["rise"] = max(r["rise"], round(up, 3))
            if w.tick % 5 == 0:
                for i in range(w.d.ncon):
                    b1, b2 = w.m.geom_bodyid[w.d.contact[i].geom1], w.m.geom_bodyid[w.d.contact[i].geom2]
                    if thing in (b1, b2) and b1 + b2 != thing and b1 + b2 - thing not in w.things and w.is_robot[b1 + b2 - thing]:
                        k = f"{sv.i}:" + w.m.body(b1 + b2 - thing).name.replace("right_", "").replace("left_", "").replace("_link", "")
                        r["hits"][k] = r["hits"].get(k, 0) + 1
        if r["rim_z"] is None and abs(pos[0] - sx) < K.BASIN[0] and abs(pos[1] - sy) < K.BASIN[1]:
            r["rim_z"] = round(up, 3)
        if any(k == "result" and e.get("role") == "attempt" for _, k, e in p.log[-3:]) and not a.all:
            r["kept"] = next(e["kept"] for _, k, e in p.log[::-1] if k == "result" and e.get("role") == "attempt")
            r["moved_mm"] = [round(1000 * float(v)) for v in pos - start]
            raise Over
    try:
        out = p.run(90, watch)
        r["held"], r["held_s"] = bool(out["held"]), out["held_s"]
        r["kept"] = r["held"]
    except Over:
        pass
    r["tries"] = [e["id"] for _, k, e in p.log if k == "result" and e.get("role") == "attempt"]
    r["one"] = bool(r.get("kept")) and len(r["tries"]) <= 1              # the first attempt did it
    r["carried"] = r["one"] and (r["rim_z"] or 0) > 0.03
    w.close()
    return r


Path(a.out).mkdir(parents=True, exist_ok=True)
for s in range(lo, hi + 1):
    try:
        r = play(s)
    except Exception as e:
        r = dict(seed=s, error=f"{type(e).__name__}: {e}")
    line = json.dumps(r, default=float)
    (Path(a.out) / f"{s}.json").write_text(line)
    print(line, flush=True)
