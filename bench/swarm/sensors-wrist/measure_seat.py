"""How well does the module find where a crooked camera sits? 200 cameras per size of error, fingers off by 0.7 degrees (1 sigma).

    python measure_seat.py BODY        # BODY from make_body.sh; G1_XML as in ../sensors/SENSORS.md; half a minute
"""
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [sys.argv[1], str(HERE), os.environ.get("SENSORS", str(HERE.parent / "sensors"))]
import mujoco
import numpy as np

import wrist
from g1_senses import Wrist, WristCfg, wrist_pose
from plain_kitchen import g1_xml, joint_names
from play import crooked
from test_wrist import put

s = mujoco.MjSpec.from_file(g1_xml())
s.worldbody.add_camera(name="spare", pos=[0, -3, 1.5])
m = s.compile()
d = mujoco.MjData(m)
J = [m.jnt_qposadr[m.joint(n).id] for n in joint_names()]
rig = Wrist(m, WristCfg(), np.random.default_rng(1))
drawn = {x: wrist_pose(rig.cfg, x) for x in "lr"}
fingers = [0.0] * 29 + list(wrist.TUCKED) + [-v for v in wrist.TUCKED]
for spread in (1, 2):
    rows = []
    for k in range(200):
        rig.pose, r, side = dict(drawn), np.random.default_rng(k), "lr"[k % 2]
        crooked(NS(rig=NS(wrist=rig)), 5000 + k, spread)
        for j in range(29, 43):
            d.qpos[J[j]] = fingers[j] + np.clip(r.normal(0, 0.7), -1.5, 1.5) * math.pi / 180
        mujoco.mj_forward(m, d)
        path, n = tempfile.mktemp(dir="/dev/shm"), 0
        put(path, 1, 0, rig.shoot(d, side)[1])
        aim = wrist.WristAim(NS(task=None))
        aim.eye = wrist.Eye(path)
        while side not in aim.sat:
            put(path, 1, 0, rig.shoot(d, side)[1])
            aim._sit(0, side, fingers)
            n += 1
        aim.eye.close()
        os.unlink(path)
        (R, p), (Rt, pt) = aim.camera[side], rig.pose[side]
        rows.append((aim.sat[side], n, math.degrees(math.acos(min(1, (np.trace(np.array(R).T @ Rt) - 1) / 2))), 1000 * np.linalg.norm(np.array(p) - pt)))
    a = np.array(rows, float)
    g = a[a[:, 0] > 0]
    print(f"spread {spread}: {len(g)} of 200 measured, {int((g[:, 1] == len(wrist.GATES)).sum())} from the first start; left over: "
          f"median / 95 % / worst {np.percentile(g[:, 2], [50, 95, 100]).round(2)} degrees, {np.percentile(g[:, 3], [50, 95, 100]).round(2)} mm")
