"""Layer 1 safety floor, foot-unstick, hand-unstick & arm-unjam rung (500 Hz)."""
import json
from pathlib import Path

from prim_damp import safe_damp_act, soft_hold_act
from prim_interp import smoothstep_q
from prim_spec import (
    DT, L_ANK_P, L_ELB, L_HIP_P, L_KNEE, L_SH_P, L_SH_R, L_SH_Y, N_MOTORS,
    R_ANK_P, R_ELB, R_HIP_P, R_KNEE, R_SH_P, R_SH_R, WAIST_P, WAIST_R,
)


def _load_hand_bank(path, robot):
    try:
        if not path.is_file():
            return [], []
        raw = json.loads(path.read_text(encoding="utf-8"))
        right_m, left_m = [], []
        for entry in raw:
            qs_r = [robot.safe_q(list(q) + [0.0] * (N_MOTORS - len(q))) for q in entry["q"]]
            qs_l = [robot.mirror_pose(q) for q in qs_r]
            ds = [int(x) for x in entry["d"]]
            right_m.append((qs_r, ds))
            left_m.append((qs_l, ds))
        return right_m, left_m
    except Exception:
        return [], []


def _load_inv_unhook(path, robot):
    try:
        if not path.is_file():
            return [], []
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = raw if isinstance(raw, list) else [{"q": [raw["p1"], raw["p2"]], "d": raw["d"]}]
        left_m, right_m = [], []
        for e in entries:
            qs_l = [robot.safe_q(list(q) + [0.0] * (N_MOTORS - len(q))) for q in e["q"]]
            qs_r = [robot.mirror_pose(q) for q in qs_l]
            ds = [int(x) for x in e["d"]]
            left_m.append((qs_l, ds))
            right_m.append((qs_r, ds))
        return left_m, right_m
    except Exception:
        return [], []


def _load_door_bank(path, robot):
    try:
        if not path.is_file():
            return [], []
        raw = json.loads(path.read_text(encoding="utf-8"))
        def _parse(lst):
            out = []
            for e in lst:
                qs = [robot.safe_q(list(q) + [0.0] * (N_MOTORS - len(q))) for q in e["q"]]
                ds = [int(x) for x in e["d"]]
                ramp = int(e.get("ramp", 45))
                out.append((qs, ds, ramp))
            return out
        if isinstance(raw, dict):
            return _parse(raw.get("climb") or []), _parse(raw.get("pop") or [])
        return _parse(raw), []
    except Exception:
        return [], []


