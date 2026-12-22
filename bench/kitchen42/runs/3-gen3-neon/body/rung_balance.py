"""Layer 1 squat-rise, unsupported balance hold, and counter-arm unhook rung (500 Hz)."""
from prim_balance_reflex import balance_reflex, squat_manifold, unhook_arms_overlay
from prim_spec import DT, L_KNEE, R_KNEE, clamp


class BalanceRung:
    """Composes prim_balance_reflex for squat_rise, balance_stand, and unhook_arms."""

    IDS = ("squat_rise", "balance_stand", "unhook_arms")

    def __init__(self, robot):
        self.robot = robot
        self.active = None
        self.squat_s = 0.0
        self.fall_t = 0.0
        self.unhook_t = 0.0
        self.unhook_done = False
        self.unhook_cd = 0
        self.seq = 0

    def on_handoff(self, active_id, q_cmd, state):
        d = state["derived"]
        if active_id == "squat_rise":
            if self.active != "squat_rise":
                self.seq += 1
                q_now = state["motors"]["q"]
                kn = 0.5 * (q_now[L_KNEE] + q_now[R_KNEE])
                self.squat_s = clamp((2.45 - kn) / (2.45 - 0.65), 0.0, 1.0)
                self.fall_t = 0.0
            elif d["upright"] > 0.78 and d["min_fn"] > 50.0:
                self.squat_s = clamp(self.squat_s + 0.32 * DT, 0.0, 1.0)
            self.fall_t = (self.fall_t + DT) if (d["upright"] < 0.35 or d["z"] < 0.20 or d["sum_fn"] < 40.0) else 0.0
            self.active = "squat_rise"
        elif active_id == "balance_stand":
            if self.active != "balance_stand":
                q_now = state["motors"]["q"]
                kn = 0.5 * (q_now[L_KNEE] + q_now[R_KNEE])
                measured = clamp((2.45 - kn) / (2.45 - 0.65), 0.60, 1.0)
                self.squat_s = max(self.squat_s, measured) if self.active == "squat_rise" else max(0.85, measured)
            elif d["upright"] > 0.88 and d["min_fn"] >= 35.0:
                self.squat_s = clamp(self.squat_s + 0.28 * DT, 0.0, 1.0)
            self.fall_t = (self.fall_t + DT) if (d["upright"] < 0.50 or d["z"] < 0.42) else 0.0
            self.active = "balance_stand"
        elif active_id == "unhook_arms":
            if self.active != "unhook_arms":
                self.seq += 1
            self.unhook_t = (self.unhook_t + DT) if self.active == "unhook_arms" else 0.0
            self.fall_t = (self.fall_t + DT) if (d["upright"] < 0.50 or d["z"] < 0.42) else 0.0
            if self.unhook_t >= 2.1:
                self.unhook_done = True
                self.unhook_cd = 2500
            self.active = "unhook_arms"
        else:
            self.active = None
            self.fall_t = 0.0
            self.unhook_t = 0.0
            if self.unhook_cd > 0:
                self.unhook_cd -= 1
            if self.unhook_cd == 0 and (d["z"] < 0.35 or d["py"] <= -1.05 or d["l_hand_y"] > -0.60 or d["r_hand_y"] > -0.60):
                self.unhook_done = False

    def propose(self, state, q_cmd):
        d = state["derived"]
        body = state["body"]
        near_counter = d["py"] > -0.98
        kp, kd = self.robot.kp_bal, self.robot.kd_bal
        out = {}

        # 1. Sustained unsupported feet-only balance hold (maintain bet every 0.1 s)
        # Use sum_fn >= 150 N so single-support footstep transitions never falsely drop to squat_rise!
        standing = (
            (d["z"] >= 0.65 and d["upright"] >= 0.88 and d["sum_fn"] >= 150.0)
            or (self.active in ("balance_stand", "unhook_arms") and self.fall_t < 0.35)
        )
        if standing:
            s_bal = self.squat_s if self.active == "balance_stand" else 1.0
            base = squat_manifold(self.robot, s_bal, tuck_arms=near_counter)
            tgt = balance_reflex(self.robot, base, body, d, squat_s=s_bal)
            q_bal = self.robot.slew(q_cmd, tgt, max_rate=3.8)
            out["balance_stand"] = {
                "act": {"q": q_bal, "kp": kp, "kd": kd},
                "expect": {
                    "derived.z": {">=": 0.50},
                    "derived.upright": {">=": 0.80},
                },
                "within": 50,
                "maintain": True,
                "want": 0.25,
                "channel": "rung",
                "skill": "balance_stand",
            }
            if (
                not self.unhook_done
                and d["py"] > -1.05
                and (
                    (d["l_hand_y"] > -0.52 and d["l_hand_z"] > 0.78)
                    or (d["r_hand_y"] > -0.52 and d["r_hand_z"] > 0.78)
                )
            ):
                u_tgt = unhook_arms_overlay(self.robot, tgt, self.unhook_t)
                q_uh = self.robot.slew(q_cmd, u_tgt, max_rate=3.8)
                kp_uh = list(kp)
                for j in range(15, 29):
                    kp_uh[j] = self.robot.def_kp[j] * 5.0
                out["unhook_arms"] = {
                    "act": {"q": q_uh, "kp": kp_uh, "kd": kd},
                    "expect": {"derived.l_hand_y": {"<=": -0.55}, "derived.r_hand_y": {"<=": -0.55}},
                    "within": 1100,
                    "maintain": False,
                    "want": 0.93,
                    "channel": "rung",
                    "skill": "unhook_arms",
                    "attempt_id": f"unhook_arms:{self.seq + (0 if self.active == 'unhook_arms' else 1)}",
                }
            return out

        # 2. Squat-to-stand rise (enters only after 15-tick debounced squat_ready, matching r019)
        in_squat = (not d.get("in_door_bay", False)) and (d["squat_ready"] or (self.active == "squat_rise" and self.fall_t < 0.35))
        if in_squat:
            s = self.squat_s if self.active == "squat_rise" else clamp(
                (2.45 - 0.5 * (state["motors"]["q"][L_KNEE] + state["motors"]["q"][R_KNEE])) / 1.80, 0.0, 1.0
            )
            base = squat_manifold(self.robot, s, tuck_arms=near_counter)
            tgt = balance_reflex(self.robot, base, body, d, squat_s=s)
            q_sq = self.robot.slew(q_cmd, tgt, max_rate=3.5)
            out["squat_rise"] = {
                "act": {"q": q_sq, "kp": kp, "kd": kd},
                "expect": {"derived.z": {">=": 0.65}, "derived.upright": {">=": 0.88}, "derived.sum_fn": {">=": 150.0}},
                "within": 2500,
                "maintain": False,
                "want": 0.88,
                "channel": "rung",
                "skill": "squat_rise",
                "attempt_id": f"squat_rise:{self.seq + (0 if self.active == 'squat_rise' else 1)}",
            }

        return out
