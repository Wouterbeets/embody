"""The robot's own shape: where every link is, given 43 joint angles. Numpy only; the numbers live in body_table.json."""
import json
import math
from pathlib import Path

import numpy as np

ROWS = json.loads(Path(__file__).with_name("body_table.json").read_text())
LINK = {r["name"]: i for i, r in enumerate(ROWS)}
LIDAR_POS, LIDAR_RPY = np.array([0.0002835, 0.00003, 0.428434]), (math.pi, 0.05112069379091391, 0.0)
IMU_POS = np.array([0.04525, 0.0, -0.08339])
ANKLE = 0.0365                                   # ankle link above the sole


def rpy_mat(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])


def quat_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def mat_quat(R):
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2, R[2, 1] - R[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2, R[0, 2] - R[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2, R[1, 0] - R[0, 1])
    return [w, x, y, z]


def exp_mat(v):
    a = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    if a < 1e-9:
        return np.eye(3) + K
    return np.eye(3) + math.sin(a) / a * K + (1 - math.cos(a)) / (a * a) * K @ K


LIDAR_ROT = rpy_mat(*LIDAR_RPY)
_R0 = np.stack([quat_mat(r["quat"]) for r in ROWS])
_P0 = np.array([r["pos"] for r in ROWS])
_PARENT = [r["parent"] for r in ROWS]
_MOTOR = np.array([r["motor"] for r in ROWS])
_K = np.zeros((len(ROWS), 3, 3))
for _i, _r in enumerate(ROWS):
    _x, _y, _z = _r["axis"]
    _K[_i] = [[0, -_z, _y], [_z, 0, -_x], [-_y, _x, 0]]
_R0K, _R0KK = _R0 @ _K, _R0 @ _K @ _K
BODY = [i for i, r in enumerate(ROWS) if "hand" not in r["name"]]        # everything but the fingers


def links(q, fingers=False, only=None):
    """-> (R, p): every link in the pelvis frame. Finger rows are left at zero unless asked for. `only`: these rows, parents first."""
    a = np.where(_MOTOR >= 0, np.asarray(q, float)[_MOTOR], 0.0)
    L = _R0 + np.sin(a)[:, None, None] * _R0K + (1 - np.cos(a))[:, None, None] * _R0KK
    R, p = np.zeros_like(L), np.zeros_like(_P0)
    R[0] = np.eye(3)
    for i in only or (range(1, len(ROWS)) if fingers else BODY[1:]):
        k = _PARENT[i]
        Rk = R[k]
        R[i] = Rk.dot(L[i])
        p[i] = p[k] + Rk.dot(_P0[i])
    return R, p


def chain(*rows):
    """The rows from the pelvis to these, parents first."""
    out = set()
    for i in rows:
        while i > 0:
            out.add(i)
            i = _PARENT[i]
    return sorted(out)
