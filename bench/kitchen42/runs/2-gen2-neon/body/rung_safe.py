"""Layer 1 safety floor, foot-unstick & arm-unjam rung composing Layer 0 prim_damp (500 Hz)."""
from prim_damp import safe_damp_act, soft_hold_act
from prim_spec import (
    DT, L_ANK_P, L_ELB, L_HIP_P, L_KNEE, L_SH_P, L_SH_R, L_SH_Y,
    R_ANK_P, R_ELB, R_HIP_P, R_KNEE, R_SH_P, R_SH_R, R_SH_Y,
)


class SafeRung:
    """Emergency invalid-state damper, floor-slab foot unstick, shoulder unjam, and posture hold."""

    def __init__(self, robot):
        self.robot = robot
        self.unstick_q = robot.pose({
            L_HIP_P: -1.80, R_HIP_P: -1.80,
            L_KNEE: 2.50, R_KNEE: 2.50,
            L_ANK_P: -0.60, R_ANK_P: -0.60,
            L_SH_P: 0.50, R_SH_P: 0.50,
        })
        self.unstick_kp, self.unstick_kd = robot.gains(kp_s=2.0, kd_s=1.2, leg=2.8, ank=2.5)
        self.unjam_kp, self.unjam_kd = robot.gains(kp_s=1.5, kd_s=1.2, arm=9.5)
        self.active = None
        self.t = 0.0
        self.seq = 0

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in ("foot_unstick", "arm_unjam"):
            if active_id != self.active:
                self.seq += 1
                self.t = 0.0
            else:
                self.t += DT
        else:
            self.t = 0.0
        self.active = active_id

    def propose(self, state, q_cmd):
        q_now = state["motors"]["q"]
        if not bool(state["body"].get("valid", True)):
            return {
                "safe_damp": {
                    "act": safe_damp_act(self.robot, q_now),
                    "expect": {"body.valid": True},
                    "within": 1,
                    "maintain": True,
                    "allow_unbet": True,
                    "want": 1.0,
                    "channel": "",
                    "skill": "safe_damp",
                }
            }
        d = state.get("derived") or {}
        if d.get("min_foot_z", 0.05) < 0.008 and d.get("max_fn", 0.0) > 600.0:
            return {
                "foot_unstick": {
                    "act": {"q": self.unstick_q, "kp": self.unstick_kp, "kd": self.unstick_kd},
                    "expect": {"derived.max_fn": {"<=": 650.0}, "derived.min_foot_z": {">=": 0.025}},
                    "within": 400,
                    "maintain": False,
                    "want": 0.98,
                    "channel": "rung",
                    "skill": "foot_unstick",
                    "attempt_id": f"foot_unstick:{self.seq + (0 if self.active == 'foot_unstick' else 1)}",
                }
            }
        return {
            "safe_hold": {
                "act": soft_hold_act(self.robot, q_cmd),
                "expect": {"body.valid": True},
                "within": 10,
                "maintain": True,
                "allow_unbet": True,
                "want": 0.05,
                "channel": "rung",
                "skill": "safe_hold",
            }
        }
