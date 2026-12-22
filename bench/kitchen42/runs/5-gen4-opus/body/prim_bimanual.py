"""Layer 0 bimanual carrier (500 Hz, pure python): two hands that hold one object move as a closed chain.

Minimum-norm joint steps of all 14 arm joints under 9 constraints: hand-to-hand position (3) and rotation (3) stay as gripped, the midpoint (3)
follows a world path. No per-hand 6-DOF target, so no elbow branch jump near the straight arm (finding.draw_in).
"""
import math

from prim_arm_fk import L_ARM_IDXS, L_TIP_OFFSET, R_ARM_IDXS, R_TIP_OFFSET, arm_fk_full
from prim_blade import solve_n
from prim_spec import clamp, quat_to_axes

W_ROT, DAMP = 0.16, 2e-4
IDX = L_ARM_IDXS + R_ARM_IDXS


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Bimanual:
    def __init__(self, robot):
        self.q_min, self.q_max = robot.q_min, robot.q_max
        self.ref = self.flex = None
        self.lo, self.hi = [robot.q_min[j] + 0.02 for j in IDX], [robot.q_max[j] - 0.02 for j in IDX]

    def _fk(self, q, pp, pq):
        return arm_fk_full(q, "left", pp, pq, L_TIP_OFFSET), arm_fk_full(q, "right", pp, pq, R_TIP_OFFSET)

    def grip(self, q, pp, pq, pads=0.0):
        """Remember the grip in the frame of the left hand; pads = object point behind the finger tips."""
        (pl, rl, *_), (pr, rr, *_) = self._fk(q, pp, pq)
        A, B = quat_to_axes(rl), quat_to_axes(rr)
        D = [pr[k] - pl[k] for k in range(3)]
        for k in (3, 10):                       # an elbow never opens past the angle it gripped with
            self.hi[k] = q[IDX[k]]
        self.ref = ([sum(a[k] * D[k] for k in range(3)) for a in A], [[sum(a[k] * b[k] for k in range(3)) for a in A] for b in B])
        return tuple(0.5 * (pl[k] + pr[k]) for k in range(3))

    def step(self, q, pp, pq, mid, spread=0.0, rate=0.012, gain=0.35):
        """One step of the reference joints q (waist entries = measured) towards midpoint `mid`; spread > 0 opens the hands. Returns the grip error."""
        (pl, rl, Jl, al, _), (pr, rr, Jr, ar, _) = self._fk(q, pp, pq)
        A, B = quat_to_axes(rl), quat_to_axes(rr)
        want = [sum(self.ref[0][i] * A[i][k] for i in range(3)) for k in range(3)]
        n = math.sqrt(sum(v * v for v in want)) or 1.0
        D = [pr[k] - pl[k] for k in range(3)]
        ed = [want[k] * (1.0 + spread / n) - D[k] for k in range(3)]
        w = [0.0, 0.0, 0.0]
        for b, r in zip(B, self.ref[1]):
            t = [sum(r[i] * A[i][k] for i in range(3)) for k in range(3)]
            c = cross(b, t)
            w = [w[k] + 0.5 * c[k] for k in range(3)]
        em = [mid[k] - 0.5 * (pl[k] + pr[k]) for k in range(3)]
        m = max(abs(v) for v in em)
        if m > 0.03:
            em = [v * 0.03 / m for v in em]
        e = [v for v in ed] + [W_ROT * v for v in w] + [gain * v for v in em]
        cols = []
        for J, ax in zip(Jl, al):               # the left hand carries the reference frame: turning it swings the wanted right hand
            sw = cross(ax, want)
            cols.append((sw[0] + J[0], sw[1] + J[1], sw[2] + J[2], W_ROT * ax[0], W_ROT * ax[1], W_ROT * ax[2], 0.5 * J[0], 0.5 * J[1], 0.5 * J[2]))
        cols = [tuple(-v if i < 6 else v for i, v in enumerate(c)) for c in cols]      # d(have - want) for the left joints
        for J, ax in zip(Jr, ar):
            cols.append((J[0], J[1], J[2], W_ROT * ax[0], W_ROT * ax[1], W_ROT * ax[2], 0.5 * J[0], 0.5 * J[1], 0.5 * J[2]))
        bias = [0.0] * 14                       # null space: bend the elbows the right way (a straight arm can only be shortened by that)
        for k in (3, 10):
            bias[k] = clamp(0.05 * (self.flex - q[IDX[k]]), -0.006, 0.0) if self.flex is not None else 0.0
        fixed = set()
        for _ in range(3):                      # joints that would leave their range are held, the others take over
            r = [e[i] - sum(c[i] * b for k, (c, b) in enumerate(zip(cols, bias)) if k not in fixed) for i in range(9)]
            M = [[sum(c[i] * c[k] for n, c in enumerate(cols) if n not in fixed) for k in range(9)] for i in range(9)]
            for i in range(9):
                M[i][i] += DAMP
            y = solve_n(M, r)
            dq = [0.0 if n in fixed else bias[n] + sum(c[i] * y[i] for i in range(9)) for n, c in enumerate(cols)]
            out = {n for n, (jx, v) in enumerate(zip(IDX, dq)) if n not in fixed and ((q[jx] + v > self.hi[n] and v > 0) or (q[jx] + v < self.lo[n] and v < 0))}
            if not out:
                break
            fixed |= out
        s = min(1.0, rate / (max(abs(v) for v in dq) or 1.0))       # scale the whole step: clipping single joints would open the hands
        for j, v in zip(IDX, dq):
            q[j] = clamp(q[j] + s * v, self.q_min[j], self.q_max[j])
        return math.sqrt(sum(v * v for v in ed)), math.sqrt(sum(v * v for v in w))
