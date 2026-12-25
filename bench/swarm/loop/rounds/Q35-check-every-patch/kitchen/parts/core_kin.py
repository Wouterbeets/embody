"""Where every link is: forward kinematics, Jacobians, centre of mass, gravity torques.

Contract
  Inputs   q: 43 joint angles (rad); the pelvis' quat and pos for world coordinates, else everything is in the pelvis frame.
  Outputs  link, point, rot (m, rotation rows), jac (3 x n), com, com_jac (m), gravity (N m per joint).
  When     Links are solved when first asked and kept; one Kin is one posture, so q must not change under it.
  Failure  KeyError for an unknown link; joints off the chain get zero columns.
  Used by  `core_senses.py` (once per tick, as senses.kin), `eye_camera.py`, `hand_ik.py`, `manip.py`, `stance.py`.
  Numbers  none: geometry and masses are in `core_tables.py`.
"""
from __future__ import annotations

from core_math import _spin, cross, mat_mul, mat_vec, quat_mat
from core_tables import LINKS, MASS, POINTS, ROW

_FIXED = tuple(quat_mat(r[5]) if r[5] else None for r in LINKS)
_CHAIN = []
for _i, _r in enumerate(LINKS):
    _CHAIN.append(() if _r[1] < 0 else _CHAIN[_r[1]] + (_i,))
_SUBTREE = tuple(tuple(k for k in range(len(LINKS)) if i in _CHAIN[k]) for i in range(len(LINKS)))
_JOINT_ROW = {r[2]: i for i, r in enumerate(LINKS) if r[2] >= 0}


class Kin:
    """Forward kinematics of one posture; links are solved on demand and cached.

    With `pos`/`quat` results are in world; without them, in the pelvis frame.
    """

    def __init__(self, q, quat=(1.0, 0.0, 0.0, 0.0), pos=(0.0, 0.0, 0.0)):
        self.q = q
        self.R = [None] * len(LINKS)
        self.p = [None] * len(LINKS)
        self.R[0], self.p[0] = quat_mat(quat), tuple(pos)
        self._com = None

    def link(self, name):
        i = ROW[name] if isinstance(name, str) else name
        if self.R[i] is None:
            _, parent, joint, axis, off, _, _, _ = LINKS[i]
            R, p = self.link(parent)
            d = mat_vec(R, off)
            self.p[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
            if _FIXED[i]:
                R = mat_mul(R, _FIXED[i])
            self.R[i] = _spin(R, axis, self.q[joint])
        return self.R[i], self.p[i]

    def point(self, name, off=None):
        """Position of a named point, or of `off` (link frame) on that point's link."""
        link, default = POINTS.get(name, (name, (0.0, 0.0, 0.0)))
        R, p = self.link(link)
        d = mat_vec(R, default if off is None else off)
        return (p[0] + d[0], p[1] + d[1], p[2] + d[2])

    def rot(self, name):
        return self.link(POINTS.get(name, (name,))[0])[0]

    def _axis(self, i):
        R, k = self.link(i)[0], LINKS[i][3]
        return (R[0][k], R[1][k], R[2][k])

    def jac(self, name, joints, off=None):
        """(Jv, Jw): 3 rows by len(joints) columns; joints off the chain get zero columns."""
        chain = _CHAIN[ROW[POINTS.get(name, (name,))[0]]]
        tip = self.point(name, off)
        cols = []
        for j in joints:
            i = _JOINT_ROW.get(j)
            if i not in chain:
                cols.append(((0.0,) * 3, (0.0,) * 3))
                continue
            ax, o = self._axis(i), self.link(i)[1]
            cols.append((cross(ax, (tip[0] - o[0], tip[1] - o[1], tip[2] - o[2])), ax))
        return (tuple(tuple(c[0][k] for c in cols) for k in (0, 1, 2)),
                tuple(tuple(c[1][k] for c in cols) for k in (0, 1, 2)))

    def _masses(self):
        out = []
        for i, r in enumerate(LINKS):
            R, p = self.link(i)
            d = mat_vec(R, r[7])
            out.append((r[6], p[0] + d[0], p[1] + d[1], p[2] + d[2]))
        return out

    def com(self):
        """Exact whole-body centre of mass."""
        if self._com is None:
            ms = self._masses()
            self._com = tuple(sum(m[0] * m[k] for m in ms) / MASS for k in (1, 2, 3))
        return self._com

    def com_jac(self, joints):
        """3 rows by len(joints): d(com)/dq with the pelvis fixed."""
        ms, cols = self._masses(), []
        for j in joints:
            i = _JOINT_ROW.get(j)
            if i is None:
                cols.append((0.0, 0.0, 0.0))
                continue
            sub = [ms[k] for k in _SUBTREE[i]]
            w = sum(m[0] for m in sub)
            c = [sum(m[0] * m[k] for m in sub) / w for k in (1, 2, 3)]
            o = self.link(i)[1]
            v = cross(self._axis(i), (c[0] - o[0], c[1] - o[1], c[2] - o[2]))
            cols.append(tuple(w / MASS * x for x in v))
        return tuple(tuple(c[k] for c in cols) for k in (0, 1, 2))

    def gravity(self, joints):
        """Feed-forward torque that carries each joint's outboard weight (needs world `quat`)."""
        return [MASS * 9.81 * z for z in self.com_jac(joints)[2]]
