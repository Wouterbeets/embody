#!/usr/bin/env python3
"""Standard Gymnasium-Robotics FrankaKitchen-v1 live MuJoCo world server for embody.

Runs the 9-DOF Franka Emika Panda arm in the 7-task MuJoCo kitchen:
  microwave, kettle, bottom burner, top burner, light switch, slide cabinet, hinge cabinet.

Exposes:
  - /run/robot/robot.sock   : JSONL state out / {"u": [9 floats in -1..1]} or {"reset": true} in
  - /run/robot/observe.sock : read-only JSONL state snapshot stream
  - /run/robot/retina.bin   : tear-free 480x360 RGB24 SHM framebuffer (RETA v1 + bit-63 busy bit)
  - Optional realistic hardware motor noise (gain spread, deadband, OU noise, zero-bias)
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import mmap
import os
import random
import select
import socket
import struct
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

import gymnasium as gym
import gymnasium_robotics  # noqa: F401
import numpy as np

ALL_TASKS = [
    "microwave",
    "kettle",
    "bottom burner",
    "top burner",
    "light switch",
    "slide cabinet",
    "hinge cabinet",
]

SITE_NAMES = [
    "end_effector",
    "microhandle_site",
    "kettle_site",
    "knob1_site",
    "knob2_site",
    "knob3_site",
    "knob4_site",
    "light_site",
    "slide_site",
    "hinge_site1",
    "hinge_site2",
]

RETINA_MAGIC = 0x41544552  # "RETA"
RETINA_HDR_FMT = "<IIQIIIIQ24s"
RETINA_HDR_SIZE = struct.calcsize(RETINA_HDR_FMT)
BUSY_BIT = 1 << 63
N_ACT = 9
DT = 0.08  # standard FrankaKitchen-v1 step = 80 ms (12.5 Hz)


class KitchenRetinaWriter:
    """Tear-free RETA v1 SHM writer compatible with embody_vision.h ev_read()."""

    def __init__(self, path: str, width: int = 480, height: int = 360):
        self.path = path
        self.w = width
        self.h = height
        self.seq = 0
        self.t0 = time.monotonic()
        total = RETINA_HDR_SIZE + width * height * 3
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
        os.fchmod(fd, 0o644)
        os.ftruncate(fd, total)
        self._mm = mmap.mmap(fd, total, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        os.close(fd)
        self._mm[:RETINA_HDR_SIZE] = struct.pack(
            RETINA_HDR_FMT, RETINA_MAGIC, 1, 0, self.w, self.h, 3, 0, 0, b"\x00" * 24
        )

    def publish(self, rgb: np.ndarray) -> int:
        raw = np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()
        nxt = self.seq + 1
        t_ms = int((time.monotonic() - self.t0) * 1000.0)
        # Bracket pixel write with bit-63 busy flag so C readers get tear-free snapshots
        struct.pack_into("<Q", self._mm, 8, nxt | BUSY_BIT)
        self._mm[RETINA_HDR_SIZE : RETINA_HDR_SIZE + len(raw)] = raw
        struct.pack_into("<Q", self._mm, 32, t_ms)
        struct.pack_into("<Q", self._mm, 8, nxt)
        self.seq = nxt
        return nxt

    def close(self) -> None:
        try:
            self._mm.close()
        except Exception:
            pass


class KitchenWorld:
    def __init__(
        self,
        seed: int,
        duration_s: float,
        motor_noise: bool,
        blind_vision: bool,
        retina_path: str | None,
        retina_state_path: str,
        width: int,
        height: int,
        rt_scale: float,
    ):
        self.seed = int(seed)
        self.duration_s = float(duration_s)
        self.motor_noise = bool(motor_noise)
        self.blind_vision = bool(blind_vision)
        self.retina_state_path = retina_state_path
        self.w = width
        self.h = height
        self.rt_scale = max(0.0, float(rt_scale))

        self.rng = random.Random(seed * 10007 + 13)
        self.env = gym.make(
            "FrankaKitchen-v1",
            tasks_to_complete=ALL_TASKS,
            render_mode="rgb_array" if retina_path else None,
            width=width,
            height=height,
            max_episode_steps=10_000_000,
            remove_task_when_completed=False,
        )
        self.obs, self.info = self.env.reset(seed=self.seed)
        self.robot_env = self.env.unwrapped.robot_env
        self.model = self.robot_env.model
        self.data = self.robot_env.data
        self.site_ids = {s: self.model.site(s).id for s in SITE_NAMES}

        # Real-hardware motor non-idealities across all 9 Franka actuators
        if self.motor_noise:
            self.gain = np.array([self.rng.uniform(0.82, 1.18) for _ in range(N_ACT)], dtype=np.float64)
            self.deadband = np.array([self.rng.uniform(0.015, 0.035) for _ in range(N_ACT)], dtype=np.float64)
            self.zero_bias = np.array([self.rng.uniform(-0.025, 0.025) for _ in range(N_ACT)], dtype=np.float64)
            self.ou = np.zeros(N_ACT, dtype=np.float64)
        else:
            self.gain = np.ones(N_ACT, dtype=np.float64)
            self.deadband = np.zeros(N_ACT, dtype=np.float64)
            self.zero_bias = np.zeros(N_ACT, dtype=np.float64)
            self.ou = np.zeros(N_ACT, dtype=np.float64)

        self.retina = KitchenRetinaWriter(retina_path, width, height) if retina_path else None
        self.t = 0
        self.episode = 1
        self.episode_steps = 0
        self.u_latest = np.zeros(N_ACT, dtype=np.float64)
        self.u_applied = np.zeros(N_ACT, dtype=np.float64)
        self.last_cmd_wall = 0.0
        self.cmd_count = 0
        self.bad_cmds = 0
        self.completed_ever: dict[str, float] = {}
        self.completed_now: list[str] = []
        self.best_episode_score = 0
        self.t0 = time.monotonic()
        self.seq = 0
        if self.retina is not None:
            rgb = self.env.render()
            if rgb is not None:
                self.seq = self.retina.publish(rgb)

    def reset_episode(self) -> None:
        self.episode += 1
        self.episode_steps = 0
        self.obs, self.info = self.env.reset(seed=self.seed + self.episode - 1)
        self.u_latest[:] = 0.0
        self.u_applied[:] = 0.0
        self.completed_now = []
        if self.retina is not None:
            rgb = self.env.render()
            if rgb is not None:
                self.seq = self.retina.publish(rgb)

    def apply_action(self, raw_cmd: dict, now: float) -> None:
        if raw_cmd.get("reset"):
            self.reset_episode()
            self.last_cmd_wall = now
            return
        u = raw_cmd.get("u")
        if isinstance(u, list) and len(u) == N_ACT and all(isinstance(x, (int, float)) and math.isfinite(x) for x in u):
            self.u_latest = np.clip(np.array(u, dtype=np.float64), -1.0, 1.0)
            self.last_cmd_wall = now
            self.cmd_count += 1
        elif u is not None:
            self.bad_cmds += 1

    def step(self, now: float) -> None:
        fresh = (now - self.last_cmd_wall) <= 0.50
        cmd = self.u_latest.copy() if fresh else np.zeros(N_ACT, dtype=np.float64)
        if self.motor_noise and fresh:
            alpha = math.exp(-DT / 0.25)
            sigma = 0.03 * math.sqrt(1.0 - alpha * alpha)
            for i in range(N_ACT):
                self.ou[i] = alpha * self.ou[i] + self.rng.gauss(0.0, sigma)
                c = float(cmd[i])
                if abs(c) < self.deadband[i]:
                    c = 0.0
                else:
                    c -= math.copysign(self.deadband[i] * 0.5, c)
                cmd[i] = max(-1.0, min(1.0, c * self.gain[i] * (1.0 + self.ou[i] + self.rng.gauss(0.0, 0.015)) + self.zero_bias[i]))
        self.u_applied = cmd

        self.obs, _rew, _term, _trunc, self.info = self.env.step(cmd)
        self.t += 1
        self.episode_steps += 1

        # Standard Gymnasium-Robotics FrankaKitchen-v1 task completion criterion (L2 norm <= 0.3)
        ag = self.obs["achieved_goal"]
        dg = self.obs["desired_goal"]
        done_now = []
        elapsed_s = round(time.monotonic() - self.t0, 2)
        for task in ALL_TASKS:
            dist = float(np.linalg.norm(ag[task] - dg[task]))
            if dist <= 0.3:
                done_now.append(task)
                if task not in self.completed_ever:
                    self.completed_ever[task] = elapsed_s
        self.completed_now = done_now
        if len(done_now) > self.best_episode_score:
            self.best_episode_score = len(done_now)

        if self.retina is not None:
            rgb = self.env.render()
            if rgb is not None:
                self.seq = self.retina.publish(rgb)

    def state_dict(self) -> dict:
        raw_obs = self.obs["observation"]
        q = [round(float(x), 4) for x in raw_obs[:9]]
        dq = [round(float(x), 4) for x in raw_obs[9:18]]
        ee_id = self.site_ids["end_effector"]
        ee_pos = [round(float(x), 4) for x in self.data.site_xpos[ee_id]]

        ag = self.obs["achieved_goal"]
        dg = self.obs["desired_goal"]
        dists = {t: round(float(np.linalg.norm(ag[t] - dg[t])), 4) for t in ALL_TASKS}

        task_obj = {
            "done": self.completed_now,
            "done_ever": sorted(self.completed_ever.keys()),
            "remaining": [t for t in ALL_TASKS if t not in self.completed_now],
            "score": len(self.completed_now),
            "best_score": self.best_episode_score,
            "ever_score": len(self.completed_ever),
            "total": len(ALL_TASKS),
            "dists": dists,
            "achieved": {t: [round(float(x), 3) for x in ag[t]] for t in ALL_TASKS},
            "desired": {t: [round(float(x), 3) for x in dg[t]] for t in ALL_TASKS},
        }
        if not self.blind_vision:
            task_obj["sites"] = {
                name: [round(float(x), 4) for x in self.data.site_xpos[sid]]
                for name, sid in self.site_ids.items()
            }

        out = {
            "t": self.t,
            "time_s": round(self.t * DT, 3),
            "dt": DT,
            "episode": self.episode,
            "ep_step": self.episode_steps,
            "robot": {
                "q": q,
                "dq": dq,
                "u": [round(float(x), 4) for x in self.u_latest],
                "ee_pos": ee_pos,
            },
            "task": task_obj,
        }
        if self.retina is not None:
            out["retina"] = self.retina_state_path
            out["w"] = self.w
            out["h"] = self.h
            out["seq"] = self.seq
        return out

    def summary(self) -> dict:
        return {
            "env": "FrankaKitchen-v1",
            "seed": self.seed,
            "motor_noise": self.motor_noise,
            "blind_vision": self.blind_vision,
            "ticks": self.t,
            "episodes": self.episode,
            "wall_s": round(time.monotonic() - self.t0, 2),
            "cmd_count": self.cmd_count,
            "bad_cmds": self.bad_cmds,
            "current_score": len(self.completed_now),
            "best_episode_score": self.best_episode_score,
            "ever_score": len(self.completed_ever),
            "total_tasks": len(ALL_TASKS),
            "completed_now": self.completed_now,
            "completed_ever": self.completed_ever,
            "dists": self.state_dict()["task"]["dists"],
        }


def serve(args) -> None:
    for p in (args.sock, args.obs_sock):
        if p and os.path.exists(p):
            os.unlink(p)

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(args.sock)
    srv.listen(8)
    srv.setblocking(False)
    os.chmod(args.sock, 0o666)

    obs_srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    obs_srv.bind(args.obs_sock)
    obs_srv.listen(8)
    obs_srv.setblocking(False)
    os.chmod(args.obs_sock, 0o666)

    world = KitchenWorld(
        seed=args.seed,
        duration_s=args.duration_s,
        motor_noise=args.motor_noise,
        blind_vision=args.blind_vision,
        retina_path=args.retina or None,
        retina_state_path=args.retina_state_path or args.retina or "",
        width=args.retina_w,
        height=args.retina_h,
        rt_scale=args.rt_scale,
    )

    if args.ready:
        Path(args.ready).write_text("ready\n")

    clients: list[socket.socket] = []
    obs_clients: list[socket.socket] = []
    bufs: dict[socket.socket, bytes] = {}

    t_end = time.monotonic() + args.duration_s
    next_tick = time.monotonic()
    last_live = 0.0

    try:
        while time.monotonic() < t_end:
            now = time.monotonic()
            # Accept new connections
            for s_sock, clist in ((srv, clients), (obs_srv, obs_clients)):
                while True:
                    try:
                        c, _ = s_sock.accept()
                        c.setblocking(False)
                        clist.append(c)
                        if clist is clients:
                            bufs[c] = b""
                    except BlockingIOError:
                        break

            # Read incoming commands from control clients
            rlist = list(clients)
            if rlist:
                timeout = max(0.0, min(0.01, next_tick - time.monotonic()))
                readable, _, _ = select.select(rlist, [], [], timeout)
                for c in readable:
                    try:
                        chunk = c.recv(65536)
                        if not chunk:
                            raise ConnectionResetError
                        bufs[c] = bufs.get(c, b"") + chunk
                        while b"\n" in bufs[c]:
                            line, bufs[c] = bufs[c].split(b"\n", 1)
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                msg = json.loads(line)
                                acts = msg.get("acts") if isinstance(msg, dict) and "acts" in msg else [msg]
                                for a in acts or []:
                                    if isinstance(a, dict):
                                        world.apply_action(a, time.monotonic())
                            except json.JSONDecodeError:
                                world.bad_cmds += 1
                    except Exception:
                        clients.remove(c)
                        bufs.pop(c, None)
                        try:
                            c.close()
                        except Exception:
                            pass
            else:
                sleep_s = max(0.0, min(0.01, next_tick - time.monotonic()))
                if sleep_s > 0:
                    time.sleep(sleep_s)

            now = time.monotonic()
            if now >= next_tick:
                world.step(now)
                payload = (json.dumps(world.state_dict(), separators=(",", ":")) + "\n").encode()
                for clist in (clients, obs_clients):
                    for c in list(clist):
                        try:
                            c.sendall(payload)
                        except BlockingIOError:
                            pass
                        except Exception:
                            clist.remove(c)
                            bufs.pop(c, None)
                            try:
                                c.close()
                            except Exception:
                                pass
                step_dt = DT * args.rt_scale
                next_tick = max(now, next_tick + step_dt)

                if args.live_out and (now - last_live) >= 1.0:
                    last_live = now
                    tmp = args.live_out + ".tmp"
                    Path(tmp).write_text(json.dumps(world.summary(), indent=2) + "\n")
                    os.replace(tmp, args.live_out)
    finally:
        if args.summary_out:
            Path(args.summary_out).write_text(json.dumps(world.summary(), indent=2) + "\n")
        for c in clients + obs_clients:
            try:
                c.close()
            except Exception:
                pass
        srv.close()
        obs_srv.close()
        if world.retina is not None:
            world.retina.close()
        world.env.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sock", required=True)
    ap.add_argument("--obs-sock", required=True)
    ap.add_argument("--ready", default="")
    ap.add_argument("--live-out", default="")
    ap.add_argument("--summary-out", default="")
    ap.add_argument("--retina", default="")
    ap.add_argument("--retina-state-path", default="")
    ap.add_argument("--retina-w", type=int, default=480)
    ap.add_argument("--retina-h", type=int, default=360)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration-s", type=float, default=3600.0)
    ap.add_argument("--rt-scale", type=float, default=1.0, help="1.0 = real-time 12.5 Hz")
    ap.add_argument("--motor-noise", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--blind-vision", action="store_true", help="Hide 3D task.sites to force vision")
    args = ap.parse_args()
    serve(args)


if __name__ == "__main__":
    main()
