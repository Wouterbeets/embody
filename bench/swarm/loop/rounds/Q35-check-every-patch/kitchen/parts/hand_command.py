"""From the reference to motor targets: error integral, yielding, IK, gravity.

Contract
  Inputs   self.p_ref, R_ref (`hand_steps.py`), offset, meas (m), force (N), the step's f_max (N), i, along; q (rad).
  Outputs  _cartesian: self.err (m) and self.q_ref (rad), changed by one IK step. _command: q, kp, kd, tau for waist, arms and hands, 43 long, legs None.
           The arm that is not working goes to its `idle` posture, or stays where it is after a step with `keep`.
  When     Every tick, from `manip.py`; _cartesian not during `park` steps or while frozen.
  Failure  none: a hand that cannot follow shows in self.err.
  Used by  `task_act.py` adds the legs and sends it through `robot_core.py`.
  Numbers  F_MAX (N), K_YIELD (N/m), KP_ARM .. KD_WAIST (factors on the spec's gains), KI (1/s), INT_MAX (m), ARM_SLEW (rad/s), FF_WAIST (share of gravity).
"""
import math

from robot_core import DT, WAIST, clamp, mat_mul as mul
from hand_joints import ARM
from hand_math import tapp, transpose
from hand_poses import rest_of, side_pose
from hand_shapes import Hand, tool_offset

F_MAX = 12.0                                # N at the hand; standing balance topples near 30 N
K_YIELD = 500.0                             # N/m, how far the reference gives way per newton of excess


class Command:
    """Share of ManipServo: from the reference to 43 motor targets."""
    KP_ARM, KD_ARM, KP_WAIST, KD_WAIST = 5.0, 2.2, 5.0, 2.0
    KI, INT_MAX, ARM_SLEW, FF_WAIST = 0.5, 0.06, 2.0, 1.0

    def _cartesian(self, state, meas):
        goal = [self.p_ref[i] + self.offset[i] for i in (0, 1, 2)]
        e = [goal[i] - meas[i] for i in (0, 1, 2)]
        self.err = math.sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2])
        if self.seg.get('i', 1):
            d = self.seg.get('probe', (0, 0, 0))
            for i in (0, 1, 2):
                if d[i] or abs(self.force[i]) > 0.7 * F_MAX:
                    continue                             # never wind up against the surface being probed
                if e[i] * self.integ[i] < 0:
                    self.integ[i] *= 0.98                # unwind fast once friction breaks
                self.integ[i] = max(-self.INT_MAX, min(self.INT_MAX, self.integ[i] + self.KI * DT * e[i]))
        # admittance: whatever the hand feels beyond f_max moves the reference away, slowly recovered. `along` steps count
        # only force in their own direction, for a shoulder resting on a counter reads as force on the other axes. Not the
        # default: fingers pressed into a front must still yield, or the robot shoves itself over backwards.
        f, d = self.force, self.seg.get('by')
        if d and self.seg.get('along'):
            u = sum(c * c for c in d) or 1.0
            k = sum(a * b for a, b in zip(f, d)) / u
            f = [k * c for c in d]
        n = math.sqrt(sum(c * c for c in f))
        over = max(0.0, n - self.seg.get('f_max', F_MAX))
        for i in (0, 1, 2):
            self.give[i] += DT * ((8.0 * over * f[i] / (n * K_YIELD) if over else 0.0) - 0.8 * self.give[i])
            self.give[i] = clamp(self.give[i], -0.10, 0.10)
        goal = self.frame.out([goal[i] + self.integ[i] + self.give[i] for i in (0, 1, 2)])
        Rp, pp = self.kin.link(0)
        g = tapp(Rp, [goal[i] - pp[i] for i in (0, 1, 2)])
        R = mul(transpose(Rp), mul(self.F, self.R_ref))
        w = self.w
        lo, hi = self.ik.lo[self.side], self.ik.hi[self.side]
        lo[0], hi[0], hi[2], hi[6] = -self.twist, self.twist, self.tilt, self.elbow
        self.ik.step(self.q_ref, self.side, g, R, w, tool_offset(self.tool, self.side), self.kept or rest_of(self.side),
                     self.waist, cap=self.ARM_SLEW * DT)

    def _command(self, q):
        n = len(q)
        out, kp, kd, tau = [None] * n, [None] * n, [None] * n, [0.0] * n
        ref = self.frozen or self.q_ref
        idle = 'l' if self.side == 'r' else 'r'
        if self.frozen is None and self.idle is None:
            park = side_pose(self.skill.get('idle', 'back'), idle)
            for j, v in zip(ARM[idle], park):
                d = v - self.q_ref[j]
                self.q_ref[j] += max(-1.5 * DT, min(1.5 * DT, d))
        for j, t in zip(WAIST, self.g_waist):
            out[j], kp[j], kd[j], tau[j] = ref[j], self.kp0[j] * self.KP_WAIST, self.kd0[j] * self.KD_WAIST, self.FF_WAIST * t
        for s in 'lr':
            k = self.stiff if s == self.side else 1.0
            for j, t in zip(ARM[s], self.g_arm[s]):
                out[j], kp[j], kd[j], tau[j] = ref[j], self.kp0[j] * self.KP_ARM * k, self.kd0[j] * self.KD_ARM * k ** 0.5, t
        Hand.command(self.side, self.shape, self.ap, q, out, kp, kd, self.skill.get('grip', 1.0))
        Hand.command(idle, *(self.idle or ('tucked', 0.0)), q, out, kp, kd, self.skill.get('grip', 1.0) if self.idle else 0.5)
        return {'q': out, 'kp': kp, 'kd': kd, 'tau': tau}
