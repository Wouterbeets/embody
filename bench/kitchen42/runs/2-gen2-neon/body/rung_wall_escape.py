"""Layer 1 multi-strategy wall/corner/drawer escape rung composing prim_interp (500 Hz).

Emits competing strategies with falsifiable clearance/orientation expectations so
embody.Loop automatically falls back when one escape strategy stalls against a wall
or hooks a foot on a drawer/counter.
"""
from prim_interp import cyclic_poses
from prim_spec import DT


class WallEscapeRung:
    """Competing floor wall-escape skills: side shove, head scoot, ball shove, wall kick."""

    IDS = ("wall_escape_side", "wall_escape_head", "wall_escape_ball", "wall_escape_kick")

    def __init__(self, robot, lib):
        self.robot = robot
        self.lib = lib
        self.t = 0.0
        self.q0 = None
        self.active = None
        self.side_dir = -1
        self.seq = 0
        p_side, self.d_side = lib["fast_side_shove"]
        self.p_side_r = p_side
        self.p_side_l = [robot.mirror_pose(p) for p in p_side]

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.IDS:
            if active_id != self.active:
                self.active = active_id
                self.seq += 1
                self.t = 0.0
                self.q0 = list(q_cmd)
                self.side_dir = 1 if state["derived"]["open_left"] > 0.0 else -1
            else:
                self.t += DT
        else:
            self.active = None
            self.t = 0.0
            self.q0 = None

    def propose(self, state, q_cmd):
        d = state["derived"]
        if d["z"] >= 0.35 or d["squat_ready"] or (d["z"] >= 0.28 and d["upright"] >= 0.58 and d["sum_fn"] >= 100.0):
            return {}
        mm = d["min_m"]
        foot_wedged = d["max_foot_y"] > -0.95 or d["min_foot_x"] < 0.30 or d["min_foot_y"] < -2.80
        if mm >= 0.78 and not foot_wedged:
            return {}

        q_base = self.q0 if self.q0 is not None else q_cmd
        kp, kd = self.robot.kp_kf, self.robot.kd_kf
        aid = lambda bid: f"{bid}:{self.seq + (0 if self.active == bid else 1)}"
        out = {}

        if (self.active == "wall_escape_side" and mm < 0.68) or (
            d["xfz"] >= -0.20 and mm < 0.48 and abs(d["open_left"]) >= 0.40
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

        if (self.active == "wall_escape_ball" and (mm < 0.62 or d["max_foot_y"] > -1.08)) or mm < 0.46 or foot_wedged:
            poses, durs = self.lib["ball_shove"]
            q = cyclic_poses(q_base, poses, durs, self.t if self.active == "wall_escape_ball" else 0.0)
            exp = {"spatial.min_m": {">=": 0.62}}
            if foot_wedged or d["max_foot_y"] > -1.08:
                exp["derived.max_foot_y"] = {"<=": -1.10}
                exp["derived.min_foot_x"] = {">=": 0.35}
                exp["derived.min_foot_y"] = {">=": -2.50}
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

        if d["xfz"] >= 0.65 and ((mm < 0.34 and abs(d["open_left"]) < 0.55) or d["max_foot_y"] > -0.95):
            poses, durs = self.lib["wall_kick"]
            q = cyclic_poses(q_base, poses, durs, self.t if self.active == "wall_escape_kick" else 0.0)
            exp_k = {"derived.max_foot_y": {"<=": -1.12}} if d["max_foot_y"] > -0.95 else {"spatial.min_m": {"delta_ge": 0.08}}
            out["wall_escape_kick"] = {
                "act": {"q": q, "kp": kp, "kd": kd},
                "expect": exp_k,
                "within": 1600,
                "maintain": False,
                "want": 0.83 if d["max_foot_y"] > -0.95 else 0.68,
                "channel": "rung",
                "skill": "wall_escape_kick",
                "attempt_id": aid("wall_escape_kick"),
            }

        return out
