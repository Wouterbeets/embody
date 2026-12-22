"""Layer 1 multi-strategy wall/corner/drawer escape rung composing prim_interp + GPU Dojo roll_to_clear (500 Hz).

Emits competing strategies with falsifiable clearance/orientation expectations so
embody.Loop automatically falls back when one escape strategy stalls against a wall
or hooks a foot on a drawer/counter.
"""
import json
from pathlib import Path

from prim_interp import cyclic_poses, smoothstep_q
from prim_spec import DT, N_MOTORS


def _load_dojo_clear(path, robot):
    try:
        if not path.is_file():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        lat = raw.get("lat_left")
        if not lat:
            return None
        p1_l = robot.safe_q(list(lat["p1"]) + [0.0] * (N_MOTORS - len(lat["p1"])))
        p2_l = robot.safe_q(list(lat["p2"]) + [0.0] * (N_MOTORS - len(lat["p2"])))
        # Clamp shoulder roll away from +/-1.588 self-embedding limits (verified +0.564m disp, 0 jam risk)
        for p in (p1_l, p2_l):
            p[16] = max(p[16], -0.40)
            p[23] = min(p[23], 0.40)
        p1_r = robot.mirror_pose(p1_l)
        p2_r = robot.mirror_pose(p2_l)
        d1, d2 = int(lat["d"][0]), int(lat["d"][1])
        return {"left": (p1_l, p2_l), "right": (p1_r, p2_r), "d": (d1, d2)}
    except Exception:
        return None


class RestReflex:
    """Pinned on the floor (seconds of floor work without travel): thrashing in a vice only keeps the contact alive. Go slack, wait, retry."""
    ID, TRAVEL, PATIENCE, REST = "lie_still", 0.12, 6000, 2500

    def __init__(self):
        self.ref, self.ticks, self.q0 = None, 0, None

    def propose(self, d, q_now):
        if d["z"] > 0.35 or self.ref is None or (d["px"] - self.ref[0]) ** 2 + (d["py"] - self.ref[1]) ** 2 > self.TRAVEL ** 2:
            self.ref, self.ticks, self.q0 = (d["px"], d["py"]), 0, None
        self.ticks += 1
        k = self.ticks - self.PATIENCE
        if k < 0 or k % (self.PATIENCE + self.REST) >= self.REST:
            self.q0 = None
            return None
        if self.q0 is None:
            self.q0 = list(q_now)
        n = k // (self.PATIENCE + self.REST)
        return {"act": {"q": list(self.q0), "kp": [8.0] * N_MOTORS, "kd": [2.0] * N_MOTORS}, "expect": {"spatial.min_m": {"delta_ge": 0.15}},
                "within": self.REST, "maintain": False, "want": 1.0, "channel": "rung", "owns": ("body",), "skill": self.ID, "attempt_id": f"{self.ID}:{n}"}


