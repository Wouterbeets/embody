#!/usr/bin/env python3
"""Official 29-DOF Unitree G1 blind floor-to-sprint live 500 Hz MuJoCo world.

Real-hardware-faithful upgrades over the 18-DOF prototype:
  - Official MuJoCo Menagerie 29-DOF Unitree G1 (33.34 kg, waist+arms+wrists,
    real inertias, armatures, frictionloss, factory torque limits, self-collisions)
  - 6 ms DDS/Ethernet command latency (3-tick FIFO ring buffer at 500 Hz)
  - PMSM/BLDC back-EMF torque-speed dropoff (tau tapers toward 0 near max_dq)
  - Operator safety slew-rate clamp (|du| <= 0.25 per 2 ms tick)
  - Realistic Unitree G1 sensors (no magic 12-limb mocap gyros/quats):
      * Stream 1 (`body`, `./stream_body`): dual factory IMUs (pelvis + torso
        quat/gyro), VIO base pos/vel, 14 anonymous shuffled 3D overhead-camera
        marker positions `cam` (+-2 mm noise), and per-link ground contact `fn`
      * Stream 2 (`motors`, `./stream_motors`): 29 anonymous shuffled motors
        with q, dq, u, actual tau (Nm), max_tau, max_dq, q_min, q_max
  - Hardware fall/impact wear & 5 s limp inspection cool-down (ZERO human resets)
  - Same progressive arena: stand -> walk -> obstacle_1 -> obstacle_2 -> 10m sprint PR
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import mmap
import os
import random
import socket
import struct
import sys
import threading
import time

import mujoco
import numpy as np

from model import (
    JOINT_NAMES,
    MAX_DQ_MAP,
    OBSTACLES,
    SPRINT_FINISH_X,
    SPRINT_LANE_Y,
    SPRINT_START_X,
    TRACKED_BODIES,
    build_arena_xml,
)

HZ = 500
N_BODIES = len(TRACKED_BODIES)
N_MOTORS = len(JOINT_NAMES)
LATENCY_TICKS = 3  # 6 ms transport latency at 500 Hz
MAX_SLEW_PER_TICK = 0.25  # max |du| per 2 ms tick (operator safety frame)
FALL_COOLDOWN_S = 5.0  # limp hardware inspection pause after a fall (no stand-up reset!)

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


RETINA_MAGIC = 0x41544552  # "RETA"
RETINA_HDR_FMT = "<IIQIIIIQ24s"
RETINA_HDR_SIZE = struct.calcsize(RETINA_HDR_FMT)


class RetinaRenderer:
    """Off-loop MuJoCo tracking camera writing top-down RGB24 frames into a shared-memory file."""

    def __init__(
        self,
        model: mujoco.MjModel,
        init_qpos: np.ndarray,
        path: str,
        state_path: str = "",
        width: int = 480,
        height: int = 360,
        hz: float = 15.0,
    ):
        self.model = model
        self.path = path
        self.state_path = state_path or path
        self.w = int(width)
        self.h = int(height)
        self.hz = max(1.0, float(hz))
        self.seq = 0
        self._lock = threading.Lock()
        self._qpos = np.array(init_qpos, dtype=np.float64, copy=True)
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._err: BaseException | None = None
        self._t0 = time.monotonic()

        total_bytes = RETINA_HDR_SIZE + self.w * self.h * 3
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
        os.fchmod(fd, 0o644)
        os.ftruncate(fd, total_bytes)
        self._mm = mmap.mmap(fd, total_bytes, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        os.close(fd)

        self._thread = threading.Thread(target=self._run, name="g1-retina", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=15.0)
        if self._err is not None:
            raise RuntimeError(f"RetinaRenderer failed to initialize: {self._err}") from self._err

    def update_qpos(self, qpos: np.ndarray) -> None:
        with self._lock:
            np.copyto(self._qpos, qpos)

    def _render_once(self, rdata: mujoco.MjData, renderer: mujoco.Renderer) -> None:
        with self._lock:
            np.copyto(rdata.qpos, self._qpos)
        mujoco.mj_kinematics(self.model, rdata)
        mujoco.mj_comPos(self.model, rdata)
        mujoco.mj_camlight(self.model, rdata)
        renderer.update_scene(rdata, camera="track")
        rgb = renderer.render()
        raw = rgb.tobytes()
        nseq = self.seq + 1
        t_ms = int((time.monotonic() - self._t0) * 1000.0)
        self._mm[RETINA_HDR_SIZE : RETINA_HDR_SIZE + len(raw)] = raw
        self._mm[:RETINA_HDR_SIZE] = struct.pack(
            RETINA_HDR_FMT, RETINA_MAGIC, 1, nseq, self.w, self.h, 3, 0, t_ms, b"\x00" * 24
        )
        self.seq = nseq

    def _run(self) -> None:
        renderer: mujoco.Renderer | None = None
        try:
            rdata = mujoco.MjData(self.model)
            renderer = mujoco.Renderer(self.model, height=self.h, width=self.w)
            self._render_once(rdata, renderer)
            self._ready.set()
            period = 1.0 / self.hz
            while not self._stop.is_set():
                t0 = time.monotonic()
                self._render_once(rdata, renderer)
                rem = period - (time.monotonic() - t0)
                if rem > 0:
                    self._stop.wait(rem)
        except BaseException as exc:
            self._err = exc
            self._ready.set()
        finally:
            if renderer is not None:
                try:
                    renderer.close()
                except Exception:
                    pass

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        try:
            self._mm.close()
        except Exception:
            pass
        try:
            if os.path.exists(self.path):
                os.unlink(self.path)
        except OSError:
            pass


class UnitreeG1World:
    def __init__(
        self,
        seed: int,
        total_s: float,
        start_pose: str = "supine",
        shuffle: bool = True,
        watchdog_ms: float = 200.0,
        traj_path: str = "",
        retina_path: str = "",
        retina_state_path: str = "",
        retina_w: int = 480,
        retina_h: int = 360,
        retina_hz: float = 15.0,
    ):
        self.seed = seed
        self.total = int(total_s * HZ)
        self.start_pose = start_pose
        self.shuffle = shuffle
        self.watchdog_s = watchdog_ms / 1000.0
        self.rng = random.Random(seed * 7919 + 29)
        self.noise = random.Random(seed * 104729 + 43)

        xml_path = build_arena_xml()
        self.model = mujoco.MjModel.from_xml_path(str(xml_path))
        self.data = mujoco.MjData(self.model)

        self._canon_body_ids = [
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, name)
            for name in TRACKED_BODIES
        ]
        self._pelvis_id = self._canon_body_ids[0]
        self._torso_id = self._canon_body_ids[1]
        self._floor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self._obs_geom_ids = {
            mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, f"obstacle_{o['id']}")
            for o in OBSTACLES
        }

        # Map every body in the kinematic tree to its nearest tracked ancestor for contact aggregation
        self._body_to_tracked_canon: dict[int, int] = {}
        canon_set = {bid: i for i, bid in enumerate(self._canon_body_ids)}
        for bid in range(1, self.model.nbody):
            cur = bid
            while cur > 0 and cur not in canon_set:
                cur = int(self.model.body_parentid[cur])
            if cur in canon_set:
                self._body_to_tracked_canon[bid] = canon_set[cur]

        # Deterministic anonymous permutations (same seed = identical shuffle for both A/B arms!)
        self.body_perm = list(range(N_BODIES))
        self.motor_perm = list(range(N_MOTORS))
        if shuffle:
            self.rng.shuffle(self.body_perm)
            self.rng.shuffle(self.motor_perm)

        self.exposed_body_ids = [self._canon_body_ids[i] for i in self.body_perm]
        self._canon_to_exposed_body = {canon_i: exp_i for exp_i, canon_i in enumerate(self.body_perm)}

        # Resolve exact MuJoCo actuator/joint/qpos/dof indices in exposed order
        self._exposed_act_ids = [self.motor_perm[i] for i in range(N_MOTORS)]
        self._exposed_jnt_ids = [int(self.model.actuator_trnid[aid, 0]) for aid in self._exposed_act_ids]
        self._exposed_qpos_adrs = [int(self.model.jnt_qposadr[jid]) for jid in self._exposed_jnt_ids]
        self._exposed_dof_adrs = [int(self.model.jnt_dofadr[jid]) for jid in self._exposed_jnt_ids]

        self.max_tau = [round(float(self.model.actuator_gear[aid, 0]), 2) for aid in self._exposed_act_ids]
        self.max_dq = [round(float(MAX_DQ_MAP[JOINT_NAMES[self.motor_perm[i]]]), 2) for i in range(N_MOTORS)]
        self.q_min = []
        self.q_max = []
        for jid in self._exposed_jnt_ids:
            lo, hi = self.model.jnt_range[jid]
            self.q_min.append(round(float(lo), 4))
            self.q_max.append(round(float(hi), 4))

        self._vel_buf = np.zeros(6, dtype=np.float64)
        self._cforce_buf = np.zeros(6, dtype=np.float64)

        # Control, 6 ms latency queue, and operator safety state
        self.t = 0
        self.u_latest = [0.0] * N_MOTORS
        self.cmd_queue: collections.deque[list[float]] = collections.deque(
            [[0.0] * N_MOTORS for _ in range(LATENCY_TICKS)], maxlen=LATENCY_TICKS
        )
        self.u_slewed = [0.0] * N_MOTORS
        self.applied_u_exposed = [0.0] * N_MOTORS
        self.last_cmd_wall = -1e9
        self.limp = True

        # Hardware wear & fall cool-down
        self.cooldown_until = -1
        self.wear_pct = 0.0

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

        # Sprint state machine
        self.sprint_state = "idle"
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
            "slew_clamps": 0,
            "fresh_cmd_ticks": 0,
            "connected_ticks": 0,
            "torque_sq": 0.0,
            "bad_cmds": 0,
            "nan_guards": 0,
        }
        self._obs_hit_cooldown = 0

        self._traj_fh = open(traj_path, "wb") if traj_path else None
        if self._traj_fh is not None:
            self._traj_fh.write(struct.pack("<8sii", b"G1__TRJ1", self.model.nq, 25))

        self.minutes: list[dict] = []
        self._cur_min = self._new_min(0)
        self._drop_flat_on_floor()

        self._retina: RetinaRenderer | None = None
        if retina_path:
            self._retina = RetinaRenderer(
                self.model,
                self.data.qpos,
                retina_path,
                state_path=retina_state_path or retina_path,
                width=retina_w,
                height=retina_h,
                hz=retina_hz,
            )

    def _new_min(self, t: int) -> dict:
        return {
            "min": t // (60 * HZ),
            "stage": STAGE_TARGETS[self.stage_idx][0],
            "upright_s": 0.0,
            "max_com_z": 0.0,
            "max_x": 0.0,
            "falls": 0,
            "recoveries": 0,
            "wear_pct": round(self.wear_pct, 1),
            "fresh_cmd_pct": 0.0,
            "_fresh": 0,
            "_n": 0,
        }

    def _drop_flat_on_floor(self) -> None:
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[0] = 0.0
        self.data.qpos[1] = 0.0
        self.data.qpos[2] = 0.22
        if self.start_pose == "prone":
            self.data.qpos[3:7] = [math.cos(math.pi / 4), 0.0, math.sin(math.pi / 4), 0.0]
        else:
            self.data.qpos[3:7] = [math.cos(-math.pi / 4), 0.0, math.sin(-math.pi / 4), 0.0]
        for jid in range(1, self.model.njnt):
            lo, hi = self.model.jnt_range[jid]
            qadr = int(self.model.jnt_qposadr[jid])
            v = self.noise.gauss(0.0, 0.02)
            self.data.qpos[qadr] = max(lo + 0.02, min(hi - 0.02, v))
        self.data.ctrl[:] = 0.0
        mujoco.mj_forward(self.model, self.data)
        for _ in range(2500):
            mujoco.mj_step(self.model, self.data)
        self.data.qvel[:] = 0.0
        cx, cy = float(self.data.qpos[0]), float(self.data.qpos[1])
        self.data.qpos[0] -= cx
        self.data.qpos[1] -= cy
        mujoco.mj_forward(self.model, self.data)

    def _com_pos_vel(self) -> tuple[list[float], list[float]]:
        com = self.data.subtree_com[self._pelvis_id]
        vx, vy, vz = float(self.data.qvel[0]), float(self.data.qvel[1]), float(self.data.qvel[2])
        return [float(com[0]), float(com[1]), float(com[2])], [vx, vy, vz]

    def _is_upright(self) -> tuple[bool, float, float]:
        pz = float(self.data.xpos[self._pelvis_id][2])
        p_up = float(self.data.xmat[self._pelvis_id][8])
        t_up = float(self.data.xmat[self._torso_id][8])
        # Unitree G1 standing pelvis height is 0.793 m; require >= 0.68 m and both pelvis & torso upright
        ok = pz >= 0.68 and p_up >= 0.85 and t_up >= 0.80
        return ok, pz, min(p_up, t_up)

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
                canon_i = self._body_to_tracked_canon.get(bid)
                if canon_i is not None:
                    exp_i = self._canon_to_exposed_body[canon_i]
                    mujoco.mj_contactForce(self.model, self.data, i, self._cforce_buf)
                    fn[exp_i] += abs(float(self._cforce_buf[0]))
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
        self.u_latest = clamped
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
            if self.upright_streak >= HZ:
                self.was_upright_stable = True
                if self.fallen_state and self.ever_stood:
                    self.stats["recoveries"] += 1
                    m["recoveries"] += 1
                self.ever_stood = True
                self.fallen_state = False
        else:
            self.upright_streak = 0
            if pz < 0.42 and self.was_upright_stable and not self.fallen_state:
                self.stats["falls"] += 1
                m["falls"] += 1
                self.fallen_state = True
                self.was_upright_stable = False
                # Real hardware fall penalty: impact wear + 5s inspection cool-down (NO human reset!)
                spd = math.sqrt(vel[0] * vel[0] + vel[1] * vel[1] + vel[2] * vel[2])
                self.wear_pct = round(self.wear_pct + 2.0 + min(3.0, 0.8 * spd), 2)
                self.cooldown_until = self.t + int(FALL_COOLDOWN_S * HZ)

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

        # 6 ms transport latency FIFO: enqueue newest command, dequeue command from 3 ticks ago
        raw_in = self.u_latest if fresh else [0.0] * N_MOTORS
        delayed = self.cmd_queue[0]
        self.cmd_queue.append(list(raw_in))

        in_cooldown = self.t < self.cooldown_until
        if in_cooldown:
            u_eff = [0.0] * N_MOTORS
            self.u_slewed = [0.0] * N_MOTORS
        else:
            # Operator safety slew-rate clamp
            clamped_any = False
            u_eff = [0.0] * N_MOTORS
            for i in range(N_MOTORS):
                du = delayed[i] - self.u_slewed[i]
                if du > MAX_SLEW_PER_TICK:
                    du = MAX_SLEW_PER_TICK
                    clamped_any = True
                elif du < -MAX_SLEW_PER_TICK:
                    du = -MAX_SLEW_PER_TICK
                    clamped_any = True
                self.u_slewed[i] += du
                u_eff[i] = self.u_slewed[i]
            if clamped_any:
                st["slew_clamps"] += 1
        self.applied_u_exposed = u_eff

        # Apply BLDC back-EMF torque-speed curve + mild realistic 1.5% motor noise
        g = self.noise.gauss
        qv = self.data.qvel
        for exp_i in range(N_MOTORS):
            aid = self._exposed_act_ids[exp_i]
            dadr = self._exposed_dof_adrs[exp_i]
            cmd = u_eff[exp_i]
            if cmd != 0.0:
                dq = float(qv[dadr])
                max_dq = self.max_dq[exp_i]
                # Motoring tapers linearly toward 0 at no-load speed; braking keeps full torque
                same_dir = cmd * dq > 0.0
                emf_scale = max(0.0, 1.0 - abs(dq) / max_dq) if same_dir else 1.0
                noisy = cmd * emf_scale * (1.0 + g(0.0, 0.015)) + g(0.0, 0.002)
                self.data.ctrl[aid] = max(-1.0, min(1.0, noisy))
            else:
                self.data.ctrl[aid] = 0.0

        mujoco.mj_step(self.model, self.data)
        mujoco.mj_step(self.model, self.data)
        st["torque_sq"] += sum(v * v for v in u_eff) / N_MOTORS

        if not np.all(np.isfinite(self.data.qpos)) or not np.all(np.isfinite(self.data.qvel)):
            st["nan_guards"] += 1
            self._drop_flat_on_floor()

        com, vel = self._com_pos_vel()
        upright, pz, _ = self._is_upright()
        _, hit_obs = self._ground_contacts()
        if hit_obs and self._obs_hit_cooldown <= 0:
            st["obstacle_hits"] += 1
            self._obs_hit_cooldown = HZ
        elif self._obs_hit_cooldown > 0:
            self._obs_hit_cooldown -= 1

        self._update_stages(upright, pz, com, vel)

        if self._traj_fh is not None and (self.t % (HZ // 25) == 0):
            self._traj_fh.write(self.data.qpos.astype(np.float32).tobytes())

        self.t += 1
        if self._retina is not None and (self.t % 10 == 0):
            self._retina.update_qpos(self.data.qpos)
        if self.t % (60 * HZ) == 0 or self.t == self.total:
            m["stage"] = STAGE_TARGETS[self.stage_idx][0]
            m["fresh_cmd_pct"] = round(100.0 * m["_fresh"] / max(1, m["_n"]), 1)
            m["upright_s"] = round(m["upright_s"], 1)
            m["max_com_z"] = round(m["max_com_z"], 3)
            m["max_x"] = round(m["max_x"], 2)
            m["wear_pct"] = round(self.wear_pct, 1)
            self.minutes.append({k: v for k, v in m.items() if not k.startswith("_")})
            self._cur_min = self._new_min(self.t)

    def _build_streams(self) -> tuple[dict, dict, dict]:
        g = self.noise.gauss
        r4 = lambda v: round(v, 4)
        r3 = lambda v: round(v, 3)

        # Dual factory IMUs (pelvis + torso) + VIO base pose/vel
        pq = self.data.xquat[self._pelvis_id]
        tq = self.data.xquat[self._torso_id]
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self._pelvis_id, self._vel_buf, 0)
        pw = [r4(float(self._vel_buf[0]) + g(0, 0.005)), r4(float(self._vel_buf[1]) + g(0, 0.005)), r4(float(self._vel_buf[2]) + g(0, 0.005))]
        pv = [r4(float(self._vel_buf[3]) + g(0, 0.006)), r4(float(self._vel_buf[4]) + g(0, 0.006)), r4(float(self._vel_buf[5]) + g(0, 0.006))]
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self._torso_id, self._vel_buf, 0)
        tw = [r4(float(self._vel_buf[0]) + g(0, 0.005)), r4(float(self._vel_buf[1]) + g(0, 0.005)), r4(float(self._vel_buf[2]) + g(0, 0.005))]
        pp = self.data.xpos[self._pelvis_id]
        imu = {
            "pos": [r4(float(pp[0]) + g(0, 0.002)), r4(float(pp[1]) + g(0, 0.002)), r4(float(pp[2]) + g(0, 0.002))],
            "vel": pv,
            "pelvis_q": _normalize_quat(float(pq[0]) + g(0, 0.001), float(pq[1]) + g(0, 0.001), float(pq[2]) + g(0, 0.001), float(pq[3]) + g(0, 0.001)),
            "pelvis_w": pw,
            "torso_q": _normalize_quat(float(tq[0]) + g(0, 0.001), float(tq[1]) + g(0, 0.001), float(tq[2]) + g(0, 0.001), float(tq[3]) + g(0, 0.001)),
            "torso_w": tw,
        }

        # Overhead calibration camera: 3D marker positions ONLY (14 anonymous shuffled links, +-2mm noise)
        fn, _ = self._ground_contacts()
        cam_p = []
        lfn = []
        for idx, bid in enumerate(self.exposed_body_ids):
            pos = self.data.xpos[bid]
            cam_p.append([r4(float(pos[0]) + g(0, 0.002)), r4(float(pos[1]) + g(0, 0.002)), r4(float(pos[2]) + g(0, 0.002))])
            fval = fn[idx]
            lfn.append(round(max(0.0, fval + (g(0, 0.8) if fval > 0.1 else 0.0)), 1))

        body = {"imu": imu, "cam_p": cam_p, "fn": lfn}

        mq, mdq, mu, mtau = [], [], [], []
        qp, qv, qa = self.data.qpos, self.data.qvel, self.data.qfrc_actuator
        for exp_i in range(N_MOTORS):
            qadr = self._exposed_qpos_adrs[exp_i]
            dadr = self._exposed_dof_adrs[exp_i]
            mq.append(r4(float(qp[qadr]) + g(0, 0.0015)))
            mdq.append(r4(float(qv[dadr]) + g(0, 0.008)))
            mu.append(r4(self.applied_u_exposed[exp_i]))
            mtau.append(round(float(qa[dadr]) + g(0, 0.25), 2))

        motors = {
            "q": mq,
            "dq": mdq,
            "u": mu,
            "tau": mtau,
            "max_tau": self.max_tau,
            "max_dq": self.max_dq,
            "q_min": self.q_min,
            "q_max": self.q_max,
        }

        com, vel = self._com_pos_vel()
        upright, _, up_z = self._is_upright()
        stage_name, target, _ = STAGE_TARGETS[self.stage_idx]
        if stage_name == "sprint":
            target = (SPRINT_FINISH_X + 0.5, 0.0) if self.sprint_state in ("armed", "running") else (SPRINT_START_X - 0.8, 0.0)
        dist = math.hypot(target[0] - com[0], target[1] - com[1])
        sprint_cur_s = round((self.t - self.sprint_start_t) / HZ, 3) if self.sprint_state == "running" else 0.0
        cd_s = round(max(0.0, (self.cooldown_until - self.t) / HZ), 2)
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
            "hw": {
                "latency_ms": round(LATENCY_TICKS * 1000.0 / HZ, 1),
                "cooldown_s": cd_s,
                "wear_pct": round(self.wear_pct, 1),
                "falls": self.stats["falls"],
            },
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
        return body, motors, task

    def obs_bundle(self) -> tuple[dict, dict, dict]:
        body, motors, task = self._build_streams()
        t_s = round(self.t / HZ, 4)
        combined = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "body": body, "motors": motors, "task": task}
        if self._retina is not None:
            combined["retina"] = self._retina.state_path
            combined["w"] = self._retina.w
            combined["h"] = self._retina.h
            combined["seq"] = self._retina.seq
        body_only = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "body": body}
        motors_only = {"t": self.t, "time_s": t_s, "dt": 1.0 / HZ, "motors": motors}
        return combined, body_only, motors_only

    def summary(self) -> dict:
        st = dict(self.stats)
        n = max(1, self.t)
        com, _ = self._com_pos_vel()
        upright, _, up_z = self._is_upright()
        return {
            "robot": "unitree_g1_29dof",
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
            "wear_pct": round(self.wear_pct, 1),
            "cooldown_s": round(max(0.0, (self.cooldown_until - self.t) / HZ), 2),
            "slew_clamps": st["slew_clamps"],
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
            "ground_truth_map": {
                "body_id_to_name": [TRACKED_BODIES[i] for i in self.body_perm],
                "motor_id_to_name": [JOINT_NAMES[i] for i in self.motor_perm],
            },
        }

    def close(self) -> None:
        if self._retina is not None:
            self._retina.close()
            self._retina = None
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
    w: UnitreeG1World,
    sock_path: str,
    ready: str,
    summary_out: str,
    live_out: str = "",
    observe_sock_path: str = "",
    body_sock_path: str = "",
    motors_sock_path: str = "",
) -> dict:
    srv = _make_server(sock_path, 4)
    obs_srv = _make_server(observe_sock_path, 16) if observe_sock_path else None
    body_srv = _make_server(body_sock_path, 16) if body_sock_path else None
    motors_srv = _make_server(motors_sock_path, 16) if motors_sock_path else None

    observers: list[tuple[socket.socket, bytes]] = []
    body_obs: list[tuple[socket.socket, bytes]] = []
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
            _accept_observers(body_srv, body_obs)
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

            if client is not None or observers or body_obs or motors_obs:
                combined, body_only, motors_only = w.obs_bundle()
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
                if body_obs:
                    b_line = (json.dumps(body_only, separators=(",", ":")) + "\n").encode()
                    body_obs = _broadcast(body_obs, b_line)
                if motors_obs:
                    m_line = (json.dumps(motors_only, separators=(",", ":")) + "\n").encode()
                    motors_obs = _broadcast(motors_obs, m_line)
    finally:
        w.close()
        if client is not None:
            client.close()
        for group in (observers, body_obs, motors_obs):
            for oc, _ in group:
                oc.close()
        for s_obj, sp in (
            (srv, sock_path),
            (obs_srv, observe_sock_path),
            (body_srv, body_sock_path),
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
    p.add_argument("--duration-s", type=float, default=21600.0)
    p.add_argument("--start-pose", choices=["supine", "prone"], default="supine")
    p.add_argument("--shuffle", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--watchdog-ms", type=float, default=200.0)
    p.add_argument("--listen", required=True)
    p.add_argument("--observe-listen", default="")
    p.add_argument("--body-listen", default="")
    p.add_argument("--motors-listen", default="")
    p.add_argument("--ready-file", default="")
    p.add_argument("--summary-out", default="")
    p.add_argument("--traj-out", default="")
    p.add_argument("--retina", default="")
    p.add_argument("--retina-state-path", default="")
    p.add_argument("--retina-w", type=int, default=480)
    p.add_argument("--retina-h", type=int, default=360)
    p.add_argument("--retina-hz", type=float, default=15.0)
    a = p.parse_args()
    w = UnitreeG1World(
        seed=a.seed,
        total_s=a.duration_s,
        start_pose=a.start_pose,
        shuffle=a.shuffle,
        watchdog_ms=a.watchdog_ms,
        traj_path=a.traj_out,
        retina_path=a.retina,
        retina_state_path=a.retina_state_path,
        retina_w=a.retina_w,
        retina_h=a.retina_h,
        retina_hz=a.retina_hz,
    )
    live_out = os.path.join(os.path.dirname(a.summary_out), "world_live.json") if a.summary_out else ""
    serve(
        w,
        a.listen,
        a.ready_file,
        a.summary_out,
        live_out=live_out,
        observe_sock_path=a.observe_listen,
        body_sock_path=a.body_listen,
        motors_sock_path=a.motors_listen,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
