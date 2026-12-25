"""Vectors, rotations and angles that every module shares.

Contract
  Inputs   Plain tuples or lists; quaternions (w, x, y, z); matrices as three rows; angles in rad.
  Outputs  New values; nothing is changed in place. wrap gives -pi..pi.
  Failure  quat_mat gives the identity for a quaternion of length zero.
  Used by  `core_kin.py`, `core_frame.py`, `core_senses.py`; the others import them from `robot_core.py`.
"""
from __future__ import annotations

import math


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def quat_mat(q):
    """Unit rotation matrix as three rows; the columns are the body axes in world."""
    w, x, y, z = q
    n = w * w + x * x + y * y + z * z
    if n < 1e-9:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    s = 2.0 / n
    return ((1 - s * (y * y + z * z), s * (x * y - w * z), s * (x * z + w * y)),
            (s * (x * y + w * z), 1 - s * (x * x + z * z), s * (y * z - w * x)),
            (s * (x * z - w * y), s * (y * z + w * x), 1 - s * (x * x + y * y)))


def mat_vec(R, v):
    a, b, c = v
    return (R[0][0] * a + R[0][1] * b + R[0][2] * c,
            R[1][0] * a + R[1][1] * b + R[1][2] * c,
            R[2][0] * a + R[2][1] * b + R[2][2] * c)


def mat_mul(A, B):
    return tuple(tuple(r[0] * B[0][k] + r[1] * B[1][k] + r[2] * B[2][k] for k in (0, 1, 2)) for r in A)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _spin(R, axis, a):
    """R times an elementary rotation about a link axis; touches two columns only."""
    c, s = math.cos(a), math.sin(a)
    (a0, a1, a2), (b0, b1, b2), (c0, c1, c2) = R
    if axis == 0:
        return ((a0, c * a1 + s * a2, c * a2 - s * a1), (b0, c * b1 + s * b2, c * b2 - s * b1),
                (c0, c * c1 + s * c2, c * c2 - s * c1))
    if axis == 1:
        return ((c * a0 - s * a2, a1, c * a2 + s * a0), (c * b0 - s * b2, b1, c * b2 + s * b0),
                (c * c0 - s * c2, c1, c * c2 + s * c0))
    return ((c * a0 + s * a1, c * a1 - s * a0, a2), (c * b0 + s * b1, c * b1 - s * b0, b2),
            (c * c0 + s * c1, c * c1 - s * c0, c2))
