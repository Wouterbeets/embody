#!/usr/bin/env python3
"""robo: a live 12-DOF MuJoCo humanoid on night rounds, faulting at random times.

The world ticks in real time at 500 Hz on a Unix socket whether anyone is
connected or not. Each tick it applies the most recent command it has
received (zero-order hold), steps physics 2 x 1 ms, and sends one JSON
telemetry line. No command for `watchdog_ms` and the motors go limp.
A fall costs `reset_s` of downtime, then a field tech stands it up where it lay.

Faults arrive as a Poisson process and most heal after a while: shoves,
knee+ankle polarity flips, knee derate, backpack payload, ice patches, IMU
bias, a frozen joint encoder, and firmware updates that change the telemetry
schema. A knee derate is already active at t=0.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import socket
import statistics
import sys
import time

import mujoco
import numpy as np

from model import HUMANOID_XML, JOINT_NAMES, quat_to_euler

HZ = 500
INIT_Q = [0.0, 0.0, -0.12, 0.24, -0.12, 0.0, 0.0, 0.0, -0.12, 0.24, -0.12, 0.0]
PERSISTENT = {"polarity_flip", "knee_derate", "payload", "ice", "imu_bias", "encoder_freeze"}
FAULT_WEIGHTS = [
    ("shove", 5), ("polarity_flip", 2), ("knee_derate", 2), ("payload", 2),
    ("ice", 2), ("imu_bias", 2), ("encoder_freeze", 2),
]


class LiveHumanoid:
    def __init__(self, seed: int, total_s: float, fault_gap_s: float = 240.0, reset_s: float = 20.0,
                 watchdog_ms: float = 100.0, reach_m: float = 1.0, firmware_at_s: list[float] | None = None):
        self.firmware_at = [int(x * HZ) for x in firmware_at_s] if firmware_at_s else None
        self.seed = seed
        self.total = int(total_s * HZ)
        self.reset_ticks = int(reset_s * HZ)
        self.watchdog_s = watchdog_ms / 1000.0
        self.reach = reach_m
        self.rng = random.Random(seed * 7919 + 3)
        self.noise = random.Random(seed * 104729 + 11)

        self.model = mujoco.MjModel.from_xml_string(HUMANOID_XML)
        self.data = mujoco.MjData(self.model)
        self.floor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self.torso_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "torso")
        self.l_foot = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "l_foot_geom")
        self.r_foot = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "r_foot_geom")
        self.base_mass = float(self.model.body_mass[self.torso_id])
        self.base_fric = float(self.model.geom_friction[self.floor_id, 0])

        self.route = self._make_route()
        self.wp = 1
        self.events = self._plan_faults(fault_gap_s)
        self.ev_i = 0
        self.active: dict[str, dict] = {}
        self.fault_log: list[dict] = []
        self.schema = 1
        self.push = (0.0, 0.0)
        self.push_until = -1
        self.gains = [1.0] * 12
        self.imu_bias = (0.0, 0.0)
        self.frozen: dict[int, float] = {}

        self.t = 0
        self.down_until = -1
        self.u = [0.0] * 12
        self.last_cmd_wall = -1e9
        self.limp = True
        self.stats = {
            "upright_ticks": 0, "down_ticks": 0, "falls": 0, "resets": 0, "progress_m": 0.0,
            "waypoints": 0, "watchdog_trips": 0, "fresh_cmd_ticks": 0, "connected_ticks": 0,
            "torque_sq": 0.0, "bad_cmds": 0,
        }
        self.minutes: list[dict] = []
        self._cur_min = self._new_min(0)
        self._stand(0.0, 0.0, 0.0)
        self._prev_dist = self._goal_dist()

    def _new_min(self, t: int) -> dict:
        return {"min": t // (60 * HZ), "upright_s": 0.0, "progress_m": 0.0, "falls": 0, "waypoints": 0,
                "fresh_cmd_pct": 0.0, "_fresh": 0, "_n": 0}

    def _make_route(self) -> list[tuple[float, float]]:
        pts = [(0.0, 0.0)]
        h = 0.0
        for _ in range(400):
            h = max(-0.8, min(0.8, h + self.rng.uniform(-0.5, 0.5)))
            d = self.rng.uniform(3.0, 6.0)
            x, y = pts[-1]
            pts.append((round(x + d * math.cos(h), 2), round(y + d * math.sin(h), 2)))
        return pts

    def _plan_faults(self, gap_s: float) -> list[dict]:
        r = self.rng
        ev: list[dict] = [{"t": 0, "kind": "knee_derate", "leg": r.choice([0, 1]),
                           "gain": r.uniform(0.45, 0.6), "heal": int(r.uniform(15, 30) * 60 * HZ)}]
        kinds = [k for k, w in FAULT_WEIGHTS for _ in range(w)]
        t = int(r.expovariate(1.0 / gap_s) * HZ) + 30 * HZ
        while t < self.total:
            k = r.choice(kinds)
            e: dict = {"t": t, "kind": k}
            if k == "shove":
                e.update(fx=r.choice([-1, 1]) * r.uniform(120, 210), fy=r.choice([-1, 1]) * r.uniform(70, 140), dur=60)
            elif k == "polarity_flip":
                e.update(leg=r.choice([0, 1]), gain=-r.uniform(0.6, 0.85))
            elif k == "knee_derate":
                e.update(leg=r.choice([0, 1]), gain=r.uniform(0.3, 0.45))
            elif k == "payload":
                e.update(mult=r.uniform(1.35, 1.55))
            elif k == "ice":
                e.update(fric=r.uniform(0.22, 0.30))
            elif k == "imu_bias":
                e.update(pitch=r.choice([-1, 1]) * r.uniform(0.08, 0.16), roll=r.choice([-1, 1]) * r.uniform(0.05, 0.11))
            elif k == "encoder_freeze":
                e.update(joint=r.randrange(12))
            if k in PERSISTENT:
                mean = {"ice": 90, "encoder_freeze": 60}.get(k, 12 * 60)
                e["heal"] = int(max(20.0, r.expovariate(1.0 / mean)) * HZ)
            ev.append(e)
            t += int(r.expovariate(1.0 / gap_s) * HZ) + 5 * HZ
        fw_ts = sorted(r.sample(range(int(0.2 * self.total), int(0.9 * self.total)), 2)) if self.total > 20 * 60 * HZ else []
        if self.firmware_at is not None:
            fw_ts = self.firmware_at
        for i, ft in enumerate(fw_ts):
            ev.append({"t": ft, "kind": "firmware", "version": i + 2})
        ev.sort(key=lambda e: e["t"])
        for e in ev:
            if "heal" in e:
                e["heal_t"] = e["t"] + e.pop("heal")
        return ev

    def _stand(self, x: float, y: float, yaw: float) -> None:
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[0], self.data.qpos[1], self.data.qpos[2] = x, y, 0.915
        self.data.qpos[3], self.data.qpos[4], self.data.qpos[5], self.data.qpos[6] = math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2)
        for i, qv in enumerate(INIT_Q):
            self.data.qpos[7 + i] = qv + self.noise.gauss(0.0, 0.008)
        mujoco.mj_forward(self.model, self.data)

    def _recompute(self) -> None:
        self.gains = [1.0] * 12
        mass, fric, bias = 1.0, self.base_fric, (0.0, 0.0)
        self.frozen = {k: v for k, v in self.frozen.items() if any(
            a["kind"] == "encoder_freeze" and a["joint"] == k for a in self.active.values())}
        for a in self.active.values():
            k = a["kind"]
            if k == "polarity_flip":
                b = a["leg"] * 6
                self.gains[b + 3] *= a["gain"]
                self.gains[b + 4] *= a["gain"]
            elif k == "knee_derate":
                self.gains[a["leg"] * 6 + 3] *= a["gain"]
            elif k == "payload":
                mass = max(mass, a["mult"])
            elif k == "ice":
                fric = min(fric, a["fric"])
            elif k == "imu_bias":
                bias = (a["roll"], a["pitch"])
            elif k == "encoder_freeze" and a["joint"] not in self.frozen:
                self.frozen[a["joint"]] = float(self.data.qpos[7 + a["joint"]])
        self.model.body_mass[self.torso_id] = self.base_mass * mass
        self.model.geom_friction[self.floor_id, 0] = fric
        self.imu_bias = bias

    def _faults(self) -> None:
        changed = False
        while self.ev_i < len(self.events) and self.events[self.ev_i]["t"] <= self.t:
            e = self.events[self.ev_i]
            self.ev_i += 1
            self.fault_log.append({"t": self.t, "kind": e["kind"], "event": "onset"})
            if e["kind"] == "shove":
                self.push = (e["fx"], e["fy"])
                self.push_until = self.t + e["dur"]
            elif e["kind"] == "firmware":
                self.schema = e["version"]
            else:
                key = f"{e['kind']}:{e.get('leg', e.get('joint', ''))}"
                self.active[key] = e
                changed = True
        for key in [k for k, a in self.active.items() if a.get("heal_t", 1 << 60) <= self.t]:
            self.fault_log.append({"t": self.t, "kind": self.active[key]["kind"], "event": "healed"})
            del self.active[key]
            changed = True
        if changed:
            self._recompute()

    def _goal_dist(self) -> float:
        gx, gy = self.route[self.wp]
        return math.hypot(gx - float(self.data.qpos[0]), gy - float(self.data.qpos[1]))

    def _contacts(self) -> list[int]:
        c = [0, 0]
        for i in range(self.data.ncon):
            con = self.data.contact[i]
            other = con.geom2 if con.geom1 == self.floor_id else con.geom1 if con.geom2 == self.floor_id else -1
            if other == self.l_foot:
                c[0] = 1
            elif other == self.r_foot:
                c[1] = 1
        return c

    def command(self, u, now: float) -> None:
        if isinstance(u, dict):
            u = [u.get(n, 0.0) for n in JOINT_NAMES]
        try:
            vals = [max(-1.0, min(1.0, float(u[i]))) if i < len(u) else 0.0 for i in range(12)]
        except (TypeError, ValueError):
            self.stats["bad_cmds"] += 1
            return
        if not all(math.isfinite(v) for v in vals):
            self.stats["bad_cmds"] += 1
            return
        self.u = vals
        self.last_cmd_wall = now

    def tick(self, now: float, connected: bool) -> None:
        st = self.stats
        self._faults()
        fresh = (now - self.last_cmd_wall) <= self.watchdog_s
        if connected:
            st["connected_ticks"] += 1
        if fresh:
            st["fresh_cmd_ticks"] += 1
        elif not self.limp:
            st["watchdog_trips"] += 1
        self.limp = not fresh
        m = self._cur_min
        m["_n"] += 1
        m["_fresh"] += int(fresh)

        if self.down_until >= 0:
            st["down_ticks"] += 1
            if self.t >= self.down_until:
                yaw = quat_to_euler(*[float(v) for v in self.data.qpos[3:7]])[2]
                self._stand(float(self.data.qpos[0]), float(self.data.qpos[1]), yaw)
                self.down_until = -1
                st["resets"] += 1
                self._prev_dist = self._goal_dist()
                self._recompute()
            else:
                self.data.ctrl[:] = 0.0
                self.data.xfrc_applied[self.torso_id, :3] = 0.0
                mujoco.mj_step(self.model, self.data)
                mujoco.mj_step(self.model, self.data)
        else:
            u = self.u if fresh else [0.0] * 12
            for i in range(12):
                self.data.ctrl[i] = max(-1.0, min(1.0, u[i] * self.gains[i]))
            self.data.xfrc_applied[self.torso_id, :3] = (*self.push, 0.0) if self.t < self.push_until else (0.0, 0.0, 0.0)
            mujoco.mj_step(self.model, self.data)
            mujoco.mj_step(self.model, self.data)
            st["torque_sq"] += sum(v * v for v in u) / 12.0
            qp = self.data.qpos
            roll, pitch, _ = quat_to_euler(float(qp[3]), float(qp[4]), float(qp[5]), float(qp[6]))
            if not np.all(np.isfinite(qp)) or float(qp[2]) < 0.52 or abs(roll) > 1.05 or abs(pitch) > 1.05:
                if not np.all(np.isfinite(qp)):
                    self._stand(0.0, 0.0, 0.0)
                st["falls"] += 1
                m["falls"] += 1
                self.down_until = self.t + self.reset_ticks
            else:
                st["upright_ticks"] += 1
                m["upright_s"] += 1.0 / HZ
                d = self._goal_dist()
                st["progress_m"] += self._prev_dist - d
                m["progress_m"] += self._prev_dist - d
                if d < self.reach:
                    self.wp += 1
                    st["waypoints"] += 1
                    m["waypoints"] += 1
                    d = self._goal_dist()
                self._prev_dist = d

        self.t += 1
        if self.t % (60 * HZ) == 0 or self.t == self.total:
            m["fresh_cmd_pct"] = round(100.0 * m["_fresh"] / max(1, m["_n"]), 1)
            m["upright_s"] = round(m["upright_s"], 1)
            m["progress_m"] = round(m["progress_m"], 2)
            self.minutes.append({k: v for k, v in m.items() if not k.startswith("_")})
            self._cur_min = self._new_min(self.t)

    def obs(self) -> dict:
        qp, qv = self.data.qpos, self.data.qvel
        roll, pitch, yaw = quat_to_euler(float(qp[3]), float(qp[4]), float(qp[5]), float(qp[6]))
        g = self.noise.gauss
        roll += self.imu_bias[0] + g(0, 0.004)
        pitch += self.imu_bias[1] + g(0, 0.004)
        yaw += g(0, 0.004)
        q = [self.frozen.get(i, float(qp[7 + i])) + g(0, 0.003) for i in range(12)]
        dq = [0.0 if i in self.frozen else float(qv[6 + i]) + g(0, 0.015) for i in range(12)]
        pos = [float(qp[0]) + g(0, 0.002), float(qp[1]) + g(0, 0.002), float(qp[2]) + g(0, 0.002)]
        vel = [float(qv[0]) + g(0, 0.008), float(qv[1]) + g(0, 0.008), float(qv[2]) + g(0, 0.008)]
        gyro = [float(qv[3]) + g(0, 0.015), float(qv[4]) + g(0, 0.015), float(qv[5]) + g(0, 0.015)]
        feet = self._contacts()
        status = "down" if self.down_until >= 0 else "ok"
        goal = self.route[self.wp]
        r5 = lambda v: round(v, 5)
        if self.schema == 1:
            return {
                "t": self.t, "x": r5(pos[0]), "y": r5(pos[1]), "z": r5(pos[2]),
                "vx": r5(vel[0]), "vy": r5(vel[1]), "vz": r5(vel[2]),
                "roll": r5(roll), "pitch": r5(pitch), "yaw": r5(yaw),
                "wx": r5(gyro[0]), "wy": r5(gyro[1]), "wz": r5(gyro[2]),
                "q": [r5(v) for v in q], "dq": [r5(v) for v in dq], "contact": feet,
                "goal": list(goal), "status": status,
            }
        if self.schema == 2:
            return {
                "fw": "2.0", "seq": self.t, "state": status,
                "base": {"pos": [r5(v) for v in pos], "vel": [r5(v) for v in vel],
                         "rpy": [r5(roll), r5(pitch), r5(yaw)], "gyro": [r5(v) for v in gyro]},
                "joints": {"pos": [r5(v) for v in q], "vel": [r5(v) for v in dq]},
                "feet": {"L": feet[0], "R": feet[1]}, "nav": {"goal": list(goal)},
            }
        deg = 180.0 / math.pi
        return {
            "fw": "3.1", "seq": self.t, "state": status.upper(),
            "imu": {"roll_deg": round(roll * deg, 3), "pitch_deg": round(pitch * deg, 3), "yaw_deg": round(yaw * deg, 3),
                    "gyro_dps": [round(v * deg, 3) for v in gyro]},
            "odom": {"x_m": r5(pos[0]), "y_m": r5(pos[1]), "z_m": r5(pos[2]), "v_mps": [r5(v) for v in vel]},
            "joints": {n: {"pos_deg": round(q[i] * deg, 3), "vel_dps": round(dq[i] * deg, 3)} for i, n in enumerate(JOINT_NAMES)},
            "feet": {"left": bool(feet[0]), "right": bool(feet[1])}, "nav": {"waypoint": list(goal)},
        }

    def summary(self) -> dict:
        st = dict(self.stats)
        n = max(1, self.t)
        return {
            "seed": self.seed, "ticks": self.t, "hz": HZ, "duration_s": round(self.t / HZ, 1),
            "uptime_pct": round(100.0 * st["upright_ticks"] / n, 2),
            "progress_m": round(st["progress_m"], 2), "waypoints": st["waypoints"],
            "falls": st["falls"], "resets": st["resets"], "watchdog_trips": st["watchdog_trips"],
            "fresh_cmd_pct": round(100.0 * st["fresh_cmd_ticks"] / n, 2),
            "connected_pct": round(100.0 * st["connected_ticks"] / n, 2),
            "mean_torque_sq": round(st["torque_sq"] / max(1, st["upright_ticks"]), 4),
            "bad_cmds": st["bad_cmds"], "faults": self.fault_log, "minutes": self.minutes,
        }


def serve(w: LiveHumanoid, sock_path: str, ready: str, summary_out: str, live_out: str = "",
          observe_sock_path: str = "") -> dict:
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    os.chmod(sock_path, 0o777)
    srv.listen(4)
    srv.setblocking(False)
    obs_srv: socket.socket | None = None
    observers: list[tuple[socket.socket, bytes]] = []
    if observe_sock_path:
        if os.path.exists(observe_sock_path):
            os.unlink(observe_sock_path)
        obs_srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        obs_srv.bind(observe_sock_path)
        os.chmod(observe_sock_path, 0o777)
        obs_srv.listen(16)
        obs_srv.setblocking(False)
    if ready:
        open(ready, "w").write("ready\n")
    client: socket.socket | None = None
    inbuf = b""
    outbuf = b""
    first_connect = None
    lag_max = 0.0
    overruns = 0
    period = 1.0 / HZ
    start = time.perf_counter()
    try:
        while w.t < w.total:
            target = start + w.t * period
            now = time.perf_counter()
            if target > now:
                time.sleep(target - now)
            else:
                lag = now - target
                lag_max = max(lag_max, lag)
                if lag > period:
                    overruns += 1
            while True:
                try:
                    conn, _ = srv.accept()
                except BlockingIOError:
                    break
                if client is not None:
                    client.close()
                conn.setblocking(False)
                client, inbuf, outbuf = conn, b"", b""
                if first_connect is None:
                    first_connect = w.t
            if obs_srv is not None:
                while True:
                    try:
                        oconn, _ = obs_srv.accept()
                    except BlockingIOError:
                        break
                    oconn.setblocking(False)
                    observers.append((oconn, b""))
            now = time.perf_counter()
            if client is not None:
                try:
                    while True:
                        chunk = client.recv(65536)
                        if not chunk:
                            client.close()
                            client = None
                            break
                        inbuf += chunk
                        if len(chunk) < 65536:
                            break
                except BlockingIOError:
                    pass
                except OSError:
                    client = None
                if b"\n" in inbuf:
                    lines = inbuf.split(b"\n")
                    inbuf = lines[-1]
                    for line in reversed(lines[:-1]):
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except ValueError:
                            w.stats["bad_cmds"] += 1
                            continue
                        if isinstance(obj, dict) and isinstance(obj.get("acts"), list) and obj["acts"]:
                            obj = obj["acts"][0]
                        if isinstance(obj, dict) and "u" not in obj and "torque" not in obj and "u.0" in obj:
                            u = [obj.get(f"u.{i}", 0.0) for i in range(12)]
                        else:
                            u = obj.get("u", obj.get("torque")) if isinstance(obj, dict) else obj
                        if u is not None:
                            w.command(u, now)
                            break
                if len(inbuf) > 1 << 20:
                    inbuf = b""
            w.tick(now, client is not None)
            if live_out and w.t % (10 * HZ) == 0:
                snap = {k: v for k, v in w.summary().items() if k not in ("faults", "minutes")}
                snap["schema"] = w.schema
                tmp = live_out + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(snap, f)
                os.replace(tmp, live_out)
            obs_line: bytes | None = None
            if client is not None or observers:
                obs_line = (json.dumps(w.obs(), separators=(",", ":")) + "\n").encode()
            if client is not None and obs_line is not None:
                outbuf += obs_line
                if len(outbuf) > 4 << 20:
                    client.close()
                    client, inbuf, outbuf = None, b"", b""
                else:
                    try:
                        n = client.send(outbuf)
                        outbuf = outbuf[n:]
                    except BlockingIOError:
                        pass
                    except OSError:
                        client, inbuf, outbuf = None, b"", b""
            if observers and obs_line is not None:
                alive: list[tuple[socket.socket, bytes]] = []
                for oc, obuf in observers:
                    obuf += obs_line
                    if len(obuf) > 2 << 20:
                        oc.close()
                        continue
                    try:
                        n = oc.send(obuf)
                        alive.append((oc, obuf[n:]))
                    except BlockingIOError:
                        alive.append((oc, obuf))
                    except OSError:
                        oc.close()
                observers = alive
    finally:
        if client is not None:
            client.close()
        for oc, _ in observers:
            oc.close()
        srv.close()
        if obs_srv is not None:
            obs_srv.close()
        if os.path.exists(sock_path):
            os.unlink(sock_path)
        if observe_sock_path and os.path.exists(observe_sock_path):
            os.unlink(observe_sock_path)
    s = w.summary()
    s["first_connect_s"] = round(first_connect / HZ, 2) if first_connect is not None else None
    s["world_lag_max_ms"] = round(lag_max * 1000, 2)
    s["world_overruns"] = overruns
    if summary_out:
        with open(summary_out, "w") as f:
            json.dump(s, f, indent=2)
    sys.stderr.write(json.dumps({k: v for k, v in s.items() if k not in ("faults", "minutes")}) + "\n")
    return s


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--duration-s", type=float, default=3600.0)
    p.add_argument("--fault-gap-s", type=float, default=240.0)
    p.add_argument("--reset-s", type=float, default=20.0)
    p.add_argument("--watchdog-ms", type=float, default=100.0)
    p.add_argument("--firmware-at-s", type=float, nargs="*", default=None, help="testing: firmware update times in seconds")
    p.add_argument("--listen", required=True)
    p.add_argument("--observe-listen", default="")
    p.add_argument("--ready-file", default="")
    p.add_argument("--summary-out", default="")
    a = p.parse_args()
    w = LiveHumanoid(a.seed, a.duration_s, a.fault_gap_s, a.reset_s, a.watchdog_ms, firmware_at_s=a.firmware_at_s)
    serve(w, a.listen, a.ready_file, a.summary_out,
          os.path.join(os.path.dirname(a.summary_out), "world_live.json") if a.summary_out else "",
          observe_sock_path=a.observe_listen)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
