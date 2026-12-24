#!/usr/bin/env python3
"""Dual-stack 29-DOF Unitree G1 residents (# owns: tune + # after: tune motor)
and live warm-repair decoder for bench/unitree_g1_hard."""
from __future__ import annotations

import json
import math
import sys

N_MOTORS = 29

# Factory max torques (Nm) matching bench/unitree_g1/model.py
MAX_TAU = [
    88.0, 139.0, 88.0, 139.0, 50.0, 50.0,   # left leg
    88.0, 139.0, 88.0, 139.0, 50.0, 50.0,   # right leg
    88.0, 50.0, 50.0,                        # waist
    25.0, 25.0, 25.0, 25.0, 25.0, 5.0, 5.0,  # left arm
    25.0, 25.0, 25.0, 25.0, 25.0, 5.0, 5.0,  # right arm
]

Q0 = [0.0] * N_MOTORS
Q0[0] = -0.20; Q0[3] = 0.40; Q0[4] = -0.20
Q0[6] = -0.20; Q0[9] = 0.40; Q0[10] = -0.20
Q0[14] = 0.04
Q0[16] = 0.25; Q0[18] = 0.55
Q0[23] = -0.25; Q0[25] = 0.55

KP = [
    180.0, 180.0, 100.0, 220.0, 90.0, 65.0,
    180.0, 180.0, 100.0, 220.0, 90.0, 65.0,
    120.0, 100.0, 100.0,
    35.0, 35.0, 25.0, 30.0, 8.0, 6.0, 6.0,
    35.0, 35.0, 25.0, 30.0, 8.0, 6.0, 6.0,
]
KD = [
    10.0, 10.0, 6.0, 12.0, 6.0, 5.0,
    10.0, 10.0, 6.0, 12.0, 6.0, 5.0,
    8.0, 6.0, 6.0,
    2.0, 2.0, 1.5, 1.5, 0.5, 0.4, 0.4,
    2.0, 2.0, 1.5, 1.5, 0.5, 0.4, 0.4,
]

# Trim vector (89 floats):
#   [0] pitch_bias (rad), [1] roll_bias (rad)
#   [2..30]  per-motor inverse gain scale inv_gain[0..28] (clamped 0.75..2.10)
#   [31..59] per-motor additive zero-bias/cogging offset[0..28] (clamped -0.10..0.10)
#   [60..88] per-motor stiction/deadband compensation stic[0..28] (clamped 0.0..0.055)
N_TRIM = 2 + 3 * N_MOTORS  # 89
NOMINAL_TRIM = [0.0, 0.0] + [1.0] * N_MOTORS + [0.0] * N_MOTORS + [0.0] * N_MOTORS

GROUPS = ("status", "rpy", "gyro", "vel", "com_rel", "q", "dq")


def clamp_trim(vals: list[float]) -> list[float]:
    out = [0.0] * N_TRIM
    out[0] = max(-0.22, min(0.22, float(vals[0])))
    out[1] = max(-0.16, min(0.16, float(vals[1])))
    for i in range(N_MOTORS):
        out[2 + i] = max(0.75, min(2.10, float(vals[2 + i])))
        out[2 + N_MOTORS + i] = max(-0.10, min(0.10, float(vals[2 + N_MOTORS + i])))
        out[2 + 2 * N_MOTORS + i] = max(0.0, min(0.055, float(vals[2 + 2 * N_MOTORS + i])))
    return out


def resolve_tune(t: int, frame) -> tuple[int, list[float]]:
    if isinstance(frame, dict):
        v, exp, trim = frame.get("version"), frame.get("expires"), frame.get("trim")
        if (
            type(v) is int
            and type(exp) is int
            and 0 < v <= t + 1 <= exp <= v + 4
            and isinstance(trim, list)
            and len(trim) == N_TRIM
            and all(type(x) in (int, float) and math.isfinite(x) for x in trim)
        ):
            return v, clamp_trim(trim)
    return 0, list(NOMINAL_TRIM)


def decode_state(raw: dict, mapping: dict | None) -> tuple[dict | None, bool]:
    if "q" in raw and "rpy" in raw:
        return raw, False
    if not mapping:
        return None, False

    def get(path: str):
        cur = raw
        for part in path.split("."):
            cur = cur[part]
        return cur

    out = {"squat": float(raw.get("squat") or 0.0)}
    for g in GROUPS:
        out[g] = get(mapping[g])
    if (
        len(out["q"]) != N_MOTORS
        or len(out["dq"]) != N_MOTORS
        or len(out["rpy"]) != 3
        or len(out["gyro"]) != 3
        or len(out["vel"]) != 3
        or len(out["com_rel"]) != 2
        or out["status"] not in ("ok", "down")
    ):
        raise ValueError("invalid adapter schema")
    return out, True


