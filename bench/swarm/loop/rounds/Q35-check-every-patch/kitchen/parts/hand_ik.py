"""Waist and arm joints for a wanted hand pose.

Contract
  Inputs   Joint limits at construction (rad). step(q, side, p, R, w, tool, rest, waist, cap, rest_k): wanted place (m) and rotation in the pelvis frame, six
           weights (three of place, three of rotation about the hand's own axes), contact point, rest posture, share of the waist, largest joint step (rad).
  Outputs  step changes q in place for the ten joints of that side and returns (place error in m, rotation error in rad). reach repeats it on a copy.
  When     Once per tick, from `hand_command.py`.
  Failure  none: an unreachable pose shows as an error that stays.
  Used by  `hand_command.py`, which also writes the limits lo, hi of the waist and elbow for each step.
  Numbers  STRAIGHT (elbow), BESIDE (shoulder roll), TWIST, TILT (waist yaw, pitch), PAD: all rad.
"""
import math

from robot_core import Kin, mat_vec as app, mat_mul as mul
from hand_joints import JOINTS, LINK
from hand_math import mul_wide, rotlog, solve_spd, transpose

STRAIGHT, BESIDE, PAD = 1.28, 0.10, 0.03    # elbow cap, shoulder-roll floor, joint-limit margin
TWIST = 0.9                                 # waist yaw limit
TILT = 0.48                                 # waist pitch limit; bent further than the arm is long, the shoulder lies on the worktop


class ArmIK:
    """Weighted damped least squares over waist+arm with an exact null-space posture and hard joint limits."""

    def __init__(self, q_min, q_max):
        self.lo, self.hi = {}, {}
        for s in 'lr':
            lo = [q_min[j] + PAD for j in JOINTS[s]]
            hi = [q_max[j] - PAD for j in JOINTS[s]]
            hi[6] = min(hi[6], STRAIGHT)
            if s == 'l':
                lo[4] = BESIDE
            else:
                hi[4] = -BESIDE
            lo[0], hi[0] = -TWIST, TWIST
            lo[1], hi[1] = -0.25, 0.25
            lo[2], hi[2] = -0.30, TILT
            self.lo[s], self.hi[s] = lo, hi

    def step(self, q, side, p, R, w, tool, rest, waist=0.25, cap=0.03, rest_k=0.02):
        """One in-place update of q toward tool position p and hand rotation R. Returns (pos_err, rot_err)."""
        J_ids, lo, hi = JOINTS[side], self.lo[side], self.hi[side]
        kin = Kin(q)
        Rh, ee = kin.rot(LINK[side]), kin.point(LINK[side], tool)
        e = [p[0] - ee[0], p[1] - ee[1], p[2] - ee[2]]
        pe = math.sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2])
        if pe > 0.05:
            e = [c * 0.05 / pe for c in e]
        Rt = transpose(Rh)
        r = rotlog(mul(R, Rt))
        re = math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
        if re > 0.3:
            r = [c * 0.3 / re for c in r]
        # rotational weights live in hand axes, so roll about the fingers can be left free
        r = app(Rt, r)
        Jv, Jw = kin.jac(LINK[side], J_ids, tool)
        Jw = mul_wide(Rt, Jw)
        act = [i for i in range(6) if w[i] > 1e-6]
        J = [[x * w[i] for x in (Jv[i] if i < 3 else Jw[i - 3])] for i in act]
        err = [(e[i] if i < 3 else r[i - 3]) * w[i] for i in act]
        mob = [waist, waist * 0.4, waist] + [1.0] * 7
        bias = [0.0] * 10
        for k in range(10):
            bias[k] = rest_k * (rest[k] - q[J_ids[k]])
        n, dq = len(act), [0.0] * 10
        for _ in range(3):
            b = [err[i] - sum(J[i][k] * bias[k] for k in range(10) if mob[k]) for i in range(n)]
            A = [[0.0] * n for _ in range(n)]
            for i in range(n):
                Ji = [J[i][k] * mob[k] for k in range(10)]
                for j in range(i + 1):
                    A[i][j] = A[j][i] = sum(x * y for x, y in zip(Ji, J[j]))
            tr = sum(A[i][i] for i in range(n)) / n
            for i in range(n):
                A[i][i] += 4e-4 + 0.002 * tr
            y = solve_spd(A, b)
            dq = [(bias[k] + mob[k] * sum(J[i][k] * y[i] for i in range(n))) if mob[k] else 0.0 for k in range(10)]
            hit = False
            for k in range(10):
                if mob[k]:
                    v = q[J_ids[k]] + dq[k]
                    if (v < lo[k] and dq[k] < 0) or (v > hi[k] and dq[k] > 0):
                        mob[k], bias[k], hit = 0.0, 0.0, True
            if not hit:
                break
        top = max(abs(d) for d in dq)
        k_s = min(1.0, cap / top) if top > 0 else 1.0
        for k, j in enumerate(J_ids):
            v = q[j]
            q[j] = min(max(v + k_s * dq[k], min(lo[k], v)), max(hi[k], v))
        return pe, re

    def reach(self, q, side, p, R, w, tool, rest, iters=150, waist=0.25):
        """Offline-style convergence from q (copied). Used to test a stance before walking to it."""
        q = list(q)
        pe = re = 9.9
        for _ in range(iters):
            pe, re = self.step(q, side, p, R, w, tool, rest, waist, cap=0.2)
        return q, pe, re
