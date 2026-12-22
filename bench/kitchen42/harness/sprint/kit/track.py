from collections import deque
import math
import xml.etree.ElementTree as ET

import numpy as np
import robosuite
import world
from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
from robosuite.models.arenas import EmptyArena
from robosuite.models.tasks import ManipulationTask
from robosuite.utils.mjcf_utils import new_geom

TASK = "Sprint10m"
START_X, FINISH_X, LANE_Y = 2.0, 12.0, 1.5
RUNUP_M, ARM_SPEED, ARM_S = 2.5, 0.30, 0.5
STOP_SPEED, STOP_S, STOP_LIMIT_S = 0.30, 1.0, 10.0
RUN_LIMIT_S, OVERSPEED_TICKS_OK = 90.0, 5
JOINT_SPEED = (
    ("hip_pitch", 32.0), ("hip_roll", 20.0), ("hip_yaw", 32.0), ("knee", 20.0), ("ankle", 30.0),
    ("waist_yaw", 32.0), ("waist", 30.0), ("wrist_roll", 37.0), ("wrist", 22.0), ("shoulder", 37.0), ("elbow", 37.0),
)
LANG = "Sprint 10 m from x=2 to x=12 inside the lane, stop standing, walk back and beat your best time."


class Sprint10m(ManipulationEnv):
    def __init__(self, *args, layout_ids=None, style_ids=None, generative_textures=None, obj_registries=None, **kwargs):
        super().__init__(*args, **kwargs)

    def _load_model(self):
        super()._load_model()
        self.robots[0].robot_model.set_base_xpos([0.0, 0.0, 0.793])
        arena = EmptyArena()
        body = arena.worldbody
        for geom in list(body.findall("geom")):
            body.remove(geom)
        body.append(new_geom("floor_room_track", "box", [60, 60, 0.02], pos=[0, 0, -0.02], material="floorplane",
                             group=0, friction=[1, 0.005, 0.0001], condim=3))
        def paint(name, size, pos, rgba):
            body.append(new_geom(f"floor_room_{name}", "box", size, pos=pos, rgba=rgba, group=1, contype=0, conaffinity=0))
        paint("surface", [60, 60, 0.0005], [0, 0, 0.0], [0.45, 0.47, 0.5, 1])
        paint("lane", [(FINISH_X - START_X) / 2, LANE_Y, 0.001], [(START_X + FINISH_X) / 2, 0, 0.0], [0.7, 0.25, 0.18, 1])
        paint("start", [0.04, LANE_Y, 0.0015], [START_X, 0, 0.0], [1, 1, 1, 1])
        paint("finish", [0.04, LANE_Y, 0.0015], [FINISH_X, 0, 0.0], [0.1, 1, 0.2, 1])
        for side in (-1, 1):
            paint(f"edge{side}", [8, 0.03, 0.0015], [(START_X + FINISH_X) / 2, side * LANE_Y, 0.0], [1, 1, 1, 1])
        self.model = ManipulationTask(mujoco_arena=arena, mujoco_robots=[r.robot_model for r in self.robots], mujoco_objects=[])
        option = self.model.root.find("option")
        flag = option.find("flag")
        if flag is None:
            flag = ET.SubElement(option, "flag")
        flag.set("multiccd", "enable")

    def reward(self, action=None):
        return 0.0

    def _check_success(self):
        return False

    def get_ep_meta(self):
        return {"lang": LANG}


