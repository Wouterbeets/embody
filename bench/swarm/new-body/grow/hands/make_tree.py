"""Write g1_tree.json: the robot's own link tree (29 body joints, fixed parts and fingers lumped), read from the rig's MJCF.

    python make_tree.py path/to/kit/rig
"""
import json, sys
from pathlib import Path
import mujoco
import numpy as np

rig = Path(sys.argv[1])
sys.path.insert(0, str(rig))
from g1_world import SPEC, build_model

m = build_model()
d = mujoco.MjData(m)
d.qpos[:] = m.qpos0
mujoco.mj_forward(m, d)
names = [j["name"] for j in SPEC["joints"][:29]]
body = [int(m.jnt_bodyid[m.joint(n).id]) for n in names]
pelvis = m.body("robot0_pelvis").id


def owner(b):
    """Index of the nearest of the 29 links at or above body b; -1 is the pelvis, None is not the robot."""
    while b:
        if b in body:
            return body.index(b)
        if b == pelvis:
            return -1
        b = int(m.body_parentid[b])


links = [pelvis] + body
mass, first = np.zeros(30), np.zeros((30, 3))
for b in range(1, m.nbody):
    o = owner(b)
    if o is not None:
        mass[o + 1] += m.body_mass[b]
        first[o + 1] += m.body_mass[b] * d.xipos[b]
out = {"source": "rig/model/g1_raw.xml", "mass_kg": round(float(mass.sum()), 4), "pelvis": {}, "links": []}
for k, b in enumerate(links):
    R, p = d.xmat[b].reshape(3, 3), d.xpos[b]
    com = R.T @ (first[k] / mass[k] - p)
    row = {"mass": float(mass[k]), "com": com.round(6).tolist()}
    if k == 0:
        out["pelvis"] = row
        continue
    par = owner(int(m.body_parentid[b]))
    Rp, pp = d.xmat[links[par + 1]].reshape(3, 3), d.xpos[links[par + 1]]
    j = m.joint(names[k - 1])
    assert np.allclose(j.pos, 0)
    out["links"].append({"joint": names[k - 1], "parent": par, "pos": (Rp.T @ (p - pp)).round(7).tolist(),
                         "rot": (Rp.T @ R).round(8).tolist(), "axis": j.axis.tolist(), "range": j.range.tolist(), **row})
Path(__file__).with_name("g1_tree.json").write_text(json.dumps(out, indent=1))
print(out["mass_kg"], "kg,", len(out["links"]), "links")