class SafeRung:
    """Emergency invalid-state damper, floor-slab foot/hand unstick, inverted/drawer unhook, door-impale unstick, shoulder unjam, and hold."""

    HAND_IDS = ("hand_unstick_0", "hand_unstick_1", "hand_unstick_2")
    INV_IDS = ("drawer_unhook_0", "drawer_unhook_1", "drawer_unhook_2")
    CLIMB_IDS = ("door_climb_0", "door_climb_1")
    POP_IDS = ("door_pop_0", "door_pop_1", "door_pop_2", "door_pop_3", "door_pop_4")
    DOOR_IDS = CLIMB_IDS + POP_IDS
    SPEC_IDS = ("foot_pry_unstick", "arm_unjam") + HAND_IDS + INV_IDS + DOOR_IDS

    def __init__(self, robot):
        self.robot = robot
        self.foot_pry_r = [
            robot.pose({
                R_HIP_P: 0.80, 7: -0.60, 8: -1.80, R_KNEE: 0.10, R_ANK_P: 0.52, 11: -0.26,
                L_HIP_P: -1.80, L_KNEE: 2.50, L_SH_P: 0.40, R_SH_P: 0.40,
            }),
            robot.pose({
                R_HIP_P: -2.30, 7: 0.30, 8: 1.50, R_KNEE: 2.60, R_ANK_P: -0.85, 11: 0.26,
                L_HIP_P: 0.20, L_KNEE: 0.20, L_SH_P: 0.40, R_SH_P: 0.40,
            }),
        ]
        self.foot_pry_l = [robot.mirror_pose(p) for p in self.foot_pry_r]
        self.foot_pry_d = (180, 200)
        self.unstick_kp, self.unstick_kd = robot.gains(kp_s=2.0, kd_s=1.2, leg=6.0, waist=4.0, arm=5.0, ank=6.0)
        self.hand_kp, self.hand_kd = robot.gains(kp_s=2.0, kd_s=1.25, leg=5.2, waist=4.8, arm=12.5, ank=3.2)
        self.unjam_kp, self.unjam_kd = robot.gains(kp_s=1.8, kd_s=1.25, leg=3.5, waist=4.0, arm=7.8, ank=2.5)
        self.unjam_l = [
            robot.pose({L_HIP_P: -1.4, R_HIP_P: -1.4, L_KNEE: 2.2, R_KNEE: 2.2, WAIST_P: 0.45, WAIST_R: 0.45,
                        R_SH_P: 1.5, R_SH_R: -0.3, R_ELB: 0.1, L_SH_P: 0.0, L_SH_R: 2.0, L_SH_Y: -1.5, L_ELB: -0.9}),
            robot.pose({L_HIP_P: 0.3, R_HIP_P: 0.3, L_KNEE: 0.4, R_KNEE: 0.4, WAIST_P: -0.3, WAIST_R: 0.45,
                        R_SH_P: 0.8, R_SH_R: -0.3, R_ELB: 0.2, L_SH_P: -1.2, L_SH_R: 2.0, L_SH_Y: 0.0, L_ELB: 0.3}),
            robot.pose({L_SH_P: 0.2, L_SH_R: 0.4, L_SH_Y: 0.0, L_ELB: 0.5, R_SH_P: 0.2, R_SH_R: -0.4, R_ELB: 0.5}),
        ]
        self.unjam_r = [robot.mirror_pose(p) for p in self.unjam_l]
        self.unjam_d = (350, 450, 300)
        self.hand_r, self.hand_l = _load_hand_bank(Path(__file__).with_name("hand_unstick_bank.json"), robot)
        self.inv_l, self.inv_r = _load_inv_unhook(Path(__file__).with_name("inv_unhook_winner.json"), robot)
        self.inv_kp, self.inv_kd = robot.gains(kp_s=1.8, kd_s=1.3, leg=3.5, waist=3.2, arm=4.0, ank=2.5)
        self.door_climb, self.door_pop = _load_door_bank(Path(__file__).with_name("door_unstick_bank.json"), robot)
        self.door_kp, self.door_kd = robot.gains(kp_s=2.0, kd_s=1.2, leg=5.5, waist=5.5, arm=6.5, ank=4.0)
        self.door_recent_fails = set()
        self.active = None
        self.t = 0.0
        self.ticks = 0
        self.seq = 0
        self.q0 = None
        self.stuck_side = "right"
        self.foot_side = "right"
        self.inv_side = "left"
        self.inv_stuck_ticks = 0
        self.jam_side = "left"

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.SPEC_IDS:
            if active_id != self.active:
                self.seq += 1
                self.t = 0.0
                self.ticks = 0
                self.q0 = list(state["motors"]["q"])
                d = state.get("derived") or {}
                self.stuck_side = "left" if d.get("l_hand_z", 0.0) < d.get("r_hand_z", 0.0) else "right"
                b = state.get("body") or {}
                self.inv_side = "left" if float(b.get("l_foot", [0, 0, 0])[2]) >= float(b.get("r_foot", [0, 0, 0])[2]) else "right"
                fn = b.get("foot_fn") or [0.0, 0.0]
                self.foot_side = "left" if (float(b.get("l_foot", [0, 0, 0])[2]) < float(b.get("r_foot", [0, 0, 0])[2]) or float(fn[0]) > float(fn[1])) else "right"
                qn = state["motors"]["q"]
                self.jam_side = "right" if float(qn[23]) > 1.05 else "left"
            else:
                self.t += DT
                self.ticks += 1
        elif active_id != "safe_damp":
            # Preserve arm_unjam/hand_unstick progress across 1-tick transient safe_damp ticks!
            self.t = 0.0
            self.ticks = 0
            self.q0 = None
        self.active = active_id

    def on_result(self, res, q_cmd):
        rid = res.get("id")
        if rid in self.SPEC_IDS:
            if rid in self.DOOR_IDS:
                if res.get("kept"):
                    self.door_recent_fails.clear()
                else:
                    self.door_recent_fails.add(rid)
            self.active = None
            self.ticks = 0
            self.t = 0.0
            self.q0 = list(q_cmd)

    def _eval_cyclic(self, qs, ds, ramp, is_act, state, kp, kd):
        total = max(1, sum(ds))
        tk_all = (self.ticks + 1) if is_act else 1
        cyc = (tk_all - 1) // total
        tk = ((tk_all - 1) % total) + 1
        q_start = (self.q0 if (is_act and self.q0 is not None) else state["motors"]["q"]) if cyc == 0 else qs[-1]
        acc = 0
        q_prev = q_start
        for q_tgt, dur in zip(qs, ds):
            if tk <= acc + dur:
                return smoothstep_q(q_prev, q_tgt, tk - acc, min(max(20, ramp), dur)), kp, kd
            acc += dur
            q_prev = q_tgt
        return list(qs[-1]), kp, kd

    def _eval_seq(self, qs, ds, ramp, is_act, state, kp, kd):
        q_start = self.q0 if (is_act and self.q0 is not None) else state["motors"]["q"]
        tk = (self.ticks + 1) if is_act else 1
        acc = 0
        q_prev = q_start
        for q_tgt, dur in zip(qs, ds):
            if tk <= acc + dur:
                return smoothstep_q(q_prev, q_tgt, tk - acc, min(ramp, dur)), kp, kd
            acc += dur
            q_prev = q_tgt
        return list(qs[-1]), kp, kd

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
        if (d.get("min_foot_z", 0.05) < 0.008 and d.get("max_fn", 0.0) > 600.0) or (
            self.active == "foot_pry_unstick" and d.get("min_foot_z", 0.05) < 0.04 and (d.get("min_foot_z", 0.05) < 0.025 or d.get("max_fn", 0.0) > 650.0)
        ):
            is_act = (self.active == "foot_pry_unstick")
            b = state.get("body") or {}
            fn = b.get("foot_fn") or [0.0, 0.0]
            side = self.foot_side if is_act else (
                "left" if (float(b.get("l_foot", [0, 0, 0])[2]) < float(b.get("r_foot", [0, 0, 0])[2]) or float(fn[0]) > float(fn[1])) else "right"
            )
            qs = self.foot_pry_l if side == "left" else self.foot_pry_r
            q_f, kp_f, kd_f = self._eval_seq(qs, self.foot_pry_d, 40, is_act, state, self.unstick_kp, self.unstick_kd)
            return {
                "foot_pry_unstick": {
                    "act": {"q": q_f, "kp": kp_f, "kd": kd_f},
                    "expect": {"derived.max_fn": {"<=": 650.0}, "derived.min_foot_z": {">=": 0.025}},
                    "within": sum(self.foot_pry_d) + 80,
                    "maintain": False,
                    "want": 0.99,
                    "channel": "rung",
                    "skill": "foot_pry_unstick",
                    "attempt_id": f"foot_pry_unstick:{self.seq + (0 if is_act else 1)}",
                }
            }
        if self.hand_r and (d.get("min_hand_z", 0.10) < -0.015 or (self.active in self.HAND_IDS and d.get("min_hand_z", 0.10) < 0.04)):
            out = {}
            for idx in range(min(3, len(self.hand_r))):
                bid = f"hand_unstick_{idx}"
                is_act = (self.active == bid)
                side = self.stuck_side if is_act else ("left" if d.get("l_hand_z", 0.0) < d.get("r_hand_z", 0.0) else "right")
                qs, ds = (self.hand_l if side == "left" else self.hand_r)[idx]
                q_h, kp_h, kd_h = self._eval_seq(qs, ds, 35, is_act, state, self.hand_kp, self.hand_kd)
                out[bid] = {
                    "act": {"q": q_h, "kp": kp_h, "kd": kd_h},
                    "expect": {"derived.min_hand_z": {">=": 0.04}},
                    "within": sum(ds) + 40,
                    "maintain": False,
                    "want": round(0.96 - 0.01 * idx, 2),
                    "channel": "rung",
                    "skill": bid,
                    "attempt_id": f"{bid}:{self.seq + (0 if is_act else 1)}",
                }
            return out
        if d.get("max_foot_z", 0.05) > 0.62 and d.get("upright", 1.0) < -0.20:
            self.inv_stuck_ticks += 1
        else:
            self.inv_stuck_ticks = 0
        if self.inv_l and (
            self.inv_stuck_ticks >= 150
            or (self.active in self.INV_IDS and d.get("max_foot_z", 0.05) > 0.25)
        ):
            out = {}
            b = state.get("body") or {}
            side = self.inv_side if self.active in self.INV_IDS else (
                "left" if float(b.get("l_foot", [0, 0, 0])[2]) >= float(b.get("r_foot", [0, 0, 0])[2]) else "right"
            )
            bank = self.inv_l if side == "left" else self.inv_r
            for idx, (qs, ds) in enumerate(bank[:3]):
                bid = f"drawer_unhook_{idx}"
                is_act = (self.active == bid)
                q_i, kp_i, kd_i = self._eval_seq(qs, ds, 75, is_act, state, self.inv_kp, self.inv_kd)
                out[bid] = {
                    "act": {"q": q_i, "kp": kp_i, "kd": kd_i},
                    "expect": {"derived.max_foot_z": {"<=": 0.25}},
                    "within": sum(ds) + 140,
                    "maintain": False,
                    "want": round(0.98 - 0.01 * idx, 2),
                    "channel": "rung",
                    "skill": bid,
                    "attempt_id": f"{bid}:{self.seq + (0 if is_act else 1)}",
                }
            return out
        if d.get("arm_jam") and d.get("z", 0.0) < 0.45:
            is_act = (self.active == "arm_unjam")
            side = self.jam_side if is_act else ("right" if float(q_now[23]) > 1.05 else "left")
            qs = self.unjam_r if side == "right" else self.unjam_l
            q_u, kp_u, kd_u = self._eval_seq(qs, self.unjam_d, 70, is_act, state, self.unjam_kp, self.unjam_kd)
            return {
                "arm_unjam": {
                    "act": {"q": q_u, "kp": kp_u, "kd": kd_u},
                    "expect": {"derived.arm_jam": False},
                    "within": sum(self.unjam_d) + 60,
                    "maintain": False,
                    "want": 0.95,
                    "channel": "rung",
                    "skill": "arm_unjam",
                    "attempt_id": f"arm_unjam:{self.seq + (0 if is_act else 1)}",
                }
            }
        if self.door_climb or self.door_pop:
            px, py, pz, up = d.get("px", 0.0), d.get("py", -2.0), d.get("z", 1.0), d.get("upright", 1.0)
            in_door_trap = (
                d.get("in_door_bay", False)
                and (
                    py > -0.98
                    or (pz > 0.30 and d.get("sum_fn", 0.0) < 80.0)
                )
            )
            if in_door_trap or (self.active in self.DOOR_IDS and d.get("in_door_bay", False)):
                out = {}
                if (pz < 0.48 and self.active not in self.POP_IDS) or (self.active in self.CLIMB_IDS and pz < 0.50):
                    for idx, (qs, ds, ramp) in enumerate(self.door_climb[:2]):
                        bid = f"door_climb_{idx}"
                        is_act = (self.active == bid)
                        q_d, kp_d, kd_d = self._eval_cyclic(qs, ds, ramp, is_act, state, self.door_kp, self.door_kd)
                        out[bid] = {
                            "act": {"q": q_d, "kp": kp_d, "kd": kd_d},
                            "expect": {"derived.z": {">=": 0.50}},
                            "within": 4500,
                            "maintain": False,
                            "want": round(0.95 - 0.01 * idx, 2),
                            "channel": "rung",
                            "skill": bid,
                            "attempt_id": f"{bid}:{self.seq + (0 if is_act else 1)}",
                        }
                else:
                    for idx, (qs, ds, ramp) in enumerate(self.door_pop[:5]):
                        bid = f"door_pop_{idx}"
                        is_act = (self.active == bid)
                        q_d, kp_d, kd_d = self._eval_cyclic(qs, ds, ramp, is_act, state, self.door_kp, self.door_kd)
                        out[bid] = {
                            "act": {"q": q_d, "kp": kp_d, "kd": kd_d},
                            "expect": {"derived.in_door_bay": False},
                            "within": 3000,
                            "maintain": False,
                            "want": round(0.96 - 0.01 * idx, 2),
                            "channel": "rung",
                            "skill": bid,
                            "attempt_id": f"{bid}:{self.seq + (0 if is_act else 1)}",
                        }
                if self.door_recent_fails:
                    fresh = {k: v for k, v in out.items() if k not in self.door_recent_fails}
                    if fresh:
                        out = fresh
                    else:
                        self.door_recent_fails.clear()
                return out
            elif not d.get("in_door_bay", False):
                self.door_recent_fails.clear()
        return {
            "safe_hold": {
                "act": soft_hold_act(self.robot, q_cmd),
                "expect": {"body.valid": True},
                "within": 10,
                "maintain": True,
                "allow_unbet": True,
                "want": 0.001,
                "channel": "rung",
                "skill": "safe_hold",
            }
        }
