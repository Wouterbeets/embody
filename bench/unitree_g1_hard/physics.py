#!/usr/bin/env python3
"""Hardest full 29-DOF Unitree G1 500 Hz MuJoCo world with real hardware motor noise.

Built directly on the official MuJoCo Menagerie 29-DOF Unitree G1 (`g1_arena.xml`),
adding per-motor non-idealities across all 29 actuators:
  - Per-motor factory gain spread (0.78..1.18) + asymmetric leg degradation
  - Continuous winding thermal derating (heat integrates u^2, derates up to 45%)
  - Stiction deadband (|u| < 0.02..0.045) + PMSM cogging torque ripple sin(6*q + phi)
  - Colored Ornstein-Uhlenbeck (tau=40ms) + white torque noise + zero-torque bias
  - PMSM/BLDC back-EMF torque-speed dropoff + operator slew-rate clamp (|du|<=0.25)
  - Stochastic DDS/Ethernet latency jitter (2..5 ticks = 4..10 ms) + packet drops
  - Dual-IMU pitch/roll bias drift + gyro noise + 12-bit encoder quantization
  - Escalating disturbances (asymmetric knee/ankle weak leg, IMU bias, +6 kg payload,
    slippery floor, lateral/sagittal shoves) + mid-run Firmware v2.0 schema break.

Runs over embody's stdio world protocol (one JSON state line out, one act line in per 2ms tick).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import select
import sys
import time
from pathlib import Path

import mujoco
import numpy as np

G1_DIR = Path(__file__).resolve().parent.parent / "unitree_g1"
sys.path.insert(0, str(G1_DIR))

from model import JOINT_NAMES, MAX_DQ_MAP, MAX_TAU_MAP, build_arena_xml  # noqa: E402

HZ = 500
N_MOTORS = len(JOINT_NAMES)  # 29
MAX_SLEW = 0.25
RESET_TICKS = int(1.5 * HZ)  # 1.5s tech reset on fall (counts as fall + downtime)
HOLD_MAX_TICKS = 3  # zero torques if >3 consecutive ticks have no fresh command

# Athletic crouched standing pose for all 29 Unitree G1 joints
Q0 = np.zeros(N_MOTORS, dtype=np.float64)
Q0[0] = -0.20; Q0[3] = 0.40; Q0[4] = -0.20     # left hip_pitch, knee, ankle_pitch
Q0[6] = -0.20; Q0[9] = 0.40; Q0[10] = -0.20    # right hip_pitch, knee, ankle_pitch
Q0[14] = 0.04                                   # slight athletic forward lean over G1 mid-foot (+3.5 cm)
Q0[16] = 0.25; Q0[18] = 0.55                    # left shoulder_roll, elbow
Q0[23] = -0.25; Q0[25] = 0.55                   # right shoulder_roll, elbow


def quat_rpy(q: np.ndarray) -> tuple[float, float, float]:
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    s = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(s)
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return roll, pitch, yaw


def build_schedule(seed: int, total_ticks: int) -> list[dict]:
    rng = random.Random(seed * 10007 + 31)
    half = total_ticks // 2
    s1 = int(total_ticks * 0.16)   # ~10s on 60s run
    s2 = int(total_ticks * 0.33)   # ~20s
    s3 = int(total_ticks * 0.42)   # ~25s
    leg = rng.choice([0, 1])       # 0 = left leg, 1 = right leg
    sign_p = rng.choice([-1.0, 1.0])
    sign_r = -sign_p
    return [
        {"t": 0, "kind": "weak_leg", "leg": leg, "gain": round(rng.uniform(0.50, 0.58), 3), "heal_t": s1},
        {"t": s1, "kind": "imu_bias", "pitch": round(sign_p * 0.145, 4), "roll": round(sign_r * 0.095, 4), "heal_t": s2},
        {"t": s2, "kind": "payload_ice", "mass_kg": 6.5, "fric": 0.28, "heal_t": half},
        {"t": s3, "kind": "shove", "fx": round(sign_p * 72.0, 1), "fy": round(sign_r * 58.0, 1), "dur": 55},
        {"t": half, "kind": "firmware", "version": 2},
    ]


class HardUnitreeG1:
    """Real-hardware-noise 29-DOF Unitree G1 MuJoCo physics engine."""

    def __init__(self, seed: int, seconds: float):
        self.seed = int(seed)
        self.total_ticks = max(200, int(round(seconds * HZ)))
        self.schedule = build_schedule(self.seed, self.total_ticks)

        # Independent RNG streams so divergent falls never shift motor/sensor noise draws
        self.motor_rng = random.Random(seed * 31337 + 1)
        self.sensor_rng = random.Random(seed * 31337 + 2)
        self.reset_rng = random.Random(seed * 31337 + 3)

        xml_path = build_arena_xml()
        self.model = mujoco.MjModel.from_xml_path(str(xml_path))
        self.data = mujoco.MjData(self.model)

        self.q_adrs = [self.model.jnt_qposadr[mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, j)] for j in JOINT_NAMES]
        self.v_adrs = [self.model.jnt_dofadr[mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, j)] for j in JOINT_NAMES]
        self.a_ids = [mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_ACTUATOR, j) for j in JOINT_NAMES]
        self.max_dq = np.array([MAX_DQ_MAP[j] for j in JOINT_NAMES], dtype=np.float64)
        self.max_tau = np.array([MAX_TAU_MAP[j] for j in JOINT_NAMES], dtype=np.float64)

        self.pelvis_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "pelvis")
        self.torso_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "torso_link")
        self.lfoot_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "left_ankle_roll_link")
        self.rfoot_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "right_ankle_roll_link")
        self.floor_gid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self.base_torso_mass = float(self.model.body_mass[self.torso_id])
        self.base_floor_fric = self.model.geom_friction[self.floor_gid].copy()

        # Hidden per-motor real hardware parameters across all 29 actuators
        self.factory_gain = np.array([self.motor_rng.uniform(0.75, 1.18) for _ in range(N_MOTORS)], dtype=np.float64)
        self.deadband = np.array([self.motor_rng.uniform(0.012, 0.028) for _ in range(N_MOTORS)], dtype=np.float64)
        self.cogging_amp = np.array([self.motor_rng.uniform(0.006, 0.014) for _ in range(N_MOTORS)], dtype=np.float64)
        self.cogging_phi = np.array([self.motor_rng.uniform(0.0, 2.0 * math.pi) for _ in range(N_MOTORS)], dtype=np.float64)
        self.zero_bias = np.array([self.motor_rng.uniform(-0.026, 0.026) for _ in range(N_MOTORS)], dtype=np.float64)
        self.ou_state = np.zeros(N_MOTORS, dtype=np.float64)
        self.heat = np.zeros(N_MOTORS, dtype=np.float64)  # 0.0..1.0 thermal load
        self.last_delivered_t = -1

        # Variable DDS latency ring buffer (supports 2..5 ticks jitter)
        self.cmd_fifo: collections.deque[np.ndarray] = collections.deque(
            [np.zeros(N_MOTORS, dtype=np.float64) for _ in range(5)], maxlen=5
        )
        self.u_slewed = np.zeros(N_MOTORS, dtype=np.float64)
        self.last_cmd = np.zeros(N_MOTORS, dtype=np.float64)
        self.held_ticks = 0
        self.vel_buf = np.zeros(6, dtype=np.float64)

        # Runtime state & counters
        self.t = 0
        self.down_until = 0
        self.falls = 0
        self.resets = 0
        self.upright_ticks = 0
        self.pre_up_ticks = 0
        self.post_up_ticks = 0
        self.tilt_sum = 0.0
        self.torque_sq_sum = 0.0
        self.max_heat = 0.0
        self.bad_cmds = 0
        self.dropped_pkts = 0
        self.repair_tick: int | None = None
        self.last_echo = {"version": 0, "origin": 0, "upright": True, "tilt": 0.0, "sample": None, "startup": True}
        self.windows: list[dict] = []
        self._win = self._new_window(0)
        self._reset_pose(startup=True)

    def _new_window(self, start_t: int) -> dict:
        return {"t": start_t, "up": 0, "tilt_sum": 0.0, "n": 0, "tuned": 0, "valid": 0, "falls": self.falls, "heat": 0.0}

    def _reset_pose(self, startup: bool = False) -> None:
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[2] = 0.785
        for i, qa in enumerate(self.q_adrs):
            jitter = 0.0 if startup else self.reset_rng.gauss(0.0, 0.012)
            self.data.qpos[qa] = Q0[i] + jitter
        mujoco.mj_forward(self.model, self.data)
        self.u_slewed[:] = 0.0
        self.last_cmd[:] = 0.0
        self.cmd_fifo = collections.deque([np.zeros(N_MOTORS, dtype=np.float64) for _ in range(5)], maxlen=5)
        self.held_ticks = 0

    def _active_faults(self) -> dict:
        out = {
            "weak_leg": None,
            "weak_gain": 1.0,
            "imu_pitch": 0.0,
            "imu_roll": 0.0,
            "mass_kg": 0.0,
            "fric": float(self.base_floor_fric[0]),
            "shove": (0.0, 0.0),
            "firmware": 1,
        }
        t = self.t
        for ev in self.schedule:
            k = ev["kind"]
            if k == "weak_leg" and ev["t"] <= t < ev["heal_t"]:
                out["weak_leg"] = ev["leg"]
                out["weak_gain"] = ev["gain"]
            elif k == "imu_bias" and ev["t"] <= t < ev["heal_t"]:
                out["imu_pitch"] = ev["pitch"]
                out["imu_roll"] = ev["roll"]
            elif k == "payload_ice" and ev["t"] <= t < ev["heal_t"]:
                out["mass_kg"] = ev["mass_kg"]
                out["fric"] = ev["fric"]
            elif k == "shove" and ev["t"] <= t < ev["t"] + ev["dur"]:
                out["shove"] = (ev["fx"], ev["fy"])
            elif k == "firmware" and t >= ev["t"]:
                out["firmware"] = ev["version"]
        return out

    def _is_upright(self) -> tuple[bool, float, float, float]:
        pz = float(self.data.xpos[self.pelvis_id][2])
        roll, pitch, yaw = quat_rpy(self.data.xquat[self.pelvis_id])
        up = (self.t >= self.down_until) and (pz >= 0.56) and (abs(roll) < 0.58) and (abs(pitch) < 0.58)
        return up, pz, roll, pitch

    def observe(self) -> dict:
        f = self._active_faults()
        g = self.sensor_rng.gauss
        up, pz, true_roll, true_pitch = self._is_upright()
        _, _, true_yaw = quat_rpy(self.data.xquat[self.pelvis_id])
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self.pelvis_id, self.vel_buf, 0)
        wx = float(self.vel_buf[0]) + g(0.0, 0.018)
        wy = float(self.vel_buf[1]) + g(0.0, 0.018)
        wz = float(self.vel_buf[2]) + g(0.0, 0.015)
        vx = float(self.vel_buf[3]) + g(0.0, 0.012)
        vy = float(self.vel_buf[4]) + g(0.0, 0.012)
        vz = float(self.vel_buf[5]) + g(0.0, 0.012)

        # Dual-IMU bias injection + sensor noise
        roll = true_roll + f["imu_roll"] + g(0.0, 0.004)
        pitch = true_pitch + f["imu_pitch"] + g(0.0, 0.004)
        yaw = true_yaw + g(0.0, 0.004)

        # 12-bit encoder quantization + velocity noise + noisy PMSM phase-current torque sensor (Nm)
        step_q = (2.0 * math.pi) / 4096.0
        q = [round(round((float(self.data.qpos[qa]) + g(0.0, 0.0015)) / step_q) * step_q, 4) for qa in self.q_adrs]
        dq = [round(float(self.data.qvel[va]) + g(0.0, 0.015), 4) for va in self.v_adrs]
        tau_meas = [round(float(self.data.qfrc_actuator[va]) + g(0.0, 0.35), 3) for va in self.v_adrs]

        com = self.data.subtree_com[self.pelvis_id]
        mid = 0.5 * (self.data.xpos[self.lfoot_id] + self.data.xpos[self.rfoot_id])
        dx = round(float(com[0] - mid[0]) + g(0.0, 0.003), 4)
        dy = round(float(com[1] - mid[1]) + g(0.0, 0.003), 4)
        pos = [round(float(self.data.xpos[self.pelvis_id][k]) + g(0.0, 0.003), 4) for k in range(3)]
        status = "ok" if up else "down"

        # Dynamic athletic squat target phase (continuous load so thermal/noise bites!)
        phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * 0.35 * (self.t / HZ)))
        squat = round(0.055 * phase, 4)

        if f["firmware"] == 1:
            return {
                "t": self.t,
                "fw": 1,
                "status": status,
                "squat": squat,
                "pos": pos,
                "vel": [round(vx, 4), round(vy, 4), round(vz, 4)],
                "rpy": [round(roll, 4), round(pitch, 4), round(yaw, 4)],
                "gyro": [round(wx, 4), round(wy, 4), round(wz, 4)],
                "com_rel": [dx, dy],
                "q": q,
                "dq": dq,
                "tau": tau_meas,
                "u_applied": [round(float(x), 4) for x in self.u_slewed],
                "echo": self.last_echo,
            }

        # Firmware v2.0 breaking nested schema (no top-level q/dq/rpy/gyro/com_rel/status!)
        return {
            "t": self.t,
            "fw": "2.0",
            "squat": squat,
            "telemetry": {
                "state": status,
                "imu": {
                    "euler": [round(roll, 4), round(pitch, 4), round(yaw, 4)],
                    "omega": [round(wx, 4), round(wy, 4), round(wz, 4)],
                },
                "base": {
                    "xyz": pos,
                    "vxyz": [round(vx, 4), round(vy, 4), round(vz, 4)],
                    "com_offset": [dx, dy],
                },
                "actuators": {
                    "pos": q,
                    "vel": dq,
                    "torque": tau_meas,
                    "cmd": [round(float(x), 4) for x in self.u_slewed],
                },
            },
            "echo": self.last_echo,
        }

    def step(self, act: dict | None) -> None:
        f = self._active_faults()
        # Apply dynamic payload & floor friction
        self.model.body_mass[self.torso_id] = self.base_torso_mass + f["mass_kg"]
        self.model.geom_friction[self.floor_gid][0] = f["fric"]
        self.data.xfrc_applied[self.torso_id][:] = 0.0
        if f["shove"] != (0.0, 0.0):
            self.data.xfrc_applied[self.torso_id][0] = f["shove"][0]
            self.data.xfrc_applied[self.torso_id][1] = f["shove"][1]

        # Decode command
        applied_ver = 0
        applied_trim = None
        decoded_fw2 = False
        fresh_u = None
        if isinstance(act, dict):
            raw_u = act.get("u")
            if (
                isinstance(raw_u, list)
                and len(raw_u) == N_MOTORS
                and all(isinstance(x, (int, float)) and math.isfinite(x) for x in raw_u)
            ):
                fresh_u = np.clip(np.array(raw_u, dtype=np.float64), -1.0, 1.0)
                applied_ver = int(act.get("version") or 0)
                applied_trim = act.get("trim")
                decoded_fw2 = bool(act.get("fw2"))
            elif raw_u is not None:
                self.bad_cmds += 1

        if f["firmware"] == 2 and decoded_fw2 and self.repair_tick is None:
            self.repair_tick = self.t

        # 0.5% DDS packet drop simulation
        if fresh_u is not None and self.motor_rng.random() >= 0.005:
            self.last_cmd = fresh_u
            self.held_ticks = 0
        else:
            if fresh_u is not None:
                self.dropped_pkts += 1
            self.held_ticks += 1
            if self.held_ticks > HOLD_MAX_TICKS:
                self.last_cmd = np.zeros(N_MOTORS, dtype=np.float64)

        # Causal DDS latency (6 ms nominal, occasional 8 ms stall without time-traveling backward)
        self.cmd_fifo.append(self.last_cmd.copy())
        if self.motor_rng.random() < 0.08:
            delayed = self.u_slewed.copy()  # 1-tick DDS jitter hold (8 ms)
        else:
            delayed = self.cmd_fifo[2]      # nominal 6 ms (3 ticks)

        # Down / tech reset window
        in_reset = self.t < self.down_until
        if in_reset:
            u_eff = np.zeros(N_MOTORS, dtype=np.float64)
            self.u_slewed[:] = 0.0
        else:
            du = np.clip(delayed - self.u_slewed, -MAX_SLEW, MAX_SLEW)
            self.u_slewed += du
            u_eff = self.u_slewed.copy()

        # Real 29-motor hardware physics: gain spread + thermal derating + weak leg +
        # stiction deadband + PMSM cogging + OU colored noise + white noise + zero bias + back-EMF
        g = self.motor_rng.gauss
        alpha_ou = math.exp(-0.002 / 0.040)  # 40ms correlation time at 500 Hz
        sigma_ou = 0.025 * math.sqrt(1.0 - alpha_ou * alpha_ou)
        qv = self.data.qvel
        qp = self.data.qpos
        weak_leg = f["weak_leg"]
        weak_gain = f["weak_gain"]

        for i in range(N_MOTORS):
            # Thermal integration & cooling
            self.heat[i] = max(0.0, min(1.0, self.heat[i] + 0.00055 * (u_eff[i] * u_eff[i]) - 0.00018 * self.heat[i]))
            if self.heat[i] > self.max_heat:
                self.max_heat = float(self.heat[i])
            thermal_scale = 1.0 - 0.38 * self.heat[i]

            # OU colored torque disturbance
            self.ou_state[i] = alpha_ou * self.ou_state[i] + g(0.0, sigma_ou)

            cmd = float(u_eff[i])
            # Stiction deadband
            if abs(cmd) < self.deadband[i]:
                cmd = 0.0
            else:
                cmd -= math.copysign(self.deadband[i] * 0.6, cmd)

            # Weak leg fault (indices 0..5 = left leg, 6..11 = right leg)
            leg_scale = 1.0
            if weak_leg == 0 and 0 <= i < 6:
                leg_scale = weak_gain
            elif weak_leg == 1 and 6 <= i < 12:
                leg_scale = weak_gain

            # Back-EMF speed taper
            dq = float(qv[self.v_adrs[i]])
            emf = max(0.0, 1.0 - abs(dq) / self.max_dq[i]) if (cmd * dq > 0.0) else 1.0

            # Cogging ripple + gain spread + noise + zero bias
            q_i = float(qp[self.q_adrs[i]])
            cog = self.cogging_amp[i] * math.sin(6.0 * q_i + self.cogging_phi[i])
            if in_reset:
                actual = 0.0
            else:
                gain = self.factory_gain[i] * thermal_scale * leg_scale * emf
                actual = cmd * gain * (1.0 + self.ou_state[i] + g(0.0, 0.020)) + cog + self.zero_bias[i]
                actual = max(-1.0, min(1.0, actual))
            self.data.ctrl[self.a_ids[i]] = actual

        mujoco.mj_step(self.model, self.data)
        mujoco.mj_step(self.model, self.data)
        self.torque_sq_sum += float(np.mean(u_eff * u_eff))

        if not np.all(np.isfinite(self.data.qpos)) or not np.all(np.isfinite(self.data.qvel)):
            self._reset_pose(startup=False)

        up, pz, true_roll, true_pitch = self._is_upright()
        if not in_reset and not up:
            self.falls += 1
            self.down_until = self.t + RESET_TICKS
        if in_reset and self.t + 1 == self.down_until:
            self._reset_pose(startup=False)
            self.resets += 1

        half = self.total_ticks // 2
        tilt = abs(true_roll) + abs(true_pitch)
        if up:
            self.upright_ticks += 1
            if self.t < half:
                self.pre_up_ticks += 1
            else:
                self.post_up_ticks += 1
            self.tilt_sum += tilt

        # Window telemetry (1s buckets)
        w = self._win
        w["n"] += 1
        w["up"] += int(up)
        w["tilt_sum"] += tilt if up else 1.5
        w["tuned"] += int(applied_ver > 0)
        w["valid"] += int(fresh_u is not None)
        w["falls"] = self.falls
        w["heat"] = max(w["heat"], float(np.max(self.heat)))
        if (self.t + 1) % HZ == 0 or (self.t + 1) == self.total_ticks:
            w["mean_tilt"] = round(w["tilt_sum"] / max(1, w["n"]), 4)
            w["heat"] = round(w["heat"], 3)
            del w["tilt_sum"]
            self.windows.append(w)
            self._win = self._new_window(self.t + 1)

        # Build attribution echo for the # owns: tune slot (true motor execution + noisy IMU)
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self.pelvis_id, self.vel_buf, 0)
        g_s = self.sensor_rng.gauss
        s_roll = true_roll + f["imu_roll"] + g_s(0.0, 0.004)
        s_pitch = true_pitch + f["imu_pitch"] + g_s(0.0, 0.004)
        s_wx = float(self.vel_buf[0]) + g_s(0.0, 0.018)
        s_wy = float(self.vel_buf[1]) + g_s(0.0, 0.018)
        com = self.data.subtree_com[self.pelvis_id]
        mid = 0.5 * (self.data.xpos[self.lfoot_id] + self.data.xpos[self.rfoot_id])
        s_dx = float(com[0] - mid[0]) + g_s(0.0, 0.003)
        s_dy = float(com[1] - mid[1]) + g_s(0.0, 0.003)

        self.last_echo = {
            "origin": self.t,
            "version": applied_ver,
            "trim": applied_trim,
            "upright": up,
            "startup": self.t < 40,
            "sample": [round(s_pitch, 4), round(s_roll, 4), round(s_wy, 4), round(s_wx, 4), round(s_dx, 4), round(s_dy, 4)] if up else None,
        }
        self.t += 1

    def summary(self) -> dict:
        half = self.total_ticks // 2
        return {
            "seed": self.seed,
            "hz": HZ,
            "n_motors": N_MOTORS,
            "duration_s": round(self.total_ticks / HZ, 2),
            "uptime_pct": round(100.0 * self.upright_ticks / max(1, self.total_ticks), 2),
            "pre_fw_uptime_pct": round(100.0 * self.pre_up_ticks / max(1, half), 2),
            "post_fw_uptime_pct": round(100.0 * self.post_up_ticks / max(1, self.total_ticks - half), 2),
            "falls": self.falls,
            "resets": self.resets,
            "mean_upright_tilt_rad": round(self.tilt_sum / max(1, self.upright_ticks), 4),
            "mean_torque_sq": round(self.torque_sq_sum / max(1, self.total_ticks), 4),
            "max_thermal_load": round(self.max_heat, 3),
            "bad_cmds": self.bad_cmds,
            "dropped_pkts": self.dropped_pkts,
            "repair_tick": self.repair_tick,
            "mujoco": mujoco.__version__,
            "schedule": self.schedule,
            "windows": self.windows,
        }


def run_stdio_world(seed: int, seconds: float, out_path: str) -> None:
    world = HardUnitreeG1(seed=seed, seconds=seconds)
    fd = sys.stdin.fileno()
    buf = b""
    sent: dict[int, float] = {}
    latencies_ms: list[float] = []
    late = 0
    wall0 = None
    next_deadline = None

    for tick in range(world.total_ticks):
        obs = world.observe()
        t_write = time.perf_counter()
        sent[tick] = t_write
        sys.stdout.write(json.dumps(obs, separators=(",", ":")) + "\n")
        sys.stdout.flush()

        deadline = (t_write + 5.0) if tick == 0 else (wall0 + (tick + 1) * 0.002)
        act = None
        while True:
            rem = deadline - time.perf_counter()
            if b"\n" not in buf:
                if rem <= 0.0:
                    break
                r, _, _ = select.select([fd], [], [], rem)
                if not r:
                    break
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                buf += chunk
            *lines, buf = buf.split(b"\n")
            got_current = False
            for line in lines:
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    world.bad_cmds += 1
                    continue
                acts = msg.get("acts") if isinstance(msg, dict) and "acts" in msg else [msg]
                for a in acts or []:
                    if not isinstance(a, dict):
                        continue
                    origin = a.get("origin")
                    if isinstance(origin, int) and origin in sent:
                        dt_ms = (time.perf_counter() - sent.pop(origin)) * 1000.0
                        if tick > 0:
                            latencies_ms.append(dt_ms)
                            if dt_ms > 2.0:
                                late += 1
                        if origin == tick:
                            got_current = True
                    act = a
            if got_current:
                break

        if tick == 0:
            wall0 = time.perf_counter()
            deadline = wall0 + 0.002

        world.step(act)

        rem_sleep = deadline - time.perf_counter()
        if rem_sleep > 0.00015:
            time.sleep(rem_sleep)

    res = world.summary()
    res["wall_s"] = round(time.perf_counter() - (wall0 or time.perf_counter()), 3)
    if latencies_ms:
        latencies_ms.sort()
        p95 = latencies_ms[int(0.95 * (len(latencies_ms) - 1))]
        p99 = latencies_ms[int(0.99 * (len(latencies_ms) - 1))]
        res["latency_ms"] = [round(p95, 3), round(p99, 3)]
    else:
        res["latency_ms"] = [0.0, 0.0]
    res["late"] = late
    res["missing"] = max(0, world.total_ticks - 1 - len(latencies_ms))

    Path(out_path).write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=501)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    run_stdio_world(args.seed, args.seconds, args.out)
