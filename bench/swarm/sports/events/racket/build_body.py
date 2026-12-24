"""Write g1_body.xml: Unitree's G1 with Dex3 hands, 29 driven joints, no mesh files, fingers fixed around a grip.

    python build_body.py g1_raw.xml            # the export made by bench/swarm/new-body/rig/build_model.py

Masses, inertias, joint limits, armature and torque limits are the export's own. Collision shapes are capsules and
boxes fitted to the meshes. Contact bits: 1 floor and furniture, 2 robot trunk and legs, 4 arms and what they hold.
"""
import sys
from pathlib import Path

import mujoco
import numpy as np

G = mujoco.mjtGeom
CURL = {"middle_0": 1.1, "middle_1": 1.4, "index_0": 1.1, "index_1": 1.4, "thumb_1": -.5, "thumb_2": -.8}


def finger_angle(name):
    for k, v in CURL.items():
        if k in name:
            return v if "right_hand" in name else -.4 * v
    return 0.0


def make(raw, meshes=False):
    """meshes=True keeps the export's visual meshes, for pictures only."""
    full, s = mujoco.MjModel.from_xml_path(str(raw)), mujoco.MjSpec.from_file(str(raw))
    for b in list(s.bodies):
        for j in list(b.joints):
            if j.name.startswith("gripper0"):
                q, out = np.zeros(4), np.zeros(4)
                mujoco.mju_axisAngle2Quat(q, np.array(j.axis), finger_angle(j.name))
                mujoco.mju_mulQuat(out, np.array(b.quat), q)
                b.quat = out
                j.delete()
    for a in list(s.actuators):
        if a.name.startswith("gripper0"):
            a.delete()
    for x in [*s.sensors, *s.cameras, *s.lights, *s.sites]:
        x.delete()
    for g in list(s.geoms):
        if g.name == "floor":
            g.delete(); continue
        if g.contype == 0 and g.conaffinity == 0:
            if not (meshes and g.type == G.mjGEOM_MESH):
                g.delete()
            continue
        i = full.geom(g.name).id
        body = full.body(full.geom_bodyid[i]).name
        if g.name.startswith("gripper0") and not g.name[-6:] in ("g3_col", "g4_col"):
            g.delete(); continue
        arm = any(k in body for k in ("elbow", "wrist", "hand"))
        g.contype, g.conaffinity = (4, 3) if arm else (2, 5)
        g.rgba = [.75, .75, .78, 0 if meshes else 1]
        g.group = 3 if meshes else 1
        g.density = g.mass = 0
        if full.geom_type[i] != G.mjGEOM_MESH:
            continue
        size, off = full.geom_size[i].copy(), np.zeros(3)
        mujoco.mju_rotVecQuat(off, full.geom_aabb[i, :3], full.geom_quat[i])
        pos = full.geom_pos[i] + off
        if "pelvis" in body or "torso" in body:
            g.type, g.meshname, g.pos, g.quat, g.size = G.mjGEOM_BOX, "", pos, full.geom_quat[i], size
            continue
        ax, r, q = int(size.argmax()), float(np.sort(size)[:2].mean()), np.zeros(4)
        turn = {0: [.70711, 0, .70711, 0], 1: [.70711, -.70711, 0, 0], 2: [1, 0, 0, 0]}[ax]
        mujoco.mju_mulQuat(q, full.geom_quat[i], np.array(turn, float))
        g.type, g.meshname, g.pos, g.quat, g.size = G.mjGEOM_CAPSULE, "", pos, q, [r, max(.005, size[ax] - r), 0]
    if not meshes:
        for x in [*s.meshes, *s.textures, *s.materials]:
            x.delete()
    return s


if __name__ == "__main__":
    s = make(sys.argv[1])
    m = s.compile()
    full = mujoco.MjModel.from_xml_path(sys.argv[1])
    assert m.nv == 35 and m.nu == 29 and abs(m.body_mass.sum() - full.body_mass.sum()) < 1e-6
    Path(__file__).with_name("g1_body.xml").write_text(s.to_xml())
    print("nv", m.nv, "mass", m.body_mass.sum().round(3), "geoms", m.ngeom)