def squat_targets(squat: float) -> list[float]:
    tgt = list(Q0)
    tgt[0] -= squat; tgt[3] += 2.0 * squat; tgt[4] -= squat
    tgt[6] -= squat; tgt[9] += 2.0 * squat; tgt[10] -= squat
    return tgt


def compute_torques(obs: dict, trim: list[float]) -> list[float]:
    if obs["status"] != "ok":
        return [0.0] * N_MOTORS

    q = obs["q"]
    dq = obs["dq"]
    roll_raw, pitch_raw, _ = obs["rpy"]
    wx, wy, _ = obs["gyro"]
    vx, vy, _ = obs["vel"]
    dx, dy = obs["com_rel"]
    squat = float(obs.get("squat") or 0.0)

    pitch_bias, roll_bias = trim[0], trim[1]
    inv_gain = trim[2 : 2 + N_MOTORS]
    u_bias = trim[2 + N_MOTORS : 2 + 2 * N_MOTORS]
    u_stic = trim[2 + 2 * N_MOTORS :]

    pitch = pitch_raw - pitch_bias
    roll = roll_raw - roll_bias

    tgt = squat_targets(squat)
    tau = [KP[i] * (tgt[i] - q[i]) - KD[i] * dq[i] for i in range(N_MOTORS)]

    # Torque-space CoM + attitude balance centered over G1's mid-foot (+3.5 cm forward of ankle!)
    tau_p = 145.0 * (dx - 0.035) + 38.0 * vx + 50.0 * pitch + 10.0 * wy
    tau[4] += tau_p
    tau[10] += tau_p
    tau[0] -= 32.0 * pitch + 7.0 * wy
    tau[6] -= 32.0 * pitch + 7.0 * wy
    tau[14] -= 48.0 * pitch + 9.0 * wy

    tau_r = -135.0 * dy - 34.0 * vy + 48.0 * roll + 9.0 * wx
    tau[5] -= tau_r
    tau[11] -= tau_r
    tau[1] -= 45.0 * roll + 9.0 * wx
    tau[7] -= 45.0 * roll + 9.0 * wx
    tau[13] -= 40.0 * roll + 8.0 * wx

    # Invert learned 3-parameter PMSM actuator model across all 29 motors with smooth tanh deadband
    u = [0.0] * N_MOTORS
    for i in range(N_MOTORS):
        u_des = tau[i] / MAX_TAU[i]
        u_lin = (u_des - u_bias[i]) * inv_gain[i]
        u_lin += u_stic[i] * math.tanh(u_lin / 0.025)
        u[i] = round(max(-1.0, min(1.0, u_lin)), 5)
    return u


