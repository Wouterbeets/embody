"""Layer 0 blade IK: place the fingertip AND the hand's full orientation (vertical palm = a blade that sweeps small objects)."""
import math

from prim_arm_fk import L_TIP_OFFSET, R_TIP_OFFSET, arm_fk_full
from prim_spec import clamp, quat_to_axes

# elbow-out rest postures the redundant joint is pulled to
REST = {"left": (0.0, 0.35, 0.0, 0.6, 0.0, 0.0, 0.0), "right": (0.0, -0.35, 0.0, 0.6, 0.0, 0.0, 0.0)}
W_ROT, DAMP = 0.16, 0.0012


def solve_n(A, b):
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):  # symmetric positive definite (damped): no pivoting needed
        mc, inv = M[c], 1.0 / M[c][c]
        for r in range(c + 1, n):
            mr, f = M[r], M[r][c] * inv
            if f:
                for k in range(c, n + 1):
                    mr[k] -= f * mc[k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][k] * x[k] for k in range(i + 1, n))) / M[i][i]
    return x


def blade_axes(yaw, pitch, roll=0.0):
    """World axes of a hand pointing along heading `yaw`, tipped down by `pitch`, palm vertical (roll > 0 lowers the hand's right side)."""
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    f, l, u = (cy * cp, sy * cp, -sp), (-sy, cy, 0.0), (cy * sp, sy * sp, cp)
    c, s = math.cos(roll), math.sin(roll)
    return f, tuple(c * a + s * b for a, b in zip(l, u)), tuple(c * b - s * a for a, b in zip(l, u))


def blade_ik_step(ik_q, side, p_pos, p_quat, tip, axes, q_min, q_max, step=0.12, rest_k=0.02, rest=None):
    """One damped least-squares step of the 7 arm joints in ik_q (waist entries = measured). Returns (pos err, rot err)."""
    ee, r, J, ax, idxs = arm_fk_full(ik_q, side, p_pos, p_quat, L_TIP_OFFSET if side == "left" else R_TIP_OFFSET)
    have = quat_to_axes(r)
    w = [0.0, 0.0, 0.0]
    for h, t in zip(have, axes):
        w[0] += 0.5 * (h[1] * t[2] - h[2] * t[1]); w[1] += 0.5 * (h[2] * t[0] - h[0] * t[2]); w[2] += 0.5 * (h[0] * t[1] - h[1] * t[0])
    e = [tip[0] - ee[0], tip[1] - ee[1], tip[2] - ee[2], W_ROT * w[0], W_ROT * w[1], W_ROT * w[2]]
    pe, re = math.sqrt(e[0] ** 2 + e[1] ** 2 + e[2] ** 2), math.sqrt(w[0] ** 2 + w[1] ** 2 + w[2] ** 2)
    cols = [(j[0], j[1], j[2], W_ROT * a[0], W_ROT * a[1], W_ROT * a[2]) for j, a in zip(J, ax)]
    m = max(abs(v) for v in e[:3])
    if m > 0.05:
        e = [v * 0.05 / m for v in e]
    rest = rest or REST[side]
    bias = [rest_k * (rest[k] - ik_q[j]) for k, j in enumerate(idxs)]
    for c, bk in zip(cols, bias):
        for i in range(6):
            e[i] -= c[i] * bk
    A = [[sum(c[i] * c[k] for c in cols) for k in range(6)] for i in range(6)]
    for i in range(6):
        A[i][i] += DAMP
    y = solve_n(A, e)
    for c, bk, j in zip(cols, bias, idxs):
        dq = bk + sum(c[i] * y[i] for i in range(6))
        ik_q[j] = clamp(ik_q[j] + clamp(dq, -step, step), q_min[j], q_max[j])
    return pe, re
