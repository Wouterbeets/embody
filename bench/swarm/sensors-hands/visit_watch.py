"""visit.py unchanged, plus where the object really was. The body does not see any of it.

    VISIT=/home/user/kitchen-setup/visit.py python visit_watch.py --body DIR --layout 13 --seed 4242 --tasks PickPlaceCounterToSink --cap-s 120 --out OUT

OUT/watch.json: the task's words, the object's highest rise above its place while it was on its way, and the rise when it first came over the
basin (rim_z, m). OUT/object.jsonl: its position every 0.1 s.
"""
import json
import os
import runpy
import sys
from pathlib import Path

import numpy as np

visit = os.environ.get("VISIT", "/home/user/kitchen-setup/visit.py")
E = Path(os.environ.get("EMBODY", "/home/user/embody"))
out = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
sys.path[:0] = [str(E / "bench/robocasa"), str(E / "bench/kitchen60/harness/fresh60"), str(E / "bench/kitchen60/harness/fresh60/kit")]
import world

plain, see = world.RoboCasaG1World.step, {}


def step(self):
    s = plain(self)
    d, body = self.env.sim.data._data, self.env.obj_body_id["obj"]
    p = d.xpos[body]
    if not see:
        sink = self.env.sink
        see.update(lang=self.lang, rest=float(p[2]), sink=[float(v) for v in sink.pos], far_z=0.0, rim_z=None, ticks=0, file=open(out / "object.jsonl", "w"),
                   sites=[[np.array(v, float) for v in r[:3]] for r in sink.get_int_sites(relative=False).values()])
    up = float(p[2]) - see["rest"]
    see["far_z"] = max(see["far_z"], up)
    if see["rim_z"] is None and any(all(0 < (p - p0) @ (e - p0) < (e - p0) @ (e - p0) for e in edges) for p0, *edges in see["sites"]):
        see["rim_z"] = up
    if see["ticks"] % 50 == 0:
        see["file"].write(json.dumps([s["tick"], *[round(float(v), 4) for v in p]]) + "\n")
    see["ticks"] += 1
    return s


world.RoboCasaG1World.step = step
sys.argv[0] = visit
try:
    runpy.run_path(visit, run_name="__main__")
finally:
    if see:
        see.pop("file").close()
        see["sites"] = [[[round(float(c), 4) for c in v] for v in r] for r in see["sites"]]
        (out / "watch.json").write_text(json.dumps(see))
