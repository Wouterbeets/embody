import math
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from world import HZ, LiveHumanoid
from model import JOINT_NAMES, quat_to_euler

TICKS = 5
S_DIM = 35
A_DIM = 12
STAND_Z = 0.80
STAND_TILT = 0.35


def canon(o):
    if "q" in o:
        return o
    if o.get("fw", "").startswith("2"):
        b, j = o["base"], o["joints"]
        return {"t": o["seq"], "x": b["pos"][0], "y": b["pos"][1], "z": b["pos"][2],
                "vx": b["vel"][0], "vy": b["vel"][1], "vz": b["vel"][2],
                "roll": b["rpy"][0], "pitch": b["rpy"][1], "yaw": b["rpy"][2],
                "wx": b["gyro"][0], "wy": b["gyro"][1], "wz": b["gyro"][2],
                "q": j["pos"], "dq": j["vel"], "contact": [o["feet"]["L"], o["feet"]["R"]],
                "goal": o["nav"]["goal"], "status": o["state"], "schema": 2}
    r = math.pi / 180.0
    imu, od, j = o["imu"], o["odom"], o["joints"]
    return {"t": o["seq"], "x": od["x_m"], "y": od["y_m"], "z": od["z_m"],
            "vx": od["v_mps"][0], "vy": od["v_mps"][1], "vz": od["v_mps"][2],
            "roll": imu["roll_deg"] * r, "pitch": imu["pitch_deg"] * r, "yaw": imu["yaw_deg"] * r,
            "wx": imu["gyro_dps"][0] * r, "wy": imu["gyro_dps"][1] * r, "wz": imu["gyro_dps"][2] * r,
            "q": [j[n]["pos_deg"] * r for n in JOINT_NAMES], "dq": [j[n]["vel_dps"] * r for n in JOINT_NAMES],
            "contact": [int(o["feet"]["left"]), int(o["feet"]["right"])], "goal": o["nav"]["waypoint"],
            "status": o["state"].lower(), "schema": 3}


def vec(o):
    o = canon(o)
    v = np.empty(S_DIM, np.float32)
    v[0] = (o["z"] - 0.85) / 0.1
    v[1] = o["roll"] / 0.2
    v[2] = o["pitch"] / 0.2
    v[3] = o["vx"] / 0.5
    v[4] = o["vy"] / 0.5
    v[5] = o["vz"] / 0.5
    v[6] = o["wx"] / 2.0
    v[7] = o["wy"] / 2.0
    v[8] = o["wz"] / 2.0
    v[9:21] = np.asarray(o["q"], np.float32) / 0.5
    v[21:33] = np.asarray(o["dq"], np.float32) / 5.0
    v[33] = 2.0 * o["contact"][0] - 1.0
    v[34] = 2.0 * o["contact"][1] - 1.0
    return v


def drive(o):
    if o.get("status") != "ok":
        return 0.0
    c = (max(0.0, 0.86 - o["z"]) / 0.08) ** 2
    c += (o["roll"] ** 2 + o["pitch"] ** 2) / 0.15 ** 2
    c += 0.05 * (o["wx"] ** 2 + o["wy"] ** 2)
    c += 0.5 * (2 - o["contact"][0] - o["contact"][1]) / 2.0
    return math.exp(-0.5 * c)


class Scorer:
    def __init__(self, w):
        m = w.model
        self.w = w
        self.floor = w.floor_id
        self.feet = {w.l_foot, w.r_foot}
        self.ticks = 0
        self.stand_ticks = 0
        self.upright_ticks = 0
        self.nonfoot_ticks = 0
        self.run = 0
        self.best_run = 0
        self.first_break = None
        self.ngeom = m.ngeom

    def tick(self):
        d = self.w.data
        self.ticks += 1
        n = d.ncon
        nonfoot = 0
        foot = 0
        if n:
            g1 = d.contact.geom1[:n]
            g2 = d.contact.geom2[:n]
            for a, b in zip(g1.tolist(), g2.tolist()):
                other = b if a == self.floor else a if b == self.floor else -1
                if other < 0:
                    continue
                if other in self.feet:
                    foot += 1
                else:
                    nonfoot += 1
        qp = d.qpos
        roll, pitch, _ = quat_to_euler(float(qp[3]), float(qp[4]), float(qp[5]), float(qp[6]))
        up = self.w.down_until < 0 and float(qp[2]) > STAND_Z and abs(roll) < STAND_TILT and abs(pitch) < STAND_TILT
        if up:
            self.upright_ticks += 1
            if nonfoot:
                self.nonfoot_ticks += 1
        ok = up and foot > 0 and nonfoot == 0
        if ok:
            self.stand_ticks += 1
            self.run += 1
            self.best_run = max(self.best_run, self.run)
        else:
            if self.first_break is None:
                self.first_break = self.ticks
            self.run = 0

    def summary(self):
        return {
            "sim_s": self.ticks / HZ,
            "feet_only_stand_s": self.stand_ticks / HZ,
            "longest_feet_only_s": self.best_run / HZ,
            "first_break_s": (self.first_break if self.first_break is not None else self.ticks) / HZ,
            "upright_s": self.upright_ticks / HZ,
            "upright_nonfoot_contact_ticks": self.nonfoot_ticks,
        }


class Body:
    def __init__(self, seed, total_s, reset_s=0.5, fault_gap_s=240.0):
        self.w = LiveHumanoid(seed, total_s, fault_gap_s=fault_gap_s, reset_s=reset_s, watchdog_ms=100.0)
        self.score = Scorer(self.w)
        self.nan_events = 0

    @property
    def t(self):
        return self.w.t

    def done(self):
        return self.w.t >= self.w.total

    def obs(self):
        return canon(self.w.obs())

    def step(self, u, ticks=TICKS):
        falls0 = self.w.stats["falls"]
        u = [float(x) for x in u]
        for _ in range(ticks):
            if self.w.t >= self.w.total:
                break
            now = self.w.t / HZ
            self.w.command(u, now)
            self.w.tick(now, True)
            if not np.all(np.isfinite(self.w.data.qpos)):
                self.nan_events += 1
            self.score.tick()
        return canon(self.w.obs()), self.w.stats["falls"] > falls0

    def wait_up(self):
        while not self.done() and self.w.down_until >= 0:
            now = self.w.t / HZ
            self.w.tick(now, True)
            self.score.tick()
        return canon(self.w.obs())

    def summary(self):
        s = self.score.summary()
        s["falls"] = self.w.stats["falls"]
        s["nan_events"] = self.nan_events
        s["bad_cmds"] = self.w.stats["bad_cmds"]
        return s
