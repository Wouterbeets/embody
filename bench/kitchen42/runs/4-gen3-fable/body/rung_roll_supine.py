"""Layer 1 prone/side/bridge-to-supine roll rung composing prim_interp (500 Hz).

Emits 4 competing strategies:
- roll_supine_pos / roll_supine_neg: exact r019 direct prone flips
- roll_supine_tuck: compact tucked-knee roll for wall/drawer-adjacent poses
- roll_supine_collapse: asymmetric side-collapse verified 0.42 s from crab-bridge/downward-dog
All share falsifiable supine expectation derived.xfz >= 0.82, derived.z <= 0.22.
"""
from pathlib import Path
import json

from prim_interp import cyclic_poses, smoothstep_q
from prim_spec import DT


def _load_astra_rolls(path):
    """Load top 2 GPU-evolved roll motions per pose from Astra's frozen bank (optional)."""
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        out = {}
        for pose in ("left", "right", "prone"):
            entries = data.get(pose) or []
            valid = []
            for e in entries:
                m = e.get("motion") if isinstance(e, dict) else None
                if isinstance(m, list) and len(m) == 88:
                    first, second = int(m[0]), int(m[1])
                    if 120 <= first <= 250 and 120 <= second <= 250:
                        arr = [first, second] + [float(x) for x in m[2:]]
                        # Keep shoulder rolls safely inside +/-1.20 so rolls never trigger self-embedding
                        for off in (2, 45):
                            arr[off + 16] = max(arr[off + 16], -1.20)
                            arr[off + 23] = min(arr[off + 23], 1.20)
                        valid.append(arr)
            if valid:
                out[pose] = valid[:4]
        return out
    except Exception:
        return {}


UP_AIR_GUARD = 250  # ticks an upright, high body may be unloaded before floor rolls are offered


