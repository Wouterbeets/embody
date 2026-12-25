#!/usr/bin/env python3
"""DIAGNOSTIC. visit.py on the OpenCabinet scene alone. Logs door angles and, when --tell is given, tells the body the true handles (state["told"]).
Usage: watch.py BODY KITCHEN SEED CAP_S OUT [--tell]"""
import json, math, sys
from pathlib import Path
import numpy as np
body, k, seed, cap, out = sys.argv[1:6]; TELL = "--tell" in sys.argv
assert int(k) % 6, "held out"
RUNNER = Path("/home/user/kitchen-setup/visit.py")
src = RUNNER.read_text(); line = "s = w.step(); clock.ticks += 1"
assert src.count(line) == 1
sys.argv = [str(RUNNER), "--body", body, "--layout", k, "--style", k, "--seed", seed, "--tasks", "OpenCabinet", "--cap-s", cap, "--out", out]
S = {}
def look(w, s):
    m, d, f = w.env.sim.model._model, w.env.sim.data._data, w.env.fxtr
    if S.get("m") is not m:
        S["m"] = m; S["f"] = open("private/doors.jsonl", "a"); S["doors"] = []
        for i in (i for i in range(m.njnt) if m.joint(i).name in f.door_joint_names):
            n = m.joint(i).name; side = next((x for x in ("left", "right") if n.endswith(x + "doorhinge")), "")
            hs = [g for g in range(m.ngeom) if (b := m.body(m.geom_bodyid[g]).name).startswith(f.name) and "handle" in b and (side + "_door" in b[len(f.name):] or not side)]
            h = d.geom_xpos[hs].mean(0); hinge = d.xanchor[i]
            # hinge left or right of the handle, as seen by someone facing the cabinet: that is the way from the handle to the hinge
            p = d.xpos[w.mmap["pelvis_body_id"]]; look_ = np.array([f.pos[0] - p[0], f.pos[1] - p[1]]); v = hinge[:2] - h[:2]
            S["doors"].append(dict(j=int(m.jnt_qposadr[i]), at=[round(float(c), 4) for c in h], hinge="l" if look_[0] * v[1] - look_[1] * v[0] > 0 else "r", width=round(float(np.linalg.norm(v)), 3)))
        S["f"].write(json.dumps({"doors": S["doors"]}) + "\n")
    if TELL:
        s["told"] = [{k: h[k] for k in ("at", "hinge")} for h in S["doors"]]
    if s["tick"] % 10 == 0:
        S["f"].write(json.dumps({"tick": s["tick"], "ep": s["ep"], "deg": [round(math.degrees(abs(d.qpos[h["j"]])), 1) for h in S["doors"]]}) + "\n"); S["f"].flush()
    return s
exec(compile(src.replace(line, "s = LOOK(w, w.step()); clock.ticks += 1"), str(RUNNER), "exec"), {"__name__": "__main__", "__file__": str(RUNNER), "LOOK": look})
