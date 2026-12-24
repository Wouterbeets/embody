"""How far off is the body's own idea of where it is? Truth against estimate while it plays the sink task in the plain kitchen.

    python eval_pose.py --body DIR --seed 3 [--mode legs|upright|noisy]
legs: after waking up the lidar corrects nothing (legs and IMU alone). upright: the lidar as mounted in the older G1 model.
noisy: twice the range noise, half the points. DIR must hold whereabouts.py and its hook in motor.py.
"""
import argparse
import json
import math
import os
import sys

for up in ("..", "."):
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), up))
import numpy as np

from g1_senses import SenseCfg, quat_mat, rpy_mat
from plain_kitchen import PlainKitchen, Player

ap = argparse.ArgumentParser()
ap.add_argument("--body", required=True)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--seconds", type=float, default=90)
ap.add_argument("--mode", default="full", choices=("full", "legs", "upright", "noisy"))
a = ap.parse_args()
cfg = SenseCfg()
if a.mode == "noisy":
    cfg.lidar.noise, cfg.lidar.rays = (0.06, 0.04), 2000
if a.mode == "upright":
    cfg.lidar.rpy, cfg.lidar.pos = (0.0, 0.04014257279586953, 0.0), (0.0002835, 0.00003, 0.40618)
w = PlainKitchen(a.seed, ("lidar", "imu"), out_dir=f"/dev/shm/pose_{a.mode}_{a.seed}", cfg=cfg)
p = Player(w, a.body, a.seed)
import whereabouts                                      # the body's own copy

if a.mode == "upright":
    whereabouts.LIDAR_ROT, whereabouts.LIDAR_POS = tuple(map(tuple, rpy_mat(*cfg.lidar.rpy).tolist())), cfg.lidar.pos
if a.mode == "legs":
    whereabouts.Whereabouts._match = lambda self, *_: None

rows, beams, ref = [], [], None


def watch(w, s, bet):
    """The body's frame has its own origin and may be turned by quarter turns: both are fixed at the first pose it reports."""
    global ref
    b = s["body"]
    if not b["valid"]:
        return
    q = w.d.qpos[w.bq:w.bq + 7]
    rel = quat_mat(q[3:]) @ quat_mat(b["pelvis_quat"]).T
    turn = math.atan2(rel[1, 0], rel[0, 0])
    if ref is None:
        k = round(turn / (math.pi / 2)) * (math.pi / 2)
        R = rpy_mat(0, 0, k)
        ref = k, R, (q[:3] - R @ b["pelvis_pos"]) * (1, 1, 0)
    k, R, o = ref
    e, v = R @ b["pelvis_pos"] + o - q[:3], R @ b["pelvis_vel"] - w.d.qvel[w.bv:w.bv + 3]
    rows.append((w.tick, *e, (turn - k + math.pi) % (2 * math.pi) - math.pi, *v))
    if w.tick % 50 == 0 and w.tick > 1000:
        j, mine = round(k / (math.pi / 4)), s["spatial"]["clearance_8"]
        beams.extend(mine[(i - j) % 8] - r for i, r in enumerate(w.ring) if r < 1.5)


out = p.run(a.seconds, watch)
E = np.array(rows)
E = E[E[:, 0] > 1000]                                   # on its feet by then
of = lambda x, k=1.0, n=1: [round(float(np.percentile(np.abs(x), c)) * k, n) for c in (50, 95, 100)]
print(json.dumps({"seed": a.seed, "mode": a.mode, **{k: out[k] for k in ("held", "held_s", "falls", "tries", "sim_s", "target", "errors")},
                  "xy_mm": of(np.hypot(E[:, 1], E[:, 2]), 1000, 0), "z_mm": of(E[:, 3], 1000, 0), "yaw_deg": of(E[:, 4], 57.2958, 2),
                  "speed_mps": of(np.hypot(E[:, 5], E[:, 6]), 1, 3), "beam_m": [round(float(np.median(beams)), 3), round(float(np.percentile(np.abs(beams), 90)), 3)],
                  "frames": p.body.where.frames, "lost": p.body.where.lost}))
w.close()
