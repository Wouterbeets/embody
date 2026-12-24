"""python test_senses.py   (about 10 s; needs MUJOCO_GL=egl or osmesa for the wrist cameras)"""
import math
import tempfile

import mujoco
import numpy as np

from g1_senses import DT, SenseCfg, SenseRig, read_frame
from plain_kitchen import CLASSES, TOP, VISIBLE, PlainKitchen, StandInNet, g1_xml


def standing(extra=lambda s: None):
    s = mujoco.MjSpec.from_file(g1_xml())
    s.worldbody.add_camera(name="spare", pos=[1, 0, 1])
    extra(s)
    m = s.compile()
    d = mujoco.MjData(m)
    d.qpos[2] = 0.79
    mujoco.mj_forward(m, d)
    return m, d


def test_tactile_feels_only_the_palm_side():
    """A ball pressed on the index pad reads there, about as hard as it presses; the same ball behind the finger reads nothing."""
    for sign, feels in ((-1, True), (1, False)):
        def ball(s):
            s.worldbody.add_body(name="ball", pos=[0, 0, 5]).add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[0.02, 0, 0])
        m, d = standing(ball)
        cfg = SenseCfg()
        cfg.tactile.gain, cfg.tactile.noise = 0.0, (0.0, 0.0)
        rig = SenseRig(m, d, ("tactile",), cfg=cfg)
        b, k = m.body("left_hand_index_1_link").id, m.body("ball").id
        R = d.xmat[b].reshape(3, 3)
        cell = rig.tactile.pos[0][14:18].mean(0)
        at = d.xpos[b] + R @ np.array([cell[0], cell[1] - 0.0195 if sign < 0 else 0.0085 + 0.0195, 0.0])
        m.body_pos[k] = at                       # a body welded to the world, 0.5 mm into the finger
        mujoco.mj_forward(m, d)
        w, push = np.zeros(6), 0.0
        for i in range(d.ncon):
            if k in (m.geom_bodyid[d.contact[i].geom1], m.geom_bodyid[d.contact[i].geom2]):
                mujoco.mj_contactForce(m, d, i, w)
                push += w[0]
        f = rig.tactile.sample(d)
        assert push > 0.5, push
        assert f[1].sum() == 0
        if feels:
            assert f[0].argmax() in range(14, 18) and 0.4 * push < f[0].sum() <= min(push, 4 * 24.5) * 1.01, (push, f[0])
        else:
            assert f[0].sum() == 0, f[0]


def test_lidar_sees_the_worktop_where_it_is():
    w = PlainKitchen(1, ("lidar",), supine=False)
    for t in range(1, 111):
        out = w.rig.step(t)
    tick, pts = w.rig.frames["lidar"]
    R, p = w.rig.lidar.pose(w.d)
    P = pts[:, :3].astype(float) @ R.T + p
    sx, front = w.scene["sink"][0], w.scene["front"]
    near = P[(abs(P[:, 0] - sx) > 0.3) & (abs(P[:, 0] - sx) < 1.0) & (P[:, 1] > front + 0.02) & (P[:, 1] < -0.05) & (abs(P[:, 2] - TOP) < 0.08)]
    assert out["lidar"]["n"] == len(pts) > 3000 and len(near) > 60 and abs(np.median(near[:, 2]) - TOP) < 0.012, (len(near), np.median(near[:, 2]))
    assert np.linalg.norm(pts[:, :3], axis=1).min() > 0.05
    assert set(np.unique(pts[:, 3]).round()) == {float(10 * k) for k in range(10)}


def test_no_ray_looks_through_an_edge():
    """What the lidar and the head camera hit is what single rays hit."""
    w = PlainKitchen(1, ("lidar",), supine=False)
    m, d, li = w.m, w.d, w.rig.lidar
    d.qpos[1] = w.scene["front"] - 0.43
    mujoco.mj_forward(m, d)
    p, g = li.pose(d)[1], np.zeros(1, np.int32)
    li.cfg.angle, li.cfg.noise, li.cfg.drop, li.parts = 0.0, (0.0, 0.0), 0.0, []
    for k in range(10):
        li.slice(d, k)
    P = np.concatenate(li.parts)[:, :3].astype(float) @ li.pose(d)[0].T
    for v in P:
        n = np.linalg.norm(v)
        assert abs(mujoco.mj_ray(m, d, p, v / n, li.groups, 1, li.body, g) - n) < 1e-3
    w.close()


