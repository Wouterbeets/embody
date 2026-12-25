"""Robot core: the single 43-DOF G1 model. Pure stdlib, no simulator truth.

One kinematic tree, one CoM, one limit policy, one motor curve, one fixture Frame,
one per-tick feature dict. World frame is z-up; quaternions are (w, x, y, z);
`pelvis_angvel` arrives in the PELVIS frame and is rotated to world here, once.

This file holds the actuator side (limits, gains, the final command) and keeps every old name importable. Contract
  Inputs   The hardware spec, a JSON file at the first path of SPEC_PATHS that exists: limits, torques, default gains.
  Outputs  RobotModel.act(q, kp, kd, q measured, dq): {"q", "kp", "kd", "tau"} of 43, limited to the joint ranges and the motor curve. gains(preset), safe_damp, hold.
  Failure  FileNotFoundError without a spec, ValueError when it does not have 43 joints.
  Used by  every rung that moves a motor, through ctx.robot.
  Parts    core_tables (links), core_math, core_kin (kinematics), core_frame (fixture frame), core_senses (derived features).
  Numbers  PRESETS (factors on the spec's gains), RATED (rad/s), LIMIT_PAD (rad), 0.83 and 0.94 of rated speed in motor_curve.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from core_frame import Frame
from core_kin import Kin, _CHAIN, _FIXED, _JOINT_ROW, _SUBTREE, _i, _r
from core_math import _spin, clamp, cross, mat_mul, mat_vec, quat_mat, wrap
from core_senses import CROUCH_Z, FALL_Z, Senses, UPRIGHT_COS, heading, hull_margin, is_down, ring_clear
from core_tables import DT, LINKS, L_ARM, L_HAND, L_LEG, MASS, N, N_BODY, POINTS, ROW, R_ARM, R_HAND, R_LEG, SOLE, WAIST

SPEC_PATHS = ("/run/robot/spec.json", "/live/spec.json")
RATED = ((32.0, 20.0, 32.0, 20.0, 30.0, 30.0) * 2 + (32.0, 30.0, 30.0)
         + (37.0, 37.0, 37.0, 37.0, 37.0, 22.0, 22.0) * 2 + (1e9,) * 14)  # rad/s; fingers unlimited
LIMIT_PAD = 0.03
# Multipliers on spec gains: (kp, kd, leg, ankle, waist, arm)
PRESETS = {
    "flat": (0.8, 1.4, 1.0, 1.2, 1.2, 1.5), "stiff": (1.5, 1.25, 1.9, 2.6, 2.5, 4.0),
    "balance": (1.6, 1.5, 2.0, 3.4, 2.5, 2.2), "damp": (0.3, 1.5, 1.0, 1.0, 1.0, 1.0),
    "spec": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
}


class RobotModel:
    """Limits, gains and actuator commands from the published hardware spec."""

    def __init__(self, path=None):
        path = path or next((p for p in SPEC_PATHS if Path(p).is_file()), None)
        if path is None:
            raise FileNotFoundError(f"no robot spec in {SPEC_PATHS}")
        joints = sorted(json.loads(Path(path).read_text())["joints"], key=lambda j: j["idx"])
        if len(joints) != N:
            raise ValueError(f"expected {N} joints, spec has {len(joints)}")
        col = lambda k: [float(j[k]) for j in joints]
        self.names = [j["name"] for j in joints]
        self.q_min, self.q_max, self.tau_max = col("q_min"), col("q_max"), col("max_tau")
        self.q_init, self.kp0, self.kd0 = col("q_init"), col("default_kp"), col("default_kd")
        self.v_rated = RATED
        self._gains = {}

    def gains(self, preset="spec"):
        """(kp, kd) fresh lists, capped to what the physics accepts."""
        if preset not in self._gains:
            a, b, leg, ank, waist, arm = PRESETS[preset]
            kp, kd = [], []
            for i in range(N):
                if i >= N_BODY:
                    kp.append(1.5), kd.append(0.15)
                    continue
                m = arm if i >= 15 else waist if i >= 12 else ank if i % 6 >= 4 else leg
                kp.append(min(250.0, self.kp0[i] * a * m))
                kd.append(min(40.0, self.kd0[i] * b * math.sqrt(m)))
            self._gains[preset] = (kp, kd)
        kp, kd = self._gains[preset]
        return kp[:], kd[:]

    def clamp_q(self, q, pad=LIMIT_PAD):
        """The one joint-limit policy. The pad shrinks on joints too narrow to carry it."""
        out = []
        for x, lo, hi in zip(q, self.q_min, self.q_max):
            p = min(pad, 0.1 * (hi - lo))
            out.append(clamp(x, lo + p, hi - p))
        return out

    def motor_curve(self, q, dq, q_tgt, kp, kd, fade=(0.83, 0.94)):
        """Fade driving torque out near rated speed so the physics never clamps velocity."""
        lo, hi = fade
        out = list(q_tgt)
        for i in range(N_BODY):
            v = dq[i]
            r = abs(v) / self.v_rated[i]
            if r <= lo or kp[i] <= 1e-6:
                continue
            cap = self.tau_max[i] * ((hi - r) / (hi - lo) if r < hi else -0.05)
            s = 1.0 if v > 0 else -1.0
            if s * (kp[i] * (out[i] - q[i]) - kd[i] * v) > cap:
                out[i] = q[i] + (s * cap + kd[i] * v) / kp[i]
        return out

    def act(self, q_tgt, kp, kd, q=None, dq=None):
        """Limit-safe command; pass measured q and dq to apply the motor curve too."""
        tgt = self.clamp_q(q_tgt)
        if q is not None and dq is not None:
            tgt = self.motor_curve(q, dq, tgt, kp, kd)
        # the wire keeps the last torque it was sent: say zero, or a reach's gravity feed-forward outlives the reach
        return {"q": [round(x, 5) for x in tgt], "kp": kp, "kd": kd, "tau": [0.0] * N}

    def safe_damp(self, q):
        """Bleed energy around the MEASURED posture. For bad telemetry and nothing-else-to-do."""
        return self.act(q, *self.gains("damp"))

    def hold(self, q, preset="flat"):
        return self.act(q, *self.gains(preset))


_NEG = {1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28}  # roll and yaw joints
_SWAP = tuple(R_LEG + L_LEG + WAIST + R_ARM + L_ARM + R_HAND + L_HAND)
# Finger thumb_0 turns about y (sign kept); every other finger joint turns about z (sign flips).
_SIGN = tuple(-1.0 if i in _NEG or (i >= N_BODY and (i - N_BODY) % 7) else 1.0 for i in range(N))


def mirror(v):
    """Reflect a 43-vector of joint values left to right. Applying it twice is the identity."""
    return [_SIGN[i] * v[_SWAP[i]] for i in range(N)]