class G1EvoSlot:
    """Bottom-up # owns: tune resident for all 29 Unitree G1 actuators under real motor noise.

    100% blind to fault schedules — learns online from real motor current sensors (`tau`) + IMU:
      1. 29-motor 3-parameter online PMSM identification:
         y_i = gain_hat[i] * (u_i - sign(u_i) * stic_hat[i]) + offset_hat[i]
         Tracks factory gain spread, weak-leg derating, thermal fade, stiction deadband, and
         zero-torque bias across ALL 29 actuators simultaneously without Nyquist gain blowup!
      2. Gyro-residual abrupt IMU bias tracker (+ calm-stand re-zero right after tech reset).
    """

    def __init__(self, seed: int = 41):
        self.bias = [0.0, 0.0]
        self.gain_hat = [1.0] * N_MOTORS
        self.offset_hat = [0.0] * N_MOTORS
        self.stic_hat = [0.0] * N_MOTORS
        self.prev_imu: tuple[int, float, float] | None = None
        self.up_streak = 0

    def step(self, t: int, obs: dict) -> dict:
        echo = obs.get("echo") if isinstance(obs, dict) else None
        sample = echo.get("sample") if isinstance(echo, dict) else None
        at = int(echo.get("origin", t)) if isinstance(echo, dict) else t

        tau_m = obs.get("tau") if isinstance(obs, dict) else None
        u_app = obs.get("u_applied") if isinstance(obs, dict) else None
        if tau_m is None and isinstance(obs, dict) and isinstance(obs.get("telemetry"), dict):
            acts = obs["telemetry"].get("actuators") or {}
            tau_m = acts.get("torque")
            u_app = acts.get("cmd")

        if sample and len(sample) == 6:
            p, r, wy, wx, dx, dy = sample
            self.up_streak += 1

            # 1. Gyro-residual IMU bias detector + calm-stand re-zero after reset
            if self.up_streak <= 15 and abs(wy) + abs(wx) < 0.45:
                self.bias[0] = 0.7 * self.bias[0] + 0.3 * p
                self.bias[1] = 0.7 * self.bias[1] + 0.3 * r
            elif self.prev_imu is not None and 0 < at - self.prev_imu[0] <= 4:
                dt = (at - self.prev_imu[0]) / 500.0
                dp = p - self.prev_imu[1] - wy * dt
                dr = r - self.prev_imu[2] - wx * dt
                if 0.04 < abs(dp) < 0.28:
                    self.bias[0] += dp
                if 0.04 < abs(dr) < 0.28:
                    self.bias[1] += dr
            self.prev_imu = (at, p, r)

            # 2. Online 29-motor 3-parameter PMSM identification (gain, offset, stiction)
            if (
                isinstance(tau_m, list)
                and isinstance(u_app, list)
                and len(tau_m) == N_MOTORS
                and len(u_app) == N_MOTORS
            ):
                for i in range(N_MOTORS):
                    u_i = float(u_app[i])
                    y_i = float(tau_m[i]) / MAX_TAU[i]
                    au = abs(u_i)
                    sgn = 1.0 if u_i > 0.0 else (-1.0 if u_i < 0.0 else 0.0)
                    u_eff = u_i - sgn * self.stic_hat[i] if au > self.stic_hat[i] else 0.0
                    pred = self.gain_hat[i] * u_eff + self.offset_hat[i]
                    err = y_i - pred
                    # Offset updates gently on all ticks
                    self.offset_hat[i] = max(-0.08, min(0.08, self.offset_hat[i] + 0.015 * err))
                    # Stiction updates in low-to-mid command band
                    if 0.025 < au < 0.25:
                        self.stic_hat[i] = max(0.0, min(0.045, self.stic_hat[i] - 0.015 * err * sgn))
                    # Gain updates ONLY well above deadband so stiction never biases gain low!
                    if au > 0.14:
                        denom = 0.08 + u_eff * u_eff
                        self.gain_hat[i] = max(0.46, min(1.35, self.gain_hat[i] + 0.035 * err * u_eff / denom))
        else:
            self.prev_imu = None
            self.up_streak = 0

        inv_gains = [1.0 / g for g in self.gain_hat]
        full = clamp_trim([self.bias[0], self.bias[1], *inv_gains, *self.offset_hat, *self.stic_hat])
        self.bias = full[:2]
        return {"version": t + 1, "expires": t + 4, "trim": [round(x, 5) for x in full]}


def run_tune() -> None:
    evo = G1EvoSlot()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        s = json.loads(line)
        frame = evo.step(int(s.get("t", 0)), s)
        print(json.dumps({"want": 0.9, "acts": [frame], "expect": {"guards": ["t>@0"], "within": 4}}), flush=True)


def run_motor(allow_wake: bool, mapping: dict | None) -> None:
    woke = False
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        s = json.loads(line)
        t = int(s.get("t", 0))
        ver, trim = resolve_tune(t, s.get("tune"))
        try:
            obs, fw2 = decode_state(s, mapping)
        except Exception:
            obs, fw2 = None, False

        if obs is None:
            act = {"origin": t, "u": [0.0] * N_MOTORS, "version": 0, "trim": NOMINAL_TRIM, "fw2": False}
            reply = {"want": 1.0, "acts": [act], "expect": {"guards": ["t>@0"], "within": 4}}
            if allow_wake and not woke:
                woke = True
                reply["wake_mind"] = "Firmware v2.0 telemetry schema broke flat joint stream; inspect state --raw and patch mapping"
            print(json.dumps(reply), flush=True)
            continue

        u = compute_torques(obs, trim)
        act = {"origin": t, "u": u, "version": ver, "trim": trim, "fw2": fw2}
        print(json.dumps({"want": 1.0, "acts": [act], "expect": {"guards": ["t>@0"], "within": 4}}), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "tune":
        run_tune()
    elif mode == "motor":
        allow_wake = sys.argv[2] == "1"
        mapping = json.loads(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
        run_motor(allow_wake, mapping)
