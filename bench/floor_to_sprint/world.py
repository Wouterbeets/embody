#!/usr/bin/env python3
"""Blind floor-to-sprint live 500 Hz MuJoCo world.

Drops an unknown 18-DOF humanoid flat on the floor with all motors off (u=0)
and ZERO human resets. Serves two clean sensory streams (per-limb 3D spatial +
gyroscope IMU stream, and motor proprioception stream) with mild realistic
sensor/actuator noise and NO injected hardware faults.

Sockets served:
  --listen           Main 500 Hz control + synchronized telemetry socket (read/write)
  --observe-listen   Read-only combined telemetry mirror
  --limbs-listen     Read-only Stream 1: per-limb spatial + gyro/IMU stream
  --motors-listen    Read-only Stream 2: motor positions, velocities, torques & limits

Stages (progressive, zero human resets):
  0. stand      — lift off floor and hold upright (pelvis z >= 0.78m, tilt < 32deg) for 3.0s
  1. walk       — reach (3.0, 0.0) upright
  2. obstacle_1 — navigate around solid pillar at (6.0, 0.0, r=0.50m) to (9.0, 0.0)
  3. obstacle_2 — navigate around solid pillar at (11.5, 0.55, r=0.45m) to (14.0, 0.0)
  4. sprint     — autonomous 10m track practice (x=16.0 -> x=26.0, y in [-1.5, 1.5]):
                  arm behind start line, sprint to finish, record PR, return & beat PR.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import socket
import struct
import sys
import time

import mujoco
import numpy as np

from model import (
    BODY_NAMES,
    HUMANOID_ARENA_XML,
    JOINT_NAMES,
    OBSTACLES,
    SPRINT_FINISH_X,
    SPRINT_LANE_Y,
    SPRINT_START_X,
)

HZ = 500
N_BODIES = len(BODY_NAMES)
N_MOTORS = len(JOINT_NAMES)

STAGE_TARGETS = [
    ("stand", (0.0, 0.0), 999.0),
    ("walk", (3.0, 0.0), 0.55),
    ("obstacle_1", (9.0, 0.0), 0.60),
    ("obstacle_2", (14.0, 0.0), 0.60),
    ("sprint", (SPRINT_START_X - 0.5, 0.0), 0.60),
]


def _normalize_quat(w: float, x: float, y: float, z: float) -> list[float]:
    n = math.sqrt(w * w + x * x + y * y + z * z)
    if n < 1e-12:
        return [1.0, 0.0, 0.0, 0.0]
    inv = 1.0 / n
    return [round(w * inv, 5), round(x * inv, 5), round(y * inv, 5), round(z * inv, 5)]


class FloorToSprintWorld:
    def __init__(
        self,
        seed: int,
        total_s: float,
        start_pose: str = "supine",
        shuffle: bool = True,
        watchdog_ms: float = 200.0,
        traj_path: str = "",
    ):
        self.seed = seed
        self.total = int(total_s * HZ)
        self.start_pose = start_pose
        self.shuffle = shuffle
        self.watchdog_s = watchdog_ms / 1000.0
        self.rng = random.Random(seed * 7919 + 17)
        self.noise = random.Random(seed * 104729 + 31)

        self.model = mujoco.MjModel.from_xml_string(HUMANOID_ARENA_XML)
        self.data = mujoco.MjData(self.model)

        # Resolve MuJoCo IDs in canonical order
        self._canon_body_ids = [
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, name)
            for name in BODY_NAMES
        ]
        self._pelvis_id = self._canon_body_ids[0]
        self._torso_id = self._canon_body_ids[1]
        self._floor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self._obs_geom_ids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, f"obstacle_{o['id']}")
            for o in OBSTACLES
        }

        # Anonymous permutations so the AI cannot guess joint/limb identities from index order
        self.body_perm = list(range(N_BODIES))
        self.motor_perm = list(range(N_MOTORS))
        if shuffle:
            self.rng.shuffle(self.body_perm)
            self.rng.shuffle(self.motor_perm)

        # Maps: exposed anonymous index -> MuJoCo body id / actuator index
        self.exposed_body_ids = [self._canon_body_ids[i] for i in self.body_perm]
        self._mj_body_to_exposed = {bid: idx for idx, bid in enumerate(self.exposed_body_ids)}

        # Precompute exact MuJoCo joint/qpos/dof addresses for each exposed motor
        self._exposed_act_ids = [self.motor_perm[i] for i in range(N_MOTORS)]
        self._exposed_jnt_ids = [int(self.model.actuator_trnid[aid, 0]) for aid in self._exposed_act_ids]
        self._exposed_qpos_adrs = [int(self.model.jnt_qposadr[jid]) for jid in self._exposed_jnt_ids]
        self._exposed_dof_adrs = [int(self.model.jnt_dofadr[jid]) for jid in self._exposed_jnt_ids]

        # Precompute static motor specs in exposed order
        self.max_tau = [
            round(float(self.model.actuator_gear[aid, 0]), 2)
            for aid in self._exposed_act_ids
        ]
        self.q_min = []
        self.q_max = []
        for jid in self._exposed_jnt_ids:
            lo, hi = self.model.jnt_range[jid]
            self.q_min.append(round(float(lo), 4))
            self.q_max.append(round(float(hi), 4))

        self.total_mass = float(np.sum(self.model.body_mass))
        self._vel_buf = np.zeros(6, dtype=np.float64)
        self._cforce_buf = np.zeros(6, dtype=np.float64)

        # Control state
        self.t = 0
        self.u_exposed = [0.0] * N_MOTORS
        self.applied_u_exposed = [0.0] * N_MOTORS
        self.last_cmd_wall = -1e9
        self.limp = True

        # Stage & milestone tracking
        self.stage_idx = 0
        self.stages_done: list[dict] = []
        self.stand_hold_ticks = 0
        self.max_stand_hold_s = 0.0
        self.max_com_z = 0.0
        self.max_x = 0.0
        self.was_upright_stable = False
        self.ever_stood = False
        self.upright_streak = 0
        self.fallen_state = True

        # Sprint state machine (Stage 4)
        self.sprint_state = "idle"  # idle -> approach -> armed -> running -> cooldown
        self.sprint_arm_ticks = 0
        self.sprint_start_t = 0
        self.sprint_peak_v = 0.0
        self.sprint_runs: list[dict] = []
        self.best_sprint_s: float | None = None

        self.stats = {
            "upright_ticks": 0,
            "falls": 0,
            "recoveries": 0,
            "obstacle_hits": 0,
            "watchdog_trips": 0,
            "fresh_cmd_ticks": 0,
            "connected_ticks": 0,
            "torque_sq": 0.0,
            "bad_cmds": 0,
            "nan_guards": 0,
        }
        self._obs_hit_cooldown = 0

        # Optional 25 Hz binary qpos trajectory recorder for 3D replay videos
        self._traj_fh = open(traj_path, "wb") if traj_path else None
        if self._traj_fh is not None:
            # Header: magic (8B), nq (int32), hz_record (int32)
            self._traj_fh.write(struct.pack("<8sii", b"FTS_TRJ1", self.model.nq, 25))

        self.minutes: list[dict] = []
        self._cur_min = self._new_min(0)
        self._drop_flat_on_floor()

    def _new_min(self, t: int) -> dict:
        return {
            "min": t // (60 * HZ),
            "stage": STAGE_TARGETS[self.stage_idx][0],
            "upright_s": 0.0,
            "max_com_z": 0.0,
            "max_x": 0.0,
            "falls": 0,
            "recoveries": 0,
            "fresh_cmd_pct": 0.0,
            "_fresh": 0,
            "_n": 0,
        }

    def _drop_flat_on_floor(self) -> None:
        """Place the robot dead flat on the floor with all motors off and settle passively."""
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[0] = 0.0
        self.data.qpos[1] = 0.0
        self.data.qpos[2] = 0.19
        if self.start_pose == "prone":
            # Lying face down (pitch = +90 deg)
            self.data.qpos[3:7] = [math.cos(math.pi / 4), 0.0, math.sin(math.pi / 4), 0.0]
        else:
            # Lying flat on back (supine, pitch = -90 deg)
            self.data.qpos[3:7] = [math.cos(-math.pi / 4), 0.0, math.sin(-math.pi / 4), 0.0]
        # Slight natural joint relaxation noise
        for jid in range(1, self.model.njnt):
            lo, hi = self.model.jnt_range[jid]
            qadr = int(self.model.jnt_qposadr[jid])
            v = self.noise.gauss(0.0, 0.02)
            self.data.qpos[qadr] = max(lo + 0.02, min(hi - 0.02, v))
        self.data.ctrl[:] = 0.0
        mujoco.mj_forward(self.model, self.data)
        # Settle 1.5 seconds of passive zero-torque physics so it starts completely motionless
        for _ in range(1500):
            mujoco.mj_step(self.model, self.data)
        self.data.qvel[:] = 0.0
        mujoco.mj_forward(self.model, self.data)
        # Re-center horizontal x,y to (0, 0) cleanly after settle
        cx, cy = float(self.data.qpos[0]), float(self.data.qpos[1])
        self.data.qpos[0] -= cx
        self.data.qpos[1] -= cy
        mujoco.mj_forward(self.model, self.data)

    def _com_pos_vel(self) -> tuple[list[float], list[float]]:
        com = self.data.subtree_com[self._pelvis_id]
        # Weighted linear velocity of whole body via pelvis subtree or mass-weighted xpos vel
        vx = float(self.data.qvel[0])
        vy = float(self.data.qvel[1])
        vz = float(self.data.qvel[2])
        return [float(com[0]), float(com[1]), float(com[2])], [vx, vy, vz]

    def _is_upright(self) -> tuple[bool, float, float]:
        pz = float(self.data.xpos[self._pelvis_id][2])
        # Torso local +Z axis in world frame is column 2 of xmat (indices 2, 5, 8)
        up_z = float(self.data.xmat[self._pelvis_id][8])
        # Upright: pelvis at least 0.78m high and torso tilted < ~32 deg (cos(32 deg) ~ 0.85)
        ok = pz >= 0.78 and up_z >= 0.85
        return ok, pz, up_z

    def _ground_contacts(self) -> tuple[list[float], bool]:
        fn = [0.0] * N_BODIES
        hit_obs = False
        for i in range(self.data.ncon):
            con = self.data.contact[i]
            g1, g2 = con.geom1, con.geom2
            if g1 in self._obs_geom_ids or g2 in self._obs_geom_ids:
                hit_obs = True
            if g1 == self._floor_id or g2 == self._floor_id:
                other = g2 if g1 == self._floor_id else g1
                bid = int(self.model.geom_bodyid[other])
                exp_idx = self._mj_body_to_exposed.get(bid)
                if exp_idx is not None:
                    mujoco.mj_contactForce(self.model, self.data, i, self._cforce_buf)
                    fn[exp_idx] += abs(float(self._cforce_buf[0]))
        return fn, hit_obs

    def command(self, u, now: float) -> None:
        if isinstance(u, dict):
            vals = [u.get(str(i), u.get(f"u.{i}", 0.0)) for i in range(N_MOTORS)]
        elif isinstance(u, list):
            vals = [u[i] if i < len(u) else 0.0 for i in range(N_MOTORS)]
        else:
            self.stats["bad_cmds"] += 1
            return
        try:
            clamped = [max(-1.0, min(1.0, float(v))) for v in vals]
        except (TypeError, ValueError):
            self.stats["bad_cmds"] += 1
            return
        if not all(math.isfinite(v) for v in clamped):
            self.stats["bad_cmds"] += 1
            return
        self.u_exposed = clamped
        self.last_cmd_wall = now

    def _update_stages(self, upright: bool, pz: float, com: list[float], vel: list[float]) -> None:
        m = self._cur_min
        if com[2] > self.max_com_z:
            self.max_com_z = com[2]
        if com[2] > m["max_com_z"]:
            m["max_com_z"] = com[2]
        if com[0] > self.max_x:
            self.max_x = com[0]
        if com[0] > m["max_x"]:
            m["max_x"] = com[0]

        if upright:
            self.stats["upright_ticks"] += 1
            m["upright_s"] += 1.0 / HZ
            self.upright_streak += 1
            if self.upright_streak >= HZ:  # 1.0s stable upright
                self.was_upright_stable = True
                if self.fallen_state and self.ever_stood:
                    self.stats["recoveries"] += 1
                    m["recoveries"] += 1
                self.ever_stood = True
                self.fallen_state = False
        else:
            self.upright_streak = 0
            if pz < 0.45 and self.was_upright_stable and not self.fallen_state:
                self.stats["falls"] += 1
                m["falls"] += 1
                self.fallen_state = True
                self.was_upright_stable = False

        stage_name, (tx, ty), reach = STAGE_TARGETS[self.stage_idx]
        if stage_name == "stand":
            if upright:
                self.stand_hold_ticks += 1
                hold_s = self.stand_hold_ticks / HZ
                if hold_s > self.max_stand_hold_s:
                    self.max_stand_hold_s = hold_s
                if self.stand_hold_ticks >= 3 * HZ:
                    self.stages_done.append({"stage": "stand", "t_s": round(self.t / HZ, 2)})
                    self.stage_idx = 1
            else:
                self.stand_hold_ticks = 0
        elif stage_name in ("walk", "obstacle_1", "obstacle_2"):
            dist = math.hypot(tx - com[0], ty - com[1])
            if upright and dist <= reach:
                self.stages_done.append({"stage": stage_name, "t_s": round(self.t / HZ, 2)})
                self.stage_idx += 1
                if self.stage_idx == 4:
                    self.sprint_state = "approach"
        elif stage_name == "sprint":
            cx, cy = com[0], com[1]
            hspd = math.hypot(vel[0], vel[1])
            in_lane = SPRINT_LANE_Y[0] <= cy <= SPRINT_LANE_Y[1]
            if self.sprint_state in ("idle", "approach"):
                if upright and (SPRINT_START_X - 2.5) <= cx <= SPRINT_START_X and abs(cy) <= 1.3 and hspd < 0.30:
                    self.sprint_arm_ticks += 1
                    if self.sprint_arm_ticks >= int(0.5 * HZ):
                        self.sprint_state = "armed"
                        self.sprint_arm_ticks = 0
                else:
                    self.sprint_arm_ticks = 0
            elif self.sprint_state == "armed":
                if not upright or abs(cy) > 1.6 or cx < SPRINT_START_X - 3.5:
                    self.sprint_state = "approach"
                elif cx >= SPRINT_START_X and in_lane:
                    self.sprint_state = "running"
                    self.sprint_start_t = self.t
                    self.sprint_peak_v = hspd
            elif self.sprint_state == "running":
                if hspd > self.sprint_peak_v:
                    self.sprint_peak_v = hspd
                if not upright or abs(cy) > 1.8:
                    self.sprint_state = "approach"
                elif cx >= SPRINT_FINISH_X and in_lane:
                    dt_s = round((self.t - self.sprint_start_t) / HZ, 3)
                    avg_v = round((SPRINT_FINISH_X - SPRINT_START_X) / max(0.01, dt_s), 3)
                    rec = {
                        "run": len(self.sprint_runs) + 1,
                        "time_s": dt_s,
                        "avg_mps": avg_v,
                        "peak_mps": round(self.sprint_peak_v, 3),
                        "at_s": round(self.t / HZ, 2),
                    }
                    self.sprint_runs.append(rec)
                    if self.best_sprint_s is None or dt_s < self.best_sprint_s:
                        self.best_sprint_s = dt_s
                    self.sprint_state = "cooldown"
            elif self.sprint_state == "cooldown":
                if cx <= SPRINT_START_X:
                    self.sprint_state = "approach"
                    self.sprint_arm_ticks = 0

    def tick(self, now: float, connected: bool) -> None:
        st = self.stats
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

        u_exp = self.u_exposed if fresh else [0.0] * N_MOTORS
        self.applied_u_exposed = u_exp

        # Apply clean motor command with mild realistic motor noise (~1% + 0.0015 floor)
        g = self.noise.gauss
        for exp_i in range(N_MOTORS):
            mj_i = self.motor_perm[exp_i]
            cmd = u_exp[exp_i]
            if cmd != 0.0:
                noisy = cmd * (1.0 + g(0.0, 0.01)) + g(0.0, 0.0015)
                self.data.ctrl[mj_i] = max(-1.0, min(1.0, noisy))
            else:
                self.data.ctrl[mj_i] = 0.0

        mujoco.mj_step(self.model, self.data)
        mujoco.mj_step(self.model, self.data)
        st["torque_sq"] += sum(v * v for v in u_exp) / N_MOTORS

        # Guard against numerical NaN blowup only (never a human stand-up reset!)
        if not np.all(np.isfinite(self.data.qpos)) or not np.all(np.isfinite(self.data.qvel)):
            st["nan_guards"] += 1
            self._drop_flat_on_floor()

        com, vel = self._com_pos_vel()
        upright, pz, _ = self._is_upright()
        _, hit_obs = self._ground_contacts()
        if hit_obs and self._obs_hit_cooldown <= 0:
            st["obstacle_hits"] += 1
            self._obs_hit_cooldown = HZ  # 1s debounce
        elif self._obs_hit_cooldown > 0:
            self._obs_hit_cooldown -= 1

        self._update_stages(upright, pz, com, vel)

        # Record 25 Hz qpos keyframe for 3D video replays
        if self._traj_fh is not None and (self.t % (HZ // 25) == 0):
            self._traj_fh.write(self.data.qpos.astype(np.float32).tobytes())

        self.t += 1
        if self.t % (60 * HZ) == 0 or self.t == self.total:
            m["stage"] = STAGE_TARGETS[self.stage_idx][0]
            m["fresh_cmd_pct"] = round(100.0 * m["_fresh"] / max(1, m["_n"]), 1)
            m["upright_s"] = round(m["upright_s"], 1)
            m["max_com_z"] = round(m["max_com_z"], 3)
            m["max_x"] = round(m["max_x"], 2)
            self.minutes.append({k: v for k, v in m.items() if not k.startswith("_")})
            self._cur_min = self._new_min(self.t)

    def _build_streams(self) -> tuple[dict, dict, dict]:
        """Build Stream 1 (limbs), Stream 2 (motors), and task state with mild realistic noise."""
        g = self.noise.gauss
        r4 = lambda v: round(v, 4)
        r3 = lambda v: round(v, 3)

        fn, _ = self._ground_contacts()
        lp, lv, lq, lw, lfn = [], [], [], [], []
        for idx, bid in enumerate(self.exposed_body_ids):
            pos = self.data.xpos[bid]
            lp.append([r4(float(pos[0]) + g(0, 0.0005)), r4(float(pos[1]) + g(0, 0.0005)), r4(float(pos[2]) + g(0, 0.0005))])
            mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, bid, self._vel_buf, 0)
            lw.append([r4(float(self._vel_buf[0]) + g(0, 0.004)), r4(float(self._vel_buf[1]) + g(0, 0.004)), r4(float(self._vel_buf[2]) + g(0, 0.004))])
            lv.append([r4(float(self._vel_buf[3]) + g(0, 0.002)), r4(float(self._vel_buf[4]) + g(0, 0.002)), r4(float(self._vel_buf[5]) + g(0, 0.002))])
            qt = self.data.xquat[bid]
            lq.append(_normalize_quat(
                float(qt[0]) + g(0, 0.0008),
                float(qt[1]) + g(0, 0.0008),
                float(qt[2]) + g(0, 0.0008),
                float(qt[3]) + g(0, 0.0008),
            ))
            fval = fn[idx]
            lfn.append(round(max(0.0, fval + (g(0, 0.5) if fval > 0.1 else 0.0)), 1))

        limbs = {"p": lp, "v": lv, "q": lq, "w": lw, "fn": lfn}

        mq, mdq, mu, mtau = [], [], [], []
        qp = self.data.qpos
        qv = self.data.qvel
        qa = self.data.qfrc_actuator
        for exp_i in range(N_MOTORS):
            qadr = self._exposed_qpos_adrs[exp_i]
            dadr = self._exposed_dof_adrs[exp_i]
            mq.append(r4(float(qp[qadr]) + g(0, 0.001)))
            mdq.append(r4(float(qv[dadr]) + g(0, 0.005)))
            mu.append(r4(self.applied_u_exposed[exp_i]))
            mtau.append(round(float(qa[dadr]) + g(0, 0.2), 2))

        motors = {
            "q": mq,
            "dq": mdq,
            "u": mu,
            "tau": mtau,
            "max_tau": self.max_tau,
            "q_min": self.q_min,
            "q_max": self.q_max,
        }

        com, vel = self._com_pos_vel()
        upright, pz, up_z = self._is_upright()
        stage_name, target, _ = STAGE_TARGETS[self.stage_idx]
        if stage_name == "sprint":
            if self.sprint_state in ("armed", "running"):
                target = (SPRINT_FINISH_X + 0.5, 0.0)
            else:
                target = (SPRINT_START_X - 0.8, 0.0)
        dist = math.hypot(target[0] - com[0], target[1] - com[1])
        sprint_cur_s = round((self.t - self.sprint_start_t) / HZ, 3) if self.sprint_state == "running" else 0.0
        task = {
            "stage": stage_name,
            "stage_idx": self.stage_idx,
            "target": [round(target[0], 2), round(target[1], 2)],
            "dist_m": r3(dist),
            "com": [r4(com[0]), r4(com[1]), r4(com[2])],
            "com_z": r4(com[2]),
            "vel": [r3(vel[0]), r3(vel[1]), r3(vel[2])],
            "upright": upright,
            "up_z": r3(up_z),
            "stand_hold_s": round(self.stand_hold_ticks / HZ, 2),
            "stages_done": [s["stage"] for s in self.stages_done],
            "obstacles": [{"id": o["id"], "x": o["x"], "y": o["y"], "r": o["r"]} for o in OBSTACLES],
            "sprint": {
                "start_x": SPRINT_START_X,
                "finish_x": SPRINT_FINISH_X,
                "lane_y": list(SPRINT_LANE_Y),
                "state": self.sprint_state,
                "time_s": sprint_cur_s,
                "best_s": self.best_sprint_s,
                "runs": len(self.sprint_runs),
            },
        }
        return limbs, motors, task

    def obs_bundle(self) -> tuple[dict, dict, dict]:
        limbs, motors, task = self._build_streams()
        t_s = round(self.t / HZ, 4)
        combined = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "limbs": limbs, "motors": motors, "task": task}
        limbs_only = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "limbs": limbs}
        motors_only = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "motors": motors}
        return combined, limbs_only, motors_only

    def summary(self) -> dict:
        st = dict(self.stats)
        n = max(1, self.t)
        com, _ = self._com_pos_vel()
        upright, pz, up_z = self._is_upright()
        return {
            "seed": self.seed,
            "start_pose": self.start_pose,
            "shuffle": self.shuffle,
            "ticks": self.t,
            "hz": HZ,
            "duration_s": round(self.t / HZ, 1),
            "stage": STAGE_TARGETS[self.stage_idx][0],
            "stage_idx": self.stage_idx,
            "stages_done": self.stages_done,
            "upright_now": upright,
            "com_now": [round(com[0], 3), round(com[1], 3), round(com[2], 3)],
            "up_z_now": round(up_z, 3),
            "max_com_z": round(self.max_com_z, 3),
            "max_stand_hold_s": round(self.max_stand_hold_s, 2),
            "max_x": round(self.max_x, 2),
            "uptime_pct": round(100.0 * st["upright_ticks"] / n, 2),
            "falls": st["falls"],
            "recoveries": st["recoveries"],
            "obstacle_hits": st["obstacle_hits"],
            "sprint_state": self.sprint_state,
            "best_sprint_s": self.best_sprint_s,
            "sprint_runs": self.sprint_runs,
            "watchdog_trips": st["watchdog_trips"],
            "fresh_cmd_pct": round(100.0 * st["fresh_cmd_ticks"] / n, 2),
            "connected_pct": round(100.0 * st["connected_ticks"] / n, 2),
            "mean_torque_sq": round(st["torque_sq"] / max(1, st["fresh_cmd_ticks"]), 4),
            "bad_cmds": st["bad_cmds"],
            "nan_guards": st["nan_guards"],
            "minutes": self.minutes,
            # Ground-truth permutation saved ONLY in host-side summary for offline analysis/replay
            "ground_truth_map": {
                "body_id_to_name": [BODY_NAMES[i] for i in self.body_perm],
                "motor_id_to_name": [JOINT_NAMES[i] for i in self.motor_perm],
            },
        }

    def close(self) -> None:
        if self._traj_fh is not None:
            self._traj_fh.flush()
            self._traj_fh.close()
            self._traj_fh = None


def _make_server(path: str, backlog: int = 8) -> socket.socket:
    if os.path.exists(path):
        os.unlink(path)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(path)
    os.chmod(path, 0o777)
    s.listen(backlog)
    s.setblocking(False)
    return s


def _accept_observers(srv: socket.socket | None, observers: list[tuple[socket.socket, bytes]]) -> None:
    if srv is None:
        return
    while True:
        try:
            conn, _ = srv.accept()
        except BlockingIOError:
            break
        conn.setblocking(False)
        observers.append((conn, b""))


def _broadcast(observers: list[tuple[socket.socket, bytes]], payload: bytes) -> list[tuple[socket.socket, bytes]]:
    if not observers:
        return observers
    alive: list[tuple[socket.socket, bytes]] = []
    for oc, obuf in observers:
        obuf += payload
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
    return alive


def serve(
    w: FloorToSprintWorld,
    sock_path: str,
    ready: str,
    summary_out: str,
    live_out: str = "",
    observe_sock_path: str = "",
    limbs_sock_path: str = "",
    motors_sock_path: str = "",
) -> dict:
    srv = _make_server(sock_path, 4)
    obs_srv = _make_server(observe_sock_path, 16) if observe_sock_path else None
    limbs_srv = _make_server(limbs_sock_path, 16) if limbs_sock_path else None
    motors_srv = _make_server(motors_sock_path, 16) if motors_sock_path else None

    observers: list[tuple[socket.socket, bytes]] = []
    limbs_obs: list[tuple[socket.socket, bytes]] = []
    motors_obs: list[tuple[socket.socket, bytes]] = []

    if ready:
        with open(ready, "w") as f:
            f.write("ready\n")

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
                if lag > lag_max:
                    lag_max = lag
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

            _accept_observers(obs_srv, observers)
            _accept_observers(limbs_srv, limbs_obs)
            _accept_observers(motors_srv, motors_obs)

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
                            u = [obj.get(f"u.{i}", 0.0) for i in range(N_MOTORS)]
                        else:
                            u = obj.get("u", obj.get("torque")) if isinstance(obj, dict) else obj
                        if u is not None:
                            w.command(u, now)
                            break
                if len(inbuf) > 1 << 20:
                    inbuf = b""

            w.tick(now, client is not None)

            if live_out and (w.t % (2 * HZ) == 0):
                snap = {k: v for k, v in w.summary().items() if k not in ("minutes", "ground_truth_map")}
                tmp = live_out + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(snap, f)
                os.replace(tmp, live_out)

            if client is not None or observers or limbs_obs or motors_obs:
                combined, limbs_only, motors_only = w.obs_bundle()
                if client is not None or observers:
                    comb_line = (json.dumps(combined, separators=(",", ":")) + "\n").encode()
                    if client is not None:
                        outbuf += comb_line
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
                    if observers:
                        observers = _broadcast(observers, comb_line)
                if limbs_obs:
                    l_line = (json.dumps(limbs_only, separators=(",", ":")) + "\n").encode()
                    limbs_obs = _broadcast(limbs_obs, l_line)
                if motors_obs:
                    m_line = (json.dumps(motors_only, separators=(",", ":")) + "\n").encode()
                    motors_obs = _broadcast(motors_obs, m_line)
    finally:
        w.close()
        if client is not None:
            client.close()
        for group in (observers, limbs_obs, motors_obs):
            for oc, _ in group:
                oc.close()
        for s_obj, sp in (
            (srv, sock_path),
            (obs_srv, observe_sock_path),
            (limbs_srv, limbs_sock_path),
            (motors_srv, motors_sock_path),
        ):
            if s_obj is not None:
                s_obj.close()
            if sp and os.path.exists(sp):
                os.unlink(sp)

    s = w.summary()
    s["first_connect_s"] = round(first_connect / HZ, 2) if first_connect is not None else None
    s["world_lag_max_ms"] = round(lag_max * 1000, 2)
    s["world_overruns"] = overruns
    if summary_out:
        with open(summary_out, "w") as f:
            json.dump(s, f, indent=2)
    sys.stderr.write(json.dumps({k: v for k, v in s.items() if k not in ("minutes", "ground_truth_map")}) + "\n")
    return s


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--duration-s", type=float, default=7200.0)
    p.add_argument("--start-pose", choices=["supine", "prone"], default="supine")
    p.add_argument("--shuffle", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--watchdog-ms", type=float, default=200.0)
    p.add_argument("--listen", required=True)
    p.add_argument("--observe-listen", default="")
    p.add_argument("--limbs-listen", default="")
    p.add_argument("--motors-listen", default="")
    p.add_argument("--ready-file", default="")
    p.add_argument("--summary-out", default="")
    p.add_argument("--traj-out", default="")
    a = p.parse_args()
    w = FloorToSprintWorld(
        seed=a.seed,
        total_s=a.duration_s,
        start_pose=a.start_pose,
        shuffle=a.shuffle,
        watchdog_ms=a.watchdog_ms,
        traj_path=a.traj_out,
    )
    live_out = os.path.join(os.path.dirname(a.summary_out), "world_live.json") if a.summary_out else ""
    serve(
        w,
        a.listen,
        a.ready_file,
        a.summary_out,
        live_out=live_out,
        observe_sock_path=a.observe_listen,
        limbs_sock_path=a.limbs_listen,
        motors_sock_path=a.motors_listen,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
