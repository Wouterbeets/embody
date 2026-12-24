"""Distil the kit's robot model into body_table.json: every link's place in its parent, its joint, and a capsule around its mesh.
    python make_body_table.py KIT/rig/model/g1_raw.xml        (needs mujoco; the senses themselves only need numpy)"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

SPEC = [j["name"] for j in json.loads((Path(sys.argv[1]).parents[1] / "spec.json").read_text())["joints"]]
m = mujoco.MjModel.from_xml_path(sys.argv[1])
d = mujoco.MjData(m)
mujoco.mj_kinematics(m, d)


def short(n):
    for cut in ("robot0_", "gripper0_left_left_", "gripper0_right_right_"):
        if n.startswith(cut):
            return ("left_" if "left_left" in cut else "right_" if "right_right" in cut else "") + n[len(cut):]
    return n


rows, index = [], {}
for b in range(1, m.nbody):
    n, p = m.body(b).name, m.body_parentid[b]
    if "target" in n or n.endswith("eef"):
        continue
    pos, quat, up = m.body_pos[b].copy(), m.body_quat[b].copy(), p
    while up and up not in index:                                # skip frames that carry nothing (gripper mounts)
        q = np.zeros(4)
        mujoco.mju_mulQuat(q, m.body_quat[up], quat)
        v = np.zeros(3)
        mujoco.mju_rotVecQuat(v, pos, m.body_quat[up])
        pos, quat, up = v + m.body_pos[up], q, m.body_parentid[up]
    if n.endswith("gripper_base"):
        continue
    j = m.body_jntadr[b]
    motor, axis = -1, [0, 0, 0]
    if j >= 0 and m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE:
        motor, axis = SPEC.index(m.joint(j).name), m.jnt_axis[j].tolist()
    if len(rows) == 0:
        pos, quat = np.zeros(3), np.array([1.0, 0, 0, 0])
    caps = []
    for g in range(m.body_geomadr[b], m.body_geomadr[b] + m.body_geomnum[b]):
        if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
            continue
        k = m.geom_dataid[g]
        V = m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]]
        R = np.zeros(9)
        mujoco.mju_quat2Mat(R, m.geom_quat[g])
        caps.append(V @ R.reshape(3, 3).T + m.geom_pos[g])
    cap = None
    if caps:
        V = np.concatenate(caps)
        c = (V.max(0) + V.min(0)) / 2
        u = np.linalg.eigh(np.cov((V - c).T))[1][:, 2]
        s = (V - c) @ u
        r = np.linalg.norm(V - c - s[:, None] * u, axis=1).max()
        lo, hi = min(s.min() + r, 0), max(s.max() - r, 0)
        cap = [*(c + lo * u), *(c + hi * u), r]
    index[b] = len(rows)
    rows.append({"name": short(n), "parent": index.get(up, -1), "pos": pos.round(7).tolist(), "quat": quat.round(8).tolist(),
                 "motor": motor, "axis": axis, "capsule": None if cap is None else np.round(cap, 4).tolist()})
Path(__file__).with_name("body_table.json").write_text(json.dumps(rows, indent=0))
for r in rows:
    print(r["name"], r["parent"], r["motor"], r["capsule"])
