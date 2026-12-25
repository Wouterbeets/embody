"""Small linear algebra for the hands: rotations, a solver, a smooth ramp.

Contract
  Inputs   Plain 3x3 rows, vectors and angles (rad).
  Outputs  New lists; nothing is changed in place. hand_rot(yaw, pitch, roll) is the `o` of a skill step; smooth(s) the minimum-jerk ramp of 0..1.
  Failure  none: solve_spd floors its pivots at 1e-12, rotlog returns zeros for no rotation.
  Used by  `hand_ik.py`, `hand_steps.py`, `hand_command.py`, `manip.py`.
"""
import math

from robot_core import mat_mul as mul


def tapp(A, v):
    return [A[0][j] * v[0] + A[1][j] * v[1] + A[2][j] * v[2] for j in (0, 1, 2)]


def transpose(A):
    return tuple(zip(*A))


def mul_wide(A, B):
    return [[a[0] * x + a[1] * y + a[2] * z for x, y, z in zip(*B)] for a in A]


def rot(axis, a):
    c, s = math.cos(a), math.sin(a)
    if axis == 0:
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    if axis == 1:
        return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def rotlog(E):
    """Exact SO(3) log through the quaternion; well defined up to and including 180 deg."""
    t = E[0][0] + E[1][1] + E[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        w, v = s / 4, [(E[2][1] - E[1][2]) / s, (E[0][2] - E[2][0]) / s, (E[1][0] - E[0][1]) / s]
    else:
        i = max((0, 1, 2), key=lambda k: E[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1.0 + E[i][i] - E[j][j] - E[k][k])) * 2
        v = [0.0] * 3
        v[i], v[j], v[k] = s / 4, (E[j][i] + E[i][j]) / s, (E[k][i] + E[i][k]) / s
        w = (E[k][j] - E[j][k]) / s
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if n < 1e-9:
        return [0.0, 0.0, 0.0]
    if w < 0:
        w, v = -w, [-c for c in v]
    a = 2 * math.atan2(n, w) / n
    return [a * c for c in v]


def solve_spd(A, b):
    """Cholesky solve; A is small, symmetric and damped."""
    n = len(b)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i):
            Lj, s = L[j], A[i][j]
            for k in range(j):
                s -= Li[k] * Lj[k]
            Li[j] = s / Lj[j]
        s = A[i][i]
        for k in range(i):
            s -= Li[k] * Li[k]
        Li[i] = math.sqrt(max(s, 1e-12))
    y = [0.0] * n
    for i in range(n):
        s = b[i]
        for k in range(i):
            s -= L[i][k] * y[k]
        y[i] = s / L[i][i]
    for i in reversed(range(n)):
        s = y[i]
        for k in range(i + 1, n):
            s -= L[k][i] * y[k]
        y[i] = s / L[i][i]
    return y


def hand_rot(yaw, pitch, roll):
    """Hand axes in the fixture frame. (0,0,0) points fingers into the fixture, index finger up.
    yaw>0 turns the fingers left, pitch>0 dips them, roll>0 rolls right-handed about the pointing axis."""
    return mul(mul(rot(2, math.pi / 2 + yaw), rot(1, pitch)), rot(0, roll))


def smooth(s):
    s = min(1.0, max(0.0, s))
    return s * s * s * (10 - 15 * s + 6 * s * s)
