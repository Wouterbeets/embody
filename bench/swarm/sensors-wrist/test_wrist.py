"""python test_wrist.py BODY   (BODY from make_body.sh; a few seconds, no graphics)"""
import math
import os
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

sys.path[:0] = [sys.argv[1], str(Path(__file__).resolve().parent.parent / "sensors")]
import wrist
from g1_senses import HEAD, MAGIC, BUSY, WristCfg, wrist_pose
from robot_core import Frame

W, H, F = 212, 120, 60 / math.tan(math.radians(29))
TABLE = 0.92


def put(path, seq, tick, z):
    raw = struct.pack(HEAD, MAGIC, 1, seq, tick, H, W, W * H * 5).ljust(64, b"\0")
    Path(path).write_bytes(raw + bytes(W * H * 3) + z.astype(np.uint16).tobytes())


def picture(cam, box, rng):
    """Depth picture of a worktop with one box (lo, hi) on it. cam: 3x4."""
    v, u = np.mgrid[0:H, 0:W]
    ray = np.stack([(u + .5 - W / 2) / F, (H / 2 - v - .5) / F, -np.ones((H, W))], -1) @ cam[:, :3].T
    o = cam[:, 3]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(ray[..., 2] < 0, (TABLE - o[2]) / ray[..., 2], np.inf)
        a, b = (np.array(box[0]) - o) / ray, (np.array(box[1]) - o) / ray
    near, far = np.minimum(a, b).max(-1), np.maximum(a, b).min(-1)
    t = np.where((near < far) & (near > 0), np.minimum(t, near), t)
    t = t + rng.standard_normal(t.shape) * (0.0005 + 0.02 * t * t)
    return np.where((t > 0.07) & (t < 1.0), t * 1e4, 0)


def looking(at, frm):
    z = np.subtract(frm, at).astype(float)
    z /= np.linalg.norm(z)
    x = np.cross((0, 0, 1), z)
    x /= np.linalg.norm(x)
    return np.column_stack([x, np.cross(z, x), z, frm])


def flat(m):
    return [float(v) for v in np.asarray(m).ravel()]


HAND = flat(np.column_stack([np.eye(3), (5, 5, 5)]))           # far away: nothing to mask


def test_camera_sits_where_the_rig_has_it():
    for s in "lr":
        R, p = wrist_pose(WristCfg(), s)
        assert np.allclose(R, wrist.CAMERA[s][0]) and np.allclose(p, wrist.CAMERA[s][1])
    assert math.radians(WristCfg().fovy) == wrist.FOVY and WristCfg().size[1] == wrist.ROWS


def test_finds_a_box_and_the_worktop():
    path = tempfile.mktemp()
    put(path, 1, 0, np.zeros((H, W)))
    eye, rng = wrist.Eye(path), np.random.default_rng(0)
    box = (0.05, -0.02, TABLE), (0.12, 0.07, TABLE + 0.08)
    for k in range(1, 13):
        cam = looking((0.05, 0, TABLE), (-0.05 + 0.01 * k, -0.25, TABLE + 0.28))
        put(path, k, k, picture(cam, box, rng))
        assert eye.add(k, flat(cam), HAND, wrist.OWN, F) > 1000
        assert eye.add(k + 1, flat(cam), HAND, wrist.OWN, F) == -1      # that picture is not there yet
    table, things = eye.things()
    assert abs(table - TABLE) < 0.002 and len(things) == 1, (table, things)
    x, y, hx, hy, high, whole, hidden = things[0]
    assert whole and abs(x - 0.085) < 0.008 and abs(y - 0.025) < 0.01 and abs(hx - 0.035) < 0.01 and abs(high - 0.08) < 0.01, things
    assert not hidden & 4, hidden                                     # its near side was in plain sight
    put(path, 99 | BUSY, 20, np.zeros((H, W)))
    assert eye.add(20, flat(cam), HAND, wrist.OWN, F) == -1             # being written
    eye.clear()
    assert eye.things() == (0.0, [])
    eye.close()


def test_finds_how_the_camera_sits():
    """Both hands as drawn, seen by a camera 2.4 degrees and 9 mm off: the points of the drawing, moved and drawn again."""
    for i, side in enumerate("lr"):
        raw = Path(wrist.__file__).with_name("wrist_hand.bin").read_bytes()
        half = raw[i * len(raw) // 2:][:len(raw) // 2]
        z = np.frombuffer(half, "<u2").reshape(H, W) / 1e4
        v, u = np.mgrid[0:H, 0:W]
        p = np.stack([z * (u + .5 - W / 2) / F, z * (H / 2 - v - .5) / F, -z], -1)[z > 0]
        a, b = 0.03, -0.03
        R = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]) @ [[math.cos(b), -math.sin(b), 0], [math.sin(b), math.cos(b), 0], [0, 0, 1]]
        t = np.array([0.006, -0.005, 0.005])                          # camera as it sits -> camera as drawn
        c, new = (p - t) @ R, np.zeros((H, W))
        for x, y, d in sorted(c.tolist(), key=lambda c: c[2]):        # the nearest last
            m, n = int(W / 2 - F * x / d), int(H / 2 + F * y / d)
            if 0 <= m < W and 0 <= n < H:
                new[n, m] = -d * 1e4
        path = tempfile.mktemp()
        put(path, 1, 1, new)
        eye = wrist.Eye(path)
        for gate in wrist.GATES:
            (E, q), rough, share = eye.fit(1, half, F, gate)
        assert np.abs(np.array(E) - R).max() < 0.008 and np.abs(np.array(q) - t).max() < 0.001 and share > wrist.SHARE and rough < wrist.ROUGH, (E, q, rough, share)
        assert eye.fit(2, half, F, 0.01) is None
        eye.close()


def test_middle_of_a_half_hidden_thing():
    b = wrist.WristAim._behind
    assert b(0.03, 1, 0) == 0.03 - wrist.HIDE and b(0.01, 1, 0) == 0 and b(-0.03, 0, 1) == wrist.HIDE - 0.03
    assert b(0.03, 0, 1) == b(0.03, 0, 0) == b(0.03, 1, 1) == 0.03


def test_blind_or_broken_it_leaves_the_skill_alone():
    steps = [{"park": "lift"}, {"to": [.09, -.06, .2]}, {"probe": [0, 0, -.16]}, {"by": [-.4, .1, 0]}]
    servo = NS(side="r", i=1, log=[], frame=Frame(0, 0, .95, 0), skill={"steps": steps})
    task = NS(acting="sweep", name=wrist.TASK, skill={"steps": steps}, servo=servo)
    ctx = NS(task=task, senses=NS(kin=None))
    for senses in (None, {}, {"imu": {}}, {"wrist_l": {"path": "/nowhere", "seq": 1, "tick": 0}}, {"wrist_r": {"seq": 1, "tick": 0}},
                   {"wrist_r": {"path": "/nowhere", "seq": 1, "tick": 0}}):
        rung = wrist.WristAim(ctx)
        for t in range(3):
            rung.observe({"tick": t, **({"senses": senses} if senses is not None else {})})
        assert servo.frame == Frame(0, 0, .95, 0) and servo.skill["steps"] is steps, senses
    assert rung.error and [e["name"] for e in rung.pop_events()] == ["wrist.absent"]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
