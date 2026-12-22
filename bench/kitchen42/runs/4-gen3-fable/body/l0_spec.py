"""L0: joint map, limits, gains, derived state, and the small helpers every layer shares (500 Hz)."""
import json
import math
from pathlib import Path

L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_ANK_P, L_ANK_R = 0, 1, 2, 3, 4, 5
R_HIP_P, R_HIP_R, R_HIP_Y, R_KNEE, R_ANK_P, R_ANK_R = 6, 7, 8, 9, 10, 11
WAIST_Y, WAIST_R, WAIST_P = 12, 13, 14
L_SH_P, L_SH_R, L_SH_Y, L_ELB, L_WR_R, L_WR_P, L_WR_Y = 15, 16, 17, 18, 19, 20, 21
R_SH_P, R_SH_R, R_SH_Y, R_ELB, R_WR_R, R_WR_P, R_WR_Y = 22, 23, 24, 25, 26, 27, 28

N_MOTORS = 43
DT = 0.002
HALF_PI = 0.5 * math.pi


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def wrap_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


def heading(x_fwd):
    """Unit horizontal forward direction of the pelvis."""
    fn = math.hypot(x_fwd[0], x_fwd[1])
    return (x_fwd[0] / fn, x_fwd[1] / fn) if fn > 1e-4 else (1.0, 0.0)


def tilt(x_fwd, y_left):
    """(pitch, roll) of the pelvis; pitch > 0 leans forward, roll > 0 lifts the left side."""
    return -math.asin(clamp(x_fwd[2], -1.0, 1.0)), math.asin(clamp(y_left[2], -1.0, 1.0))


def slew_into(out, tgt, q_min, q_max, lim, arm_lim=None):
    """Move the command list `out` in place toward the limit-clamped target."""
    for i in range(N_MOTORS):
        li = arm_lim if (arm_lim is not None and 15 <= i <= 28) else lim
        out[i] += clamp(clamp(tgt[i], q_min[i], q_max[i]) - out[i], -li, li)
    return list(out)


def bet(act, expect, within, want, skill=None, maintain=False, attempt=None, **extra):
    """One falsifiable proposal for the 500 Hz body slot; act is a (q, kp, kd) tuple or a ready dict."""
    out = {
        "act": act if isinstance(act, dict) else {"q": act[0], "kp": act[1], "kd": act[2]},
        "expect": expect, "within": within, "maintain": maintain, "want": want, "channel": "rung",
    }
    if skill is not None:
        out["skill"] = skill
    if attempt is not None:
        out["attempt_id"] = attempt
    out.update(extra)
    return out


def load_spec():
    for path in (Path("/run/robot/spec.json"), Path("/live/spec.json")):
        if path.exists():
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
    raise FileNotFoundError("spec.json not found")


def quat_to_axes(q):
    w, x, y, z = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return (
        (1.0 - 2.0 * (yy + zz), 2.0 * (xy + wz), 2.0 * (xz - wy)),
        (2.0 * (xy - wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz + wx)),
        (2.0 * (xz + wy), 2.0 * (yz - wx), 1.0 - 2.0 * (xx + yy)),
    )


def pelvis_rel_feet_and_vel(body, x_fwd):
    p, v = body["pelvis_pos"], body["pelvis_vel"]
    lf, rf = body["l_foot"], body["r_foot"]
    dx = p[0] - 0.5 * (lf[0] + rf[0])
    dy = p[1] - 0.5 * (lf[1] + rf[1])
    fx, fy = heading(x_fwd)
    lx, ly = -fy, fx
    return dx * fx + dy * fy, dx * lx + dy * ly, v[0] * fx + v[1] * fy, v[0] * lx + v[1] * ly


def compute_derived(state):
    """Fast 500 Hz derived physical features exposed at state['derived'] for Loop expectations."""
    body = state["body"]
    x_fwd, y_left, z_up = quat_to_axes(body["pelvis_quat"])
    rf, rl, vf, vl = pelvis_rel_feet_and_vel(body, x_fwd)
    sp = state.get("spatial") or {}
    od = sp.get("open_dir") or [1.0, 0.0]
    fn_l, fn_r = float(body["foot_fn"][0]), float(body["foot_fn"][1])
    return {
        "z": float(body["pelvis_pos"][2]),
        "px": float(body["pelvis_pos"][0]),
        "py": float(body["pelvis_pos"][1]),
        "upright": float(z_up[2]),
        "xfz": float(x_fwd[2]),
        "ylz": float(y_left[2]),
        "min_fn": fn_l if fn_l < fn_r else fn_r,
        "max_fn": fn_l if fn_l > fn_r else fn_r,
        "sum_fn": fn_l + fn_r,
        "min_foot_z": min(float(body["l_foot"][2]), float(body["r_foot"][2])),
        "max_foot_z": max(float(body["l_foot"][2]), float(body["r_foot"][2])),
        "min_m": float(sp.get("min_m", 1.5)),
        "open_head": float(od[0]) * z_up[0] + float(od[1]) * z_up[1],
        "open_left": float(od[0]) * y_left[0] + float(od[1]) * y_left[1],
        "rel_fwd": rf,
        "rel_left": rl,
        "v_fwd": vf,
        "v_left": vl,
        "l_hand_y": float(body["l_hand"][1]),
        "r_hand_y": float(body["r_hand"][1]),
        "l_hand_z": float(body["l_hand"][2]),
        "r_hand_z": float(body["r_hand"][2]),
        "min_hand_z": min(float(body["l_hand"][2]), float(body["r_hand"][2])),
        "max_foot_y": max(float(body["l_foot"][1]), float(body["r_foot"][1])),
        "min_foot_y": min(float(body["l_foot"][1]), float(body["r_foot"][1])),
        "min_foot_x": min(float(body["l_foot"][0]), float(body["r_foot"][0])),
        "yaw_diag": round(abs(((math.degrees(math.atan2(z_up[1], z_up[0])) + 45.0) % 90.0) - 45.0), 1),
        "arm_jam": bool(float(state["motors"]["q"][23]) > 1.05 or float(state["motors"]["q"][16]) < -1.05),
        "in_door_bay": bool(
            1.65 <= float(body["pelvis_pos"][0]) <= 2.55
            and float(body["pelvis_pos"][1]) > -1.12
            and float(body["pelvis_pos"][2]) < 0.72
            and float(z_up[2]) < 0.85
        ),
        "axes": (x_fwd, y_left, z_up),
    }