class Referee:
    def __init__(self, joint_names):
        limits = []
        for name in joint_names:
            limits.append(next((v for key, v in JOINT_SPEED if key in name and "hand" not in name), math.inf))
        self.limits = np.array(limits)
        self.phase, self.hold, self.ticks, self.current = "approach", 0, 0, None
        self.runs, self.attempts, self.aborts = [], 0, {}
        self.best_s, self.best_raw_s, self.top_speed = None, None, 0.0
        self.trail = deque(maxlen=max(2, round(0.5 / world.DT)))

    def abort(self, reason):
        self.aborts[reason] = self.aborts.get(reason, 0) + 1
        self.phase, self.hold, self.current = "approach", 0, None

    def finish(self, clean, why):
        run = self.current
        run["clean"], run["stop"] = bool(clean), why
        run["in_spec"] = run["overspeed_ticks"] <= OVERSPEED_TICKS_OK
        run["official"] = run["clean"] and run["in_spec"]
        self.runs.append(run)
        self.best_raw_s = min(self.best_raw_s or math.inf, run["time_s"])
        if run["official"]:
            self.best_s = min(self.best_s or math.inf, run["time_s"])
        self.phase, self.hold, self.current = "return", 0, None

    def update(self, state, dq, tau):
        body = state["body"]
        x, y, z = body["pelvis_pos"]
        vx, vy, _ = body["pelvis_vel"]
        speed = math.hypot(vx, vy)
        up = z > 0.55 and body["upright"] > 0.7
        if body["valid"]:
            self.trail.append((x, y))
        else:
            self.trail.clear()
        mean = 0.0
        if len(self.trail) == self.trail.maxlen:
            a, b = self.trail[0], self.trail[-1]
            mean = math.hypot(b[0] - a[0], b[1] - a[1]) / ((len(self.trail) - 1) * world.DT)
        ratio = np.where((dq * tau > 0), np.abs(dq) / self.limits, 0.0)
        if self.phase in ("running", "stopping"):
            run = self.current
            run["overspeed_ticks"] += int(np.max(ratio) > 1.0)
            run["peak_joint_ratio"] = round(max(run["peak_joint_ratio"], float(np.max(ratio))), 3)
            run["min_upright"] = round(min(run["min_upright"], body["upright"]), 3)
            run["max_abs_y"] = round(max(run["max_abs_y"], abs(y)), 3)
        if self.phase in ("approach", "return"):
            if self.phase == "return" and x <= START_X:
                self.phase = "approach"
            if self.phase == "approach":
                still = body["valid"] and up and START_X - RUNUP_M <= x <= START_X and abs(y) <= 1.3 and speed < ARM_SPEED
                self.hold = self.hold + 1 if still else 0
                if self.hold >= ARM_S / world.DT:
                    self.phase, self.hold = "armed", 0
        elif self.phase == "armed":
            if not body["valid"] or not up or abs(y) > LANE_Y or x < START_X - RUNUP_M - 1.0:
                self.phase, self.hold = "approach", 0
            elif x >= START_X:
                self.attempts += 1
                self.phase, self.ticks = "running", 0
                self.current = dict(run=self.attempts, tick=state["tick"], time_s=None, avg_mps=0.0, peak_mps=0.0,
                                    overspeed_ticks=0, peak_joint_ratio=0.0, min_upright=1.0, max_abs_y=0.0, stop_m=0.0)
        elif self.phase == "running":
            self.ticks += 1
            self.current["peak_mps"] = round(max(self.current["peak_mps"], mean), 3)
            if not body["valid"]:
                self.abort("invalid_physics")
            elif not up:
                self.abort("fell")
            elif abs(y) > LANE_Y or x < START_X - 1.0:
                self.abort("left_lane")
            elif self.ticks * world.DT > RUN_LIMIT_S:
                self.abort("timeout")
            elif x >= FINISH_X:
                t = self.ticks * world.DT
                self.current.update(time_s=round(t, 3), avg_mps=round((FINISH_X - START_X) / t, 3))
                self.top_speed = max(self.top_speed, self.current["peak_mps"])
                self.phase, self.ticks, self.hold = "stopping", 0, 0
        elif self.phase == "stopping":
            self.ticks += 1
            self.current["stop_m"] = round(max(self.current["stop_m"], x - FINISH_X), 2)
            self.hold = self.hold + 1 if speed < STOP_SPEED else 0
            if not body["valid"]:
                self.finish(False, "invalid_physics")
            elif not up:
                self.finish(False, "fell")
            elif self.hold >= STOP_S / world.DT:
                self.finish(True, "standing")
            elif self.ticks * world.DT > STOP_LIMIT_S:
                self.finish(False, "did_not_stop")
        return {
            "state": self.phase, "start_x": START_X, "finish_x": FINISH_X, "lane_y": LANE_Y,
            "time_s": round(self.ticks * world.DT, 3) if self.phase == "running" else 0.0,
            "speed_mps": round(mean, 3), "best_s": self.best_s, "best_raw_s": self.best_raw_s,
            "attempts": self.attempts, "finished": len(self.runs), "official": sum(r["official"] for r in self.runs),
            "aborts": dict(self.aborts), "last": self.runs[-1] if self.runs else None,
        }


_step, _summary = world.RoboCasaG1World.step, world.RoboCasaG1World.summary


def step(self):
    state = _step(self)
    if self.tasks[self.task_idx] == TASK:
        if not hasattr(self, "referee"):
            self.referee = Referee(self.mmap["joint_names"])
        data = self.env.sim.data._data
        state["task"]["sprint"] = self.referee.update(
            state, data.qvel[self.mmap["qvel_adr"]], data.actuator_force[self.mmap["actuator_ids"]])
    return state


def summary(self):
    out = _summary(self)
    ref = getattr(self, "referee", None)
    if ref:
        out["sprint"] = dict(best_s=ref.best_s, best_raw_s=ref.best_raw_s, top_speed_mps=ref.top_speed, state=ref.phase,
                             attempts=ref.attempts, aborts=dict(ref.aborts), runs=ref.runs)
    return out


world.RoboCasaG1World.step = step
world.RoboCasaG1World.summary = summary