class WallEscapeRung:
    """Competing floor wall-escape skills: GPU Dojo roll_to_clear, side shove, head scoot, ball shove, wall kick."""

    IDS = ("dojo_roll_clear", "wall_escape_side", "wall_escape_head", "wall_escape_ball", "wall_escape_kick")

    def __init__(self, robot, lib):
        self.robot = robot
        self.lib = lib
        self.t = 0.0
        self.ticks = 0
        self.q0 = None
        self.active = None
        self.side_dir = -1
        self.seq = 0
        self.supine_ready = lib["supine_ready"]
        self.dojo = _load_dojo_clear(Path(__file__).with_name("dojo_roll_clear.json"), robot)
        p_side, self.d_side = lib["fast_side_shove"]
        self.p_side_r = p_side
        self.p_side_l = [robot.mirror_pose(p) for p in p_side]

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.IDS:
            if active_id != self.active:
                self.active = active_id
                self.seq += 1
                self.t = 0.0
                self.ticks = 0
                self.q0 = list(state["motors"]["q"]) if active_id == "dojo_roll_clear" else list(q_cmd)
                self.side_dir = 1 if state["derived"]["open_left"] >= 0.0 else -1
            else:
                self.t += DT
                self.ticks += 1
        else:
            self.active = None
            self.t = 0.0
            self.ticks = 0
            self.q0 = None

    def _eval_dojo(self, state):
        is_act = (self.active == "dojo_roll_clear")
        dir_s = self.side_dir if is_act else (1 if state["derived"]["open_left"] >= 0.0 else -1)
        p1, p2 = self.dojo["left"] if dir_s > 0 else self.dojo["right"]
        d1, d2 = self.dojo["d"]
        cyc_len = d1 + d2 + 220
        q0 = self.q0 if (is_act and self.q0 is not None) else state["motors"]["q"]
        tk = (self.ticks % cyc_len) + 1 if is_act else 1
        if is_act and self.ticks > 0 and (self.ticks % cyc_len) == 0:
            self.q0 = list(state["motors"]["q"])
            q0 = self.q0
        if tk <= d1:
            q = smoothstep_q(q0, p1, tk, d1)
        elif tk <= d1 + d2:
            q = smoothstep_q(p1, p2, tk - d1, d2)
        else:
            q = smoothstep_q(p2, self.supine_ready, tk - d1 - d2, 220)
        return q, self.robot.kp_roll, self.robot.kd_roll

    def propose(self, state, q_cmd):
        d = state["derived"]
        if d["z"] >= 0.35 or d["squat_ready"] or (d["z"] >= 0.28 and d["upright"] >= 0.58 and d["min_fn"] >= 35.0 and d["sum_fn"] >= 120.0):
            return {}
        mm = d["min_m"]
        foot_wedged = d["foot_clear"] < 0.30
        if mm >= 0.78 and not foot_wedged:
            return {}

        q_base = self.q0 if self.q0 is not None else q_cmd
        kp, kd = self.robot.kp_kf, self.robot.kd_kf
        aid = lambda bid: f"{bid}:{self.seq + (0 if self.active == bid else 1)}"
        out = {}

        if self.dojo and (mm < 0.55 or foot_wedged or (self.active == "dojo_roll_clear" and mm < 0.68)):
            qd, kpd, kdd = self._eval_dojo(state)
            exp_d = {"spatial.min_m": {">=": 0.65}}
            if foot_wedged:
                exp_d["derived.foot_clear"] = {">=": 0.40}
            out["dojo_roll_clear"] = {
                "act": {"q": qd, "kp": kpd, "kd": kdd},
                "expect": exp_d,
                "within": 1650,
                "maintain": False,
                "want": 0.88,
                "channel": "rung",
                "skill": "dojo_roll_clear",
                "attempt_id": aid("dojo_roll_clear"),
            }

        if (self.active == "wall_escape_side" and mm < 0.62) or (
            d["xfz"] >= -0.20 and mm < (0.36 if d["xfz"] >= 0.80 else 0.48) and abs(d["open_left"]) >= 0.40
        ):
            dir_s = self.side_dir if self.active == "wall_escape_side" else (1 if d["open_left"] > 0.0 else -1)
            poses = self.p_side_l if dir_s > 0 else self.p_side_r
            q = cyclic_poses(q_base, poses, self.d_side, self.t if self.active == "wall_escape_side" else 0.0)
            out["wall_escape_side"] = {
                "act": {"q": q, "kp": kp, "kd": kd},
                "expect": {"spatial.min_m": {">=": 0.65}},
                "within": 1200,
                "maintain": False,
                "want": 0.84,
                "channel": "rung",
                "skill": "wall_escape_side",
                "attempt_id": aid("wall_escape_side"),
            }

        head_thresh = 0.15 if self.active == "wall_escape_head" else -0.45
        if d["xfz"] >= 0.65 and mm < 0.78 and d["open_head"] < head_thresh:
            poses, durs = self.lib["heel_scoot"]
            q = cyclic_poses(q_base, poses, durs, self.t if self.active == "wall_escape_head" else 0.0)
            out["wall_escape_head"] = {
                "act": {"q": q, "kp": kp, "kd": kd},
                "expect": {"derived.open_head": {">=": 0.15}},
                "within": 3000,
                "maintain": False,
                "want": 0.82,
                "channel": "rung",
                "skill": "wall_escape_head",
                "attempt_id": aid("wall_escape_head"),
            }

        if (self.active == "wall_escape_ball" and (mm < 0.62 or d["foot_clear"] < 0.43)) or mm < 0.46 or foot_wedged:
            poses, durs = self.lib["ball_shove"]
            q = cyclic_poses(q_base, poses, durs, self.t if self.active == "wall_escape_ball" else 0.0)
            exp = {"spatial.min_m": {">=": 0.62}}
            if foot_wedged or d["foot_clear"] < 0.43:
                exp["derived.foot_clear"] = {">=": 0.45}
            out["wall_escape_ball"] = {
                "act": {"q": q, "kp": kp, "kd": kd},
                "expect": exp,
                "within": 2000,
                "maintain": False,
                "want": 0.80,
                "channel": "rung",
                "skill": "wall_escape_ball",
                "attempt_id": aid("wall_escape_ball"),
            }

        if d["xfz"] >= 0.65 and ((mm < 0.34 and abs(d["open_left"]) < 0.55) or d["foot_clear"] < 0.30):
            poses, durs = self.lib["wall_kick"]
            q = cyclic_poses(q_base, poses, durs, self.t if self.active == "wall_escape_kick" else 0.0)
            exp_k = {"derived.foot_clear": {">=": 0.47}} if d["foot_clear"] < 0.30 else {"spatial.min_m": {"delta_ge": 0.08}}
            out["wall_escape_kick"] = {
                "act": {"q": q, "kp": kp, "kd": kd},
                "expect": exp_k,
                "within": 1600,
                "maintain": False,
                "want": 0.83 if d["foot_clear"] < 0.30 else 0.68,
                "channel": "rung",
                "skill": "wall_escape_kick",
                "attempt_id": aid("wall_escape_kick"),
            }

        return out
