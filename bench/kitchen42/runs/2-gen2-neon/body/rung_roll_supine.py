"""Layer 1 prone/side/bridge-to-supine roll rung composing prim_interp (500 Hz).

Emits 4 competing strategies:
- roll_supine_pos / roll_supine_neg: exact r019 direct prone flips
- roll_supine_tuck: compact tucked-knee roll for wall/drawer-adjacent poses
- roll_supine_collapse: asymmetric side-collapse verified 0.42 s from crab-bridge/downward-dog
All share falsifiable supine expectation derived.xfz >= 0.82, derived.z <= 0.22.
"""
from prim_interp import cyclic_poses, smoothstep_q
from prim_spec import DT


class RollSupineRung:
    """Roll from prone, side-lying, or bridge onto flat supine back (xfz >= 0.82, z <= 0.22)."""

    IDS = ("roll_supine_pos", "roll_supine_neg", "roll_supine_tuck", "roll_supine_collapse")

    def __init__(self, robot, lib):
        self.robot = robot
        self.p_pos = lib["prone_poses"]
        self.p_neg = [robot.mirror_pose(p) for p in self.p_pos]
        self.d1, self.d2 = lib["prone_durs"]
        self.flop_pos = lib["prone_flop"]
        self.flop_neg = robot.mirror_pose(self.flop_pos)
        tr_p, self.tr_durs = lib["tuck_roll"]
        self.tr_pos = tr_p
        self.tr_neg = [robot.mirror_pose(p) for p in tr_p]
        self.col_pos = lib["side_collapse"]
        self.col_neg = robot.mirror_pose(self.col_pos)
        self.supine_ready = lib["supine_ready"]
        self.active = None
        self.t = 0.0
        self.q0 = None
        self.flopped = False
        self.flop_t0 = 0.0
        self.flop_q0 = None
        self.flop_side = 1
        self.tuck_side = 1
        self.col_side = 1
        self.seq = 0

    def on_handoff(self, active_id, q_cmd, state):
        d = state["derived"]
        if active_id in self.IDS:
            if active_id != self.active:
                self.active = active_id
                self.seq += 1
                self.t = 0.0
                self.q0 = list(q_cmd)
                self.flopped = False
                self.flop_q0 = None
                self.tuck_side = 1 if d["ylz"] <= 0.0 else -1
                self.col_side = 1 if (self.seq % 2 == 1) else -1
            else:
                self.t += DT
            if not self.flopped and active_id != "roll_supine_collapse" and d["xfz"] > 0.22:
                self.flopped = True
                self.flop_t0 = self.t
                self.flop_q0 = list(q_cmd)
                self.flop_side = 1 if d["ylz"] <= 0.0 else -1
            elif not self.flopped and active_id == "roll_supine_collapse" and self.t >= 0.70 and d["xfz"] > 0.22:
                self.flopped = True
                self.flop_t0 = self.t
                self.flop_q0 = list(q_cmd)
                self.flop_side = 1 if d["ylz"] <= 0.0 else -1
        else:
            self.active = None
            self.t = 0.0
            self.q0 = None
            self.flopped = False

    def on_result(self, res, q_cmd):
        if res.get("id") in self.IDS:
            self.active = None
            self.t = 0.0
            self.q0 = list(q_cmd)
            self.flopped = False
            self.flop_q0 = None

    def _eval_side(self, bid, side, q_cmd):
        is_act = (self.active == bid)
        q0 = self.q0 if (is_act and self.q0 is not None) else q_cmd
        t = self.t if is_act else 0.0
        if is_act and self.flopped and self.flop_q0 is not None:
            pf = self.flop_pos if self.flop_side > 0 else self.flop_neg
            q = smoothstep_q(self.flop_q0, pf, t - self.flop_t0, 0.45)
            return q, self.robot.kp_roll, self.robot.kd_roll
        p1, p2 = (self.p_pos if side > 0 else self.p_neg)
        if t < self.d1:
            q = smoothstep_q(q0, p1, t, self.d1)
        else:
            q = smoothstep_q(p1, p2, t - self.d1, self.d2)
        return q, self.robot.kp_roll, self.robot.kd_roll

    def _eval_tuck(self, state, q_cmd):
        is_act = (self.active == "roll_supine_tuck")
        q0 = self.q0 if (is_act and self.q0 is not None) else q_cmd
        t = self.t if is_act else 0.0
        if is_act and self.flopped and self.flop_q0 is not None:
            pf = self.flop_pos if self.flop_side > 0 else self.flop_neg
            q = smoothstep_q(self.flop_q0, pf, t - self.flop_t0, 0.45)
            return q, self.robot.kp_roll, self.robot.kd_roll
        side = self.tuck_side if is_act else (1 if state["derived"]["ylz"] <= 0.0 else -1)
        poses = self.tr_pos if side > 0 else self.tr_neg
        q = cyclic_poses(q0, poses, self.tr_durs, t)
        return q, self.robot.kp_kf, self.robot.kd_kf

    def _eval_collapse(self, state, q_cmd):
        is_act = (self.active == "roll_supine_collapse")
        t = self.t if is_act else 0.0
        d = state["derived"]
        if t < 0.85:
            if d["z"] > 0.26 and d["upright"] > 0.35:
                # Perched/wedged under fixture (fridge/oven door): push forward & crouch out!
                p_off = self.robot.pose({0: -0.35, 6: -0.35, 3: 0.25, 9: 0.25, 14: 0.55, 15: 0.95, 22: 0.95, 18: 0.10, 25: 0.10})
                return smoothstep_q(q_cmd, p_off, t, 0.45), self.robot.kp_roll, self.robot.kd_roll
            return list(self.supine_ready), [0.0] * len(q_cmd), [1.5] * len(q_cmd)
        p_col = self.col_pos if self.col_side > 0 else self.col_neg
        p2 = self.p_pos[1] if self.col_side > 0 else self.p_neg[1]
        if t < 1.45:
            return smoothstep_q(self.supine_ready, p_col, t - 0.85, 0.55), self.robot.kp_roll, self.robot.kd_roll
        if is_act and self.flopped and self.flop_q0 is not None:
            pf = self.flop_pos if self.flop_side > 0 else self.flop_neg
            return smoothstep_q(self.flop_q0, pf, t - self.flop_t0, 0.45), self.robot.kp_roll, self.robot.kd_roll
        return smoothstep_q(p_col, p2, t - 1.45, 0.55), self.robot.kp_roll, self.robot.kd_roll

    def propose(self, state, q_cmd):
        d = state["derived"]
        if (d["z"] >= 0.62 and d["upright"] >= 0.80) or (d["xfz"] >= 0.82 and d["z"] <= 0.16):
            return {}
        aid = lambda bid: f"{bid}:{self.seq + (0 if self.active == bid else 1)}"
        if d["squat_ready"] or (not self.active and d["upright"] >= 0.48 and d["z"] >= 0.15 and d["sum_fn"] >= 125.0):
            # Overhead-jam fallback strictly below squat_rise (want=0.86): only fires if squat_rise fails/withdraws!
            q_c, kp_c, kd_c = self._eval_collapse(state, q_cmd)
            return {
                "roll_supine_collapse": {
                    "act": {"q": q_c, "kp": kp_c, "kd": kd_c},
                    "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                    "within": 1500,
                    "maintain": False,
                    "want": 0.60,
                    "channel": "rung",
                    "skill": "roll_supine_collapse",
                    "attempt_id": aid("roll_supine_collapse"),
                }
            }
        q_p, kp_p, kd_p = self._eval_side("roll_supine_pos", 1, q_cmd)
        q_n, kp_n, kd_n = self._eval_side("roll_supine_neg", -1, q_cmd)
        q_t, kp_t, kd_t = self._eval_tuck(state, q_cmd)
        q_c, kp_c, kd_c = self._eval_collapse(state, q_cmd)
        bridged = d["z"] > 0.22
        return {
            "roll_supine_pos": {
                "act": {"q": q_p, "kp": kp_p, "kd": kd_p},
                "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                "within": 1750,
                "maintain": False,
                "want": 0.74,
                "channel": "rung",
                "skill": "roll_supine_pos",
                "attempt_id": aid("roll_supine_pos"),
            },
            "roll_supine_neg": {
                "act": {"q": q_n, "kp": kp_n, "kd": kd_n},
                "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                "within": 1750,
                "maintain": False,
                "want": 0.72,
                "channel": "rung",
                "skill": "roll_supine_neg",
                "attempt_id": aid("roll_supine_neg"),
            },
            "roll_supine_tuck": {
                "act": {"q": q_t, "kp": kp_t, "kd": kd_t},
                "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                "within": 1750,
                "maintain": False,
                "want": 0.70,
                "channel": "rung",
                "skill": "roll_supine_tuck",
                "attempt_id": aid("roll_supine_tuck"),
            },
            "roll_supine_collapse": {
                "act": {"q": q_c, "kp": kp_c, "kd": kd_c},
                "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.16}},
                "within": 1500,
                "maintain": False,
                "want": 0.77 if bridged else 0.71,
                "channel": "rung",
                "skill": "roll_supine_collapse",
                "attempt_id": aid("roll_supine_collapse"),
            },
        }