class RollSupineRung:
    """Roll from prone, side-lying, or bridge onto flat supine back (xfz >= 0.82, z <= 0.22)."""

    LEGACY_IDS = ("roll_supine_pos", "roll_supine_neg", "roll_supine_tuck", "roll_supine_collapse")
    ASTRA_IDS = tuple(f"astra_roll_{p}_{i}" for p in ("left", "right", "prone") for i in range(4))
    IDS = LEGACY_IDS + ASTRA_IDS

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
        self.astra_rolls = _load_astra_rolls(Path(__file__).with_name("astra_frozen_rolls.json"))
        self.astra_ticks = 0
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
        self.inv_stuck_ticks = 0
        self.recent_fails = set()

    @staticmethod
    def _classify_roll_pose(d):
        if d["xfz"] <= -0.8:
            return "prone"
        if d["xfz"] < 0.8:
            return "left" if d["ylz"] < 0.0 else "right"
        return None

    def _eval_astra_motion(self, bid, motion, q_cmd):
        """Exact 3-stage smoothstep trajectory from Astra's allpose.py turn()."""
        first, second = motion[0], motion[1]
        a, b = motion[2:45], motion[45:88]
        is_act = (self.active == bid)
        q0 = self.q0 if (is_act and self.q0 is not None) else q_cmd
        tk = (self.astra_ticks + 1) if is_act else 1
        if tk <= first:
            q = smoothstep_q(q0, a, tk, first)
        elif tk <= first + second:
            q = smoothstep_q(a, b, tk - first, second)
        elif tk <= first + second + 200:
            q = smoothstep_q(b, self.supine_ready, tk - first - second, 200)
        else:
            q = list(self.supine_ready)
        return q, self.robot.kp_roll, self.robot.kd_roll

    def on_handoff(self, active_id, q_cmd, state):
        d = state["derived"]
        if active_id in self.IDS:
            if active_id != self.active:
                self.active = active_id
                self.seq += 1
                self.t = 0.0
                self.astra_ticks = 0
                self.q0 = list(state["motors"]["q"]) if active_id in self.ASTRA_IDS else list(q_cmd)
                self.flopped = False
                self.flop_q0 = None
                self.tuck_side = 1 if d["ylz"] <= 0.0 else -1
                self.col_side = 1 if (self.seq % 2 == 1) else -1
            else:
                self.t += DT
                self.astra_ticks += 1
            if active_id in self.LEGACY_IDS:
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
            self.astra_ticks = 0
            self.q0 = None
            self.flopped = False

    def on_result(self, res, q_cmd):
        rid = res.get("id")
        if rid in self.IDS:
            if res.get("kept"):
                self.recent_fails.clear()
            else:
                self.recent_fails.add(rid)
            self.active = None
            self.t = 0.0
            self.astra_ticks = 0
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
        if t < 0.85:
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
        if d.get("max_foot_z", 0.05) > 0.62 and d["upright"] < -0.20:
            self.inv_stuck_ticks += 1
        else:
            self.inv_stuck_ticks = 0
        # Upright and high but feet momentarily unloaded (hop, tiptoe, handoff): NOT a fall. Only a sustained 0.5 s perch may roll.
        if self.active is None and d["z"] >= 0.60 and d["upright"] >= 0.80:
            self.up_air = getattr(self, "up_air", 0) + 1
            if self.up_air < UP_AIR_GUARD:
                return {}
        else:
            self.up_air = 0
        if (
            (d["z"] >= 0.65 and d["upright"] >= 0.86 and d["sum_fn"] >= 140.0)
            or d["squat_ready"]
            or (d["upright"] >= 0.58 and d["z"] >= 0.28 and d["min_fn"] >= 35.0 and d["sum_fn"] >= 120.0)
            or (d["xfz"] >= 0.80 and d["z"] <= 0.22)
            or (self.inv_stuck_ticks >= 150)
            or (d.get("min_foot_z", 0.05) < 0.008 and d.get("max_fn", 0.0) > 600.0)
            or d.get("in_door_bay", False)
        ):
            if d["z"] >= 0.65 and d["upright"] >= 0.86 and d["sum_fn"] >= 140.0:
                self.recent_fails.clear()
            return {}
        aid = lambda bid: f"{bid}:{self.seq + (0 if self.active == bid else 1)}"
        q_p, kp_p, kd_p = self._eval_side("roll_supine_pos", 1, q_cmd)
        q_n, kp_n, kd_n = self._eval_side("roll_supine_neg", -1, q_cmd)
        q_t, kp_t, kd_t = self._eval_tuck(state, q_cmd)
        q_c, kp_c, kd_c = self._eval_collapse(state, q_cmd)
        bridged = d["z"] > 0.22
        out = {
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
                "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                "within": 1500,
                "maintain": False,
                "want": 0.77 if bridged else 0.45,
                "channel": "rung",
                "skill": "roll_supine_collapse",
                "attempt_id": aid("roll_supine_collapse"),
            },
        }
        pose = self._classify_roll_pose(d)
        # Keep any in-flight Astra roll active across transient z > 0.22 or pose flips so LeanLoop never voids it mid-roll!
        if self.active in self.ASTRA_IDS:
            parts = self.active.split("_")
            apose, aidx = parts[2], int(parts[3])
            if apose in self.astra_rolls and aidx < len(self.astra_rolls[apose]):
                q_a, kp_a, kd_a = self._eval_astra_motion(self.active, self.astra_rolls[apose][aidx], state["motors"]["q"])
                out[self.active] = {
                    "act": {"q": q_a, "kp": kp_a, "kd": kd_a},
                    "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                    "within": 850,
                    "maintain": False,
                    "want": 0.84,
                    "channel": "rung",
                    "skill": self.active,
                    "attempt_id": aid(self.active),
                }
        if not bridged and pose in self.astra_rolls:
            for idx, motion in enumerate(self.astra_rolls[pose]):
                bid = f"astra_roll_{pose}_{idx}"
                if bid in out:
                    continue
                q_a, kp_a, kd_a = self._eval_astra_motion(bid, motion, state["motors"]["q"])
                out[bid] = {
                    "act": {"q": q_a, "kp": kp_a, "kd": kd_a},
                    "expect": {"derived.xfz": {">=": 0.82}, "derived.z": {"<=": 0.22}},
                    "within": 850,
                    "maintain": False,
                    "want": max(0.76, 0.82 - 0.02 * idx),
                    "channel": "rung",
                    "skill": bid,
                    "attempt_id": aid(bid),
                }
        if self.recent_fails:
            fresh = {k: v for k, v in out.items() if k not in self.recent_fails}
            if fresh:
                out = fresh
            else:
                self.recent_fails.clear()
        return out