class RobotModel:
    """Shared read-only joint limits, safe pose builder, mirror, slew, and PD gain sets."""

    def __init__(self):
        joints = load_spec()["joints"]
        self.q_min = [float(j["q_min"]) for j in joints]
        self.q_max = [float(j["q_max"]) for j in joints]
        self.def_kp = [float(j["default_kp"]) for j in joints]
        self.def_kd = [float(j["default_kd"]) for j in joints]
        self.kp_flat, self.kd_flat = self.gains(0.8, 1.4, arm=1.5, leg=1.0, waist=1.2, ank=1.2)
        self.kp_kf, self.kd_kf = self.gains(1.5, 1.25, arm=4.0, leg=1.9, waist=2.5, ank=2.6)
        self.kp_bal, self.kd_bal = self.gains(1.6, 1.5, arm=2.2, leg=2.0, waist=2.5, ank=3.4)
        self.kp_roll, self.kd_roll = self.gains(1.44, 1.0, arm=4.0, leg=1.76, waist=2.24, ank=1.60)
        self.kp_damp, self.kd_damp = self.gains(0.3, 1.5)

    def safe_q(self, q_list):
        out = [0.0] * N_MOTORS
        for i in range(N_MOTORS):
            lo, hi = self.q_min[i] + 0.03, self.q_max[i] - 0.03
            if lo >= hi:
                lo, hi = self.q_min[i], self.q_max[i]
            out[i] = clamp(float(q_list[i]), lo, hi)
        return out

    def pose(self, overrides=None):
        q = [0.0] * N_MOTORS
        if overrides:
            for k, v in overrides.items():
                q[k] = v
        return self.safe_q(q)

    def mirror_pose(self, q):
        m = list(q)
        for off in range(6):
            s = -1.0 if off in (1, 2, 5) else 1.0
            m[off], m[6 + off] = s * q[6 + off], s * q[off]
        m[WAIST_Y], m[WAIST_R] = -q[WAIST_Y], -q[WAIST_R]
        for off in range(7):
            s = -1.0 if off in (1, 2, 4, 6) else 1.0
            m[15 + off], m[22 + off] = s * q[22 + off], s * q[15 + off]
        return self.safe_q(m)

    def slew(self, q_cur, q_tgt, max_rate=3.5):
        step = max_rate * DT
        return [q_cur[i] + clamp(q_tgt[i] - q_cur[i], -step, step) for i in range(N_MOTORS)]

    def gain_table(self, groups, hand):
        """Per-joint (kp, kd) from (joints, kp_scale, kd_scale[, extra_kp_scale]) groups plus absolute hand gains."""
        kp, kd = [0.0] * N_MOTORS, [0.0] * N_MOTORS
        for joints, kp_s, kd_s, *extra in groups:
            for i in joints:
                kp[i], kd[i] = self.def_kp[i] * kp_s * (extra[0] if extra else 1.0), self.def_kd[i] * kd_s
        for i in range(29, N_MOTORS):
            kp[i], kd[i] = hand
        return kp, kd

    def servo_limits(self):
        return [x + 0.025 for x in self.q_min], [x - 0.025 for x in self.q_max]

    def damp_act(self, q_now):
        """Low-stiffness damped hold at current joint positions."""
        return {"q": list(q_now), "kp": self.kp_damp, "kd": self.kd_damp}

    def hold_act(self, q_cmd):
        """Gentle flat-floor posture hold."""
        return {"q": list(q_cmd), "kp": self.kp_flat, "kd": self.kd_flat}

    def gains(self, kp_s=1.2, kd_s=1.3, arm=None, leg=None, waist=None, ank=None):
        kp = [self.def_kp[i] * kp_s for i in range(N_MOTORS)]
        kd = [self.def_kd[i] * kd_s for i in range(N_MOTORS)]
        if leg is not None:
            for i in range(12):
                kp[i] = self.def_kp[i] * leg
        if ank is not None:
            for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
                kp[i] = self.def_kp[i] * ank
        if waist is not None:
            for i in range(12, 15):
                kp[i] = self.def_kp[i] * waist
        if arm is not None:
            for i in range(15, 29):
                kp[i] = self.def_kp[i] * arm
        for i in range(29, 43):
            kp[i], kd[i] = 1.5, 0.15
        return kp, kd
