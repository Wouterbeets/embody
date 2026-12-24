"""Writes body.npz, the links from pelvis to wrists, out of the kitchen's own robot."""
import numpy as np
import scene as S
s = S.Scene(1, 1, 0)
m = s.m
mm = s.env.robots[0].composite_controller.mmap
motor = {int(j): i for i, j in enumerate(mm["joint_ids"])}
names = ["waist_yaw_link", "waist_roll_link", "torso_link"] + [f"{a}_{l}_link" for a in ("left", "right") for l in ("shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow", "wrist_roll", "wrist_pitch", "wrist_yaw")]
ids = [s.bname.index("robot0_" + n) for n in names]
row = dict(parent=[], motor=[], pos=[], quat=[], axis=[])
for b in ids:
    j = int(m.body_jntadr[b])
    p = int(m.body_parentid[b])
    row["parent"].append(ids.index(p) if p in ids else -1)
    if p not in ids: print(names[ids.index(b)], "hangs on", s.bname[p])
    row["motor"].append(motor[j]); row["pos"].append(m.body_pos[b].copy()); row["quat"].append(m.body_quat[b].copy()); row["axis"].append(m.jnt_axis[j].copy())
    assert np.allclose(m.jnt_pos[j], 0)
np.savez("body.npz", **{k: np.array(v) for k, v in row.items()})
from eye import Body, HEAD_R, HEAD_P, LIDAR_P, quat_mat, WRIST
B = Body(row_ := {k: np.array(v) for k, v in row.items()})
rng = np.random.default_rng(0)
for _ in range(20):
    q = s.lo + (s.hi - s.lo) * rng.random(43)
    s.set_robot(q, [1, 2, 0.8], quat := np.array([0.9, 0.1, -0.2, 0.3]) / np.linalg.norm([0.9, 0.1, -0.2, 0.3]))
    R, p = B.links(q); Rp = quat_mat(quat)
    for i, b in enumerate(ids):
        assert np.abs([1, 2, 0.8] + Rp @ p[i] - s.d.xpos[b]).max() < 1e-6, names[i]
    assert np.abs([1, 2, 0.8] + Rp @ (p[2] + R[2] @ HEAD_P) - s.d.cam_xpos[s.cam]).max() < 1e-5
    assert np.abs(Rp @ R[2] @ HEAD_R - s.d.cam_xmat[s.cam].reshape(3, 3)).max() < 1e-5
print("body agrees with the simulator", B.wrist, names[9], names[16])
