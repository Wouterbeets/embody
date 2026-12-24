"""Self-contact for the training model: arms against trunk and legs, left leg against right leg. Hands are widened to cover the fingers."""
import mujoco, numpy as np


def add_self_contact(m, hand_r=.035):
    name = lambda g: m.body(m.geom_bodyid[g]).name.replace("robot0_", "").replace("gripper0_", "")
    for g in range(m.ngeom):
        if not m.geom_conaffinity[g] & 1: continue
        n = name(g)
        arm = any(k in n for k in ("elbow", "wrist", "hand", "shoulder_yaw", "eef"))
        if arm: m.geom_contype[g] |= 2
        elif "shoulder" not in n and "ankle_pitch" not in n: m.geom_conaffinity[g] |= 2
        if "left_" in n and not arm and "shoulder" not in n: m.geom_contype[g] |= 4
        if "right_" in n and not arm and "shoulder" not in n: m.geom_conaffinity[g] |= 4
        if "hip_roll" in n: m.geom_contype[g] |= 8
        if n == "pelvis": m.geom_conaffinity[g] |= 8
        if "hand" in n: m.geom_size[g, 0] = max(m.geom_size[g, 0], hand_r); m.geom_rbound[g] = m.geom_size[g, 0] + m.geom_size[g, 1]
    return m


if __name__ == "__main__":
    import sys, time; sys.path.insert(0, "../kit/rig")
    from batch import Batch, train_model
    from g1_world import Q_INIT
    m = train_model(boxes=2)
    for g in range(m.ngeom): print(m.geom(g).name, m.body(m.geom_bodyid[g]).name, m.geom_type[g], m.geom_size[g].round(3), m.geom_contype[g], m.geom_conaffinity[g])
    z = np.load("starts.npz"); m2 = add_self_contact(train_model(boxes=2)); d = mujoco.MjData(m2)
    for lab, q in (("stand", np.r_[0, 0, .75, 1, 0, 0, 0, Q_INIT[:29]]), ("supine", z["supine"][0][:36])):
        d.qpos[:] = q; mujoco.mj_forward(m2, d)
        print(lab, [(m2.body(m2.geom_bodyid[c.geom1]).name, m2.body(m2.geom_bodyid[c.geom2]).name, round(c.dist, 3)) for c in d.contact[:d.ncon]])