def test_the_head_camera_sees_the_kitchen():
    """Standing at the spawn, few of its rays end on the robot, and it finds the sink and something loose."""
    for seed in (0, 3, 7):
        w = PlainKitchen(seed, supine=False)
        eye, own, seen = StandInNet(w, seed), 0, set()
        (R, C), g = eye.camera(), np.zeros(1, np.int32)
        for u in eye.rays[::7] @ R.T:
            hit = mujoco.mj_ray(w.m, w.d, C, u, VISIBLE, 1, -1, g)
            own += hit >= 0 and w.is_robot[w.m.geom_bodyid[g[0]]]
        for k in range(12):
            eye.shoot(k)
            seen |= {CLASSES[x[0]] for x in eye.out[-1][1]}
        assert own < 0.2 * len(eye.rays[::7]), own
        assert {"sink", "object"} <= seen, (seed, seen)
        w.close()


def test_same_seed_same_readings_whatever_else_is_on():
    a, b = (PlainKitchen(2, s, supine=False) for s in (("tactile", "imu"), ("imu",)))
    for t in range(60):
        x, y = a.rig.step(t), b.rig.step(t)
    assert x["imu"] == y["imu"]


def test_imu_at_rest_feels_gravity():
    m, d = standing()
    rig = SenseRig(m, d, ("imu",))
    acc = np.mean([rig.step(t)["imu"]["acc"] for t in range(200)], 0)
    assert abs(np.linalg.norm(acc) - 9.81) < 0.15


def test_wrist_frames_arrive_late_and_whole():
    w = PlainKitchen(0, ("wrist",), supine=False, out_dir=tempfile.mkdtemp())
    c, first = w.rig.cfg.wrist, None
    for t in range(1, 60):
        out = w.rig.step(t)
        if "wrist_r" in out and first is None:
            first = t, out["wrist_r"]
    assert first[0] - first[1]["tick"] == c.delay
    seq, tick, h, wd, raw = read_frame(out["wrist_r"]["path"])
    assert (seq, tick, h, wd) == (out["wrist_r"]["seq"], out["wrist_r"]["tick"], *c.size[::-1]) and len(raw) == h * wd * 5
    z = np.frombuffer(raw[h * wd * 3:], np.uint16) * 1e-4
    assert z[z > 0].min() >= c.near - 1e-3 and z.max() <= c.far
    w.close()


def test_the_wrist_camera_does_not_look_through_its_own_hand():
    """MuJoCo clips whatever is nearer than a share of the scene's size: 8 cm in a kitchen."""
    w = PlainKitchen(0, ("wrist",), supine=False, out_dir=tempfile.mkdtemp())
    cam, m, d = w.rig.wrist, w.m, w.d
    before, (wd, h) = float(m.vis.map.znear), cam.cfg.size
    _, z = cam.shoot(d, "r")
    b, (R, p) = cam.link["r"], cam.pose["r"]
    T, f, g, near, through = d.xmat[b].reshape(3, 3), h / 2 / math.tan(math.radians(cam.cfg.fovy) / 2), np.zeros(1, np.int32), 0, 0
    groups = np.array([1, 1, 1, 0, 0, 0], np.uint8)       # what a picture shows
    for r in range(2, h, 6):
        for c in range(2, wd, 6):
            u = np.array([(c + 0.5 - wd / 2) / f, -(r + 0.5 - h / 2) / f, -1.0])
            n = np.linalg.norm(u)
            hit = mujoco.mj_ray(m, d, d.xpos[b] + T @ p, T @ R @ u / n, groups, 1, -1, g) / n
            if 0.015 < hit < 0.065:
                near += 1
                through += z[r, c] > (hit + 0.03) * 1e4
    assert near > 20 and through <= 0.1 * near, (near, through)
    assert m.vis.map.znear == before
    w.close()


def test_the_robot_is_the_one_the_bodies_know():
    """Every link sits where a rev 1.0 G1 has it, whatever the waist does: 1 mm. Straight up, nothing has moved from the menagerie model."""
    w = PlainKitchen(3)
    m, d = w.m, mujoco.MjData(w.m)
    m0, d0 = standing()
    d.qpos[:3], d.qpos[3:7] = (0, 0, 0), (1, 0, 0, 0)
    mujoco.mj_kinematics(m, d)
    d0.qpos[:3], d0.qpos[3:7] = (0, 0, 0), (1, 0, 0, 0)
    mujoco.mj_kinematics(m0, d0)
    mujoco.mj_comPos(m, d), mujoco.mj_comPos(m0, d0)
    for n in ("left_shoulder_pitch_link", "right_wrist_yaw_link", "left_ankle_roll_link"):
        assert np.abs(d.body(n).xpos - d0.body(n).xpos).max() < 1e-4, n
    for n in ("torso_link", "waist_roll_link"):
        assert np.abs(d.body(n).xipos - d0.body(n).xipos).max() < 1e-4, n
    assert abs(d.body("torso_link").xpos[2] - 0.054) < 1e-6
    w.close()


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
