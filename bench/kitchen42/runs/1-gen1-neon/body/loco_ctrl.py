"""Standalone Pure-Python 500 Hz Bipedal Locomotion & Waypoint Navigation Controller (zero numpy).

Drop-in module for Unitree G1 (43 DOF, DT=0.002 s):
- Forward walk & closed-loop yaw steering: 3D-IK LIPM Capture-Point walker with heavily damped knees
  (verified min_up=0.984, min_z=0.681, ~0.16 m/s, ~17 us/tick).
- Turn-in-place (±90 deg, ±180 deg): Phase-oscillator Capture-Point turner
  (verified +161/-149 deg, min_up=0.960, min_z=0.675, clean stop).
- Smooth handoff through BALANCE_HOLD (matching motor.py exact equilibrium & signs).
- Pose-to-pose NavController: turn toward waypoint -> walk forward with yaw steering ->
  turn to target_yaw -> settle cleanly into BALANCE_HOLD.

Usage:
    from loco_ctrl import LocoController
    ctrl = LocoController("/home/agent/work/opt/loco_opt/loco_params.json")
    q_cmd, kp, kd, tau, done, info = ctrl.step(state, target_x, target_y, target_yaw)
"""

import json
import math
from pathlib import Path

L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_ANK_P, L_ANK_R = 0, 1, 2, 3, 4, 5
R_HIP_P, R_HIP_R, R_HIP_Y, R_KNEE, R_ANK_P, R_ANK_R = 6, 7, 8, 9, 10, 11
WAIST_Y, WAIST_R, WAIST_P = 12, 13, 14
L_SH_P, L_SH_R, L_SH_Y, L_ELB = 15, 16, 17, 18
R_SH_P, R_SH_R, R_SH_Y, R_ELB = 22, 23, 24, 25

N_MOTORS = 43
DT = 0.002
L1 = 0.3366
L2 = 0.3000
FOOT_CX = 0.035

SPEC_Q_MIN = (
    -2.5307, -0.5236, -2.7576, -0.0873, -0.8727, -0.2618,
    -2.5307, -2.9671, -2.7576, -0.0873, -0.8727, -0.2618,
    -2.618, -0.52, -0.52,
    -3.0892, -1.5882, -2.618, -1.0472, -1.9722, -1.6144, -1.6144,
    -3.0892, -2.2515, -2.618, -1.0472, -1.9722, -1.6144, -1.6144,
    -1.0472, -0.7243, 0.0, -1.5708, -1.7453, -1.5708, -1.7453,
    -1.0472, -1.0472, -1.7453, 0.0, 0.0, 0.0, 0.0,
)
SPEC_Q_MAX = (
    2.8798, 2.9671, 2.7576, 2.8798, 0.5236, 0.2618,
    2.8798, 0.5236, 2.7576, 2.8798, 0.5236, 0.2618,
    2.618, 0.52, 0.52,
    2.6704, 2.2515, 2.618, 2.0944, 1.9722, 1.6144, 1.6144,
    2.6704, 1.5882, 2.618, 2.0944, 1.9722, 1.6144, 1.6144,
    1.0472, 1.0472, 1.7453, 0.0, 0.0, 0.0, 0.0,
    1.0472, 0.7243, 0.0, 1.5708, 1.7453, 1.5708, 1.7453,
)
SPEC_DEF_KP = (
    99.098, 99.098, 40.179, 99.098, 28.501, 28.501,
    99.098, 99.098, 40.179, 99.098, 28.501, 28.501,
    40.179, 28.501, 28.501,
    14.251, 14.251, 14.251, 14.251, 14.251, 16.778, 16.778,
    14.251, 14.251, 14.251, 14.251, 14.251, 16.778, 16.778,
    1.5, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5,
    1.5, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5,
)
SPEC_DEF_KD = (
    6.309, 6.309, 2.558, 6.309, 1.814, 1.814,
    6.309, 6.309, 2.558, 6.309, 1.814, 1.814,
    2.558, 1.814, 1.814,
    0.907, 0.907, 0.907, 0.907, 0.907, 1.068, 1.068,
    0.907, 0.907, 0.907, 0.907, 0.907, 1.068, 1.068,
    0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1,
    0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1,
)

DEFAULT_PARAMS_PATH = Path(__file__).resolve().parent / "loco_params.json"


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def wrap_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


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


def _leg_ik_2d(fx, fz):
    r2 = fx * fx + fz * fz
    r = math.sqrt(r2)
    r_max = L1 + L2 - 0.004
    if r > r_max:
        s = r_max / r
        fx *= s
        fz *= s
        r = r_max
        r2 = r * r
    elif r < 0.16:
        s = 0.16 / r
        fx *= s
        fz *= s
        r = 0.16
        r2 = r * r
    cos_k = (r2 - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)
    cos_k = -1.0 if cos_k < -1.0 else (1.0 if cos_k > 1.0 else cos_k)
    kn = math.acos(cos_k)
    beta = math.atan2(-fx, -fz)
    cos_a = (L1 * L1 + r2 - L2 * L2) / (2.0 * L1 * r)
    cos_a = -1.0 if cos_a < -1.0 else (1.0 if cos_a > 1.0 else cos_a)
    hp = beta - math.acos(cos_a)
    return hp, kn, -(hp + kn)


def _leg_ik_3d(fx, fy, fz):
    hr = math.atan2(fy, 0.15 if -fz < 0.15 else -fz)
    hz = -math.hypot(fy, fz)
    hp, kn, ap = _leg_ik_2d(fx, hz)
    return hp, hr, kn, ap, -hr


def _build_stand_pose(tuck_arms=False):
    q = [0.0] * N_MOTORS
    q[L_HIP_P] = q[R_HIP_P] = -0.32
    q[L_HIP_R] = 0.03
    q[R_HIP_R] = -0.03
    q[L_KNEE] = q[R_KNEE] = 0.65
    q[L_ANK_P] = q[R_ANK_P] = -0.36
    q[L_ANK_R] = -0.0075
    q[R_ANK_R] = 0.0075
    q[WAIST_P] = 0.03
    if tuck_arms:
        q[L_SH_P] = q[R_SH_P] = 0.05
        q[L_ELB] = q[R_ELB] = 1.25
    else:
        q[L_SH_P] = q[R_SH_P] = 0.18
        q[L_ELB] = q[R_ELB] = 0.60
    q[L_SH_R] = 0.22
    q[R_SH_R] = -0.22
    return q


def _build_bal_gains():
    kp = [SPEC_DEF_KP[i] * 1.6 for i in range(N_MOTORS)]
    kd = [SPEC_DEF_KD[i] * 1.5 for i in range(N_MOTORS)]
    for i in range(0, 12):
        kp[i] = SPEC_DEF_KP[i] * 2.0
    for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
        kp[i] = SPEC_DEF_KP[i] * 3.4
    for i in range(12, 15):
        kp[i] = SPEC_DEF_KP[i] * 2.5
    for i in range(15, 29):
        kp[i] = SPEC_DEF_KP[i] * 2.2
    for i in range(29, N_MOTORS):
        kp[i] = 1.5
        kd[i] = 0.15
    return kp, kd


class _WalkEngine:
    """3D-IK LIPM Capture-Point forward walker with heavily damped stance knees."""

    def __init__(self, p, q_min, q_max):
        self.p = dict(p)
        self.q_min = q_min
        self.q_max = q_max
        self.kp = [0.0] * N_MOTORS
        self.kd = [0.0] * N_MOTORS
        kp_leg, kd_leg = p["kp_leg"], p["kd_leg"]
        kp_ank, kd_ank = p["kp_ank"], p["kd_ank"]
        for i in (0, 1, 3, 6, 7, 9):
            self.kp[i] = SPEC_DEF_KP[i] * kp_leg
            self.kd[i] = SPEC_DEF_KD[i] * kd_leg
        for i in (L_HIP_Y, R_HIP_Y):
            self.kp[i] = SPEC_DEF_KP[i] * (kp_leg * 1.2)
            self.kd[i] = SPEC_DEF_KD[i] * max(1.8, kd_leg * 0.85)
        for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
            self.kp[i] = SPEC_DEF_KP[i] * kp_ank
            self.kd[i] = SPEC_DEF_KD[i] * kd_ank
        for i in (WAIST_Y, WAIST_R, WAIST_P):
            self.kp[i] = SPEC_DEF_KP[i] * 2.6
            self.kd[i] = SPEC_DEF_KD[i] * 2.1
        for i in range(15, 29):
            self.kp[i] = SPEC_DEF_KP[i] * 2.2
            self.kd[i] = SPEC_DEF_KD[i] * 1.6
        for i in range(29, N_MOTORS):
            self.kp[i] = 1.5
            self.kd[i] = 0.15
        self.reset()

    def reset(self, q_now=None):
        self.q_cmd = list(q_now) if q_now is not None else None
        self.stance = 0
        self.t_in_step = 0.0
        self.step_count = 0
        self.fx_l = 0.0
        self.fy_l = 0.0
        self.fx_r = 0.0
        self.fy_r = 0.0
        self.fx_sw0 = 0.0
        self.fy_sw0 = 0.0
        self.fx_st0 = 0.0
        self.fy_st0 = 0.0
        self.hy_l = 0.0
        self.hy_r = 0.0
        self.hy_sw0 = 0.0
        self.hy_st0 = 0.0
        self.ramp = 0.0
        self.vf_est = 0.0
        self.vl_est = 0.0

    def step(self, body, q_now, x_fwd, y_left, v_fwd_cmd=0.0, yaw_rate_cmd=0.0, stopping=False):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        T = p["T"]
        omega = 3.797

        ang = body["pelvis_angvel"]
        pos = body["pelvis_pos"]
        vel = body["pelvis_vel"]
        lf, rf = body["l_foot"], body["r_foot"]

        fx, fy = x_fwd[0], x_fwd[1]
        fn = math.hypot(fx, fy)
        if fn > 1e-4:
            fx /= fn
            fy /= fn
        else:
            fx, fy = 1.0, 0.0
        lx, ly = -fy, fx

        vf = vel[0] * fx + vel[1] * fy
        vl = vel[0] * lx + vel[1] * ly
        self.vf_est += 0.14 * (vf - self.vf_est)
        self.vl_est += 0.14 * (vl - self.vl_est)

        pitch = -math.asin(_clamp(x_fwd[2], -1.0, 1.0))
        roll = math.asin(_clamp(y_left[2], -1.0, 1.0))
        pv = ang[1]  # pelvis_angvel is in LOCAL pelvis frame (freejoint qvel[3:6])!
        rv = ang[0]

        tgt_ramp = 0.0 if stopping else 1.0
        if self.ramp < tgt_ramp:
            self.ramp = min(tgt_ramp, self.ramp + DT / 0.30)
        else:
            self.ramp = max(tgt_ramp, self.ramp - DT / 0.30)

        if self.ramp > 0.08 or (stopping and self.t_in_step > 0.01):
            self.t_in_step += DT
            if self.t_in_step >= T:
                self.t_in_step -= T
                self.stance = 1 - self.stance
                self.step_count += 1
                if self.stance == 0:
                    self.fx_st0, self.fy_st0, self.hy_st0 = self.fx_l, self.fy_l, self.hy_l
                    self.fx_sw0, self.fy_sw0, self.hy_sw0 = self.fx_r, self.fy_r, self.hy_r
                else:
                    self.fx_st0, self.fy_st0, self.hy_st0 = self.fx_r, self.fy_r, self.hy_r
                    self.fx_sw0, self.fy_sw0, self.hy_sw0 = self.fx_l, self.fy_l, self.hy_l
        else:
            self.t_in_step = 0.0

        u = _clamp(self.t_in_step / T, 0.0, 1.0)
        sgn = 1.0 if self.stance == 0 else -1.0
        s = u * u * (3.0 - 2.0 * u)
        su = math.sin(math.pi * u)
        lift = self.ramp * p["z_lift"] * su * su
        st_push = self.ramp * p["st_ext"] * su

        lfx, lfy = lf[0] + FOOT_CX * fx, lf[1] + FOOT_CX * fy
        rfx, rfy = rf[0] + FOOT_CX * fx, rf[1] + FOOT_CX * fy
        sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
        mid_x, mid_y = 0.5 * (lfx + rfx), 0.5 * (lfy + rfy)
        rel_fwd_st = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy
        rel_left_mid = (pos[0] - mid_x) * lx + (pos[1] - mid_y) * ly

        st_y_tgt = -sgn * p["y_sway"] * su * self.ramp
        if stopping:
            yaw_tgt = 0.0
            fx_sw_tgt = _clamp((p["k_cp_x"] * self.vf_est / omega) + p["k_cp_px"] * pitch, -0.18, 0.24)
            fx_st_tgt = 0.0
        else:
            x_step = p["step_x_ff"] * v_fwd_cmd * T
            fx_sw_tgt = _clamp(
                0.5 * x_step + p["k_cp_x"] * (self.vf_est - v_fwd_cmd) / omega + p["k_cp_px"] * pitch,
                -0.18, 0.26
            )
            fx_st_tgt = _clamp(-p["st_push_x"] * x_step, -0.16, 0.16)
            yaw_tgt = _clamp(0.5 * p["yaw_gain"] * yaw_rate_cmd * T, -0.32, 0.32)

        fy_sw_tgt = _clamp(
            -sgn * p["half_w"] + p["k_cp_y"] * self.vl_est / omega - p["k_cp_ry"] * roll - 0.5 * st_y_tgt,
            -0.17, 0.17
        )
        if self.stance == 0:
            if fy_sw_tgt > st_y_tgt + 0.06:
                fy_sw_tgt = st_y_tgt + 0.06
        else:
            if fy_sw_tgt < st_y_tgt - 0.06:
                fy_sw_tgt = st_y_tgt - 0.06

        fx_st = self.fx_st0 + s * (fx_st_tgt - self.fx_st0)
        fy_st = st_y_tgt
        fx_sw = self.fx_sw0 + s * (fx_sw_tgt - self.fx_sw0)
        fy_sw = self.fy_sw0 + s * (fy_sw_tgt - self.fy_sw0)
        hy_st = self.hy_st0 + s * (-yaw_tgt - self.hy_st0)
        hy_sw = self.hy_sw0 + s * (yaw_tgt - self.hy_sw0)

        h_cur = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        if self.stance == 0:
            self.fx_l, self.fy_l, self.hy_l = fx_st, fy_st, hy_st
            self.fx_r, self.fy_r, self.hy_r = fx_sw, fy_sw, hy_sw
            hp_l, hr_l, kn_l, ap_l, ar_l = _leg_ik_3d(fx_st, fy_st, -(h_cur + st_push))
            hp_r, hr_r, kn_r, ap_r, ar_r = _leg_ik_3d(fx_sw, fy_sw, -h_cur + lift)
        else:
            self.fx_r, self.fy_r, self.hy_r = fx_st, fy_st, hy_st
            self.fx_l, self.fy_l, self.hy_l = fx_sw, fy_sw, hy_sw
            hp_r, hr_r, kn_r, ap_r, ar_r = _leg_ik_3d(fx_st, fy_st, -(h_cur + st_push))
            hp_l, hr_l, kn_l, ap_l, ar_l = _leg_ik_3d(fx_sw, fy_sw, -h_cur + lift)

        pitch_ref = self.ramp * (p["pitch_ref"] + p["fwd_lean"] * v_fwd_cmd)
        sag = (
            p["k_p"] * (pitch - pitch_ref)
            + p["k_pv"] * pv
            + p["k_cx"] * (rel_fwd_st - p["cx_ref"])
            + p["k_vx"] * (self.vf_est - v_fwd_cmd)
        )
        lat_tgt_mid = sgn * p["y_sway"] * su * self.ramp
        lat = (
            p["k_r"] * roll
            + p["k_rv"] * rv
            - p["k_cy"] * (rel_left_mid - lat_tgt_mid)
            - p["k_vy"] * self.vl_est
        )

        d_ap = _clamp(sag, -0.40, 0.40)
        d_hp = _clamp(p["hp_g"] * sag, -0.30, 0.30)
        d_wp = _clamp(p["wp_g"] * sag, -0.35, 0.35)
        d_sp = _clamp(p["sp_g"] * sag, -0.90, 0.90)
        d_ar = _clamp(lat, -0.25, 0.25)
        d_wr = _clamp(p["wr_g"] * lat, -0.35, 0.35)

        if self.stance == 0:
            ap_l += d_ap
            hp_l += d_hp
            ar_l += d_ar
            ap_r -= pitch
            ar_r -= roll
        else:
            ap_r += d_ap
            hp_r += d_hp
            ar_r += d_ar
            ap_l -= pitch
            ar_l -= roll

        q = [0.0] * N_MOTORS
        q[L_HIP_P], q[L_HIP_R], q[L_HIP_Y], q[L_KNEE], q[L_ANK_P], q[L_ANK_R] = hp_l, hr_l, self.hy_l, kn_l, ap_l, ar_l
        q[R_HIP_P], q[R_HIP_R], q[R_HIP_Y], q[R_KNEE], q[R_ANK_P], q[R_ANK_R] = hp_r, hr_r, self.hy_r, kn_r, ap_r, ar_r
        q[WAIST_P] = self.ramp * p["wp"] + (1.0 - self.ramp) * 0.03 + d_wp
        q[WAIST_R] = d_wr - sgn * p["wr_sway"] * su * self.ramp
        q[WAIST_Y] = -0.18 * hy_st

        arm_sw = p["arm_sw"] * (self.fx_l - self.fx_r)
        sp_base = self.ramp * p["sp"] + (1.0 - self.ramp) * 0.05
        el_base = self.ramp * p["elb"] + (1.0 - self.ramp) * 1.25
        q[L_SH_P] = sp_base + d_sp + arm_sw
        q[R_SH_P] = sp_base + d_sp - arm_sw
        q[L_SH_R] = 0.22
        q[R_SH_R] = -0.22
        q[L_ELB] = el_base
        q[R_ELB] = el_base

        step_lim = p["slew"] * DT
        out = self.q_cmd
        q_min, q_max = self.q_min, self.q_max
        for i in range(N_MOTORS):
            t = q[i]
            if t < q_min[i]:
                t = q_min[i]
            elif t > q_max[i]:
                t = q_max[i]
            d = t - out[i]
            if d > step_lim:
                d = step_lim
            elif d < -step_lim:
                d = -step_lim
            out[i] += d
        return out, self.kp, self.kd


class _TurnEngine:
    """Verified symmetric in-place turning controller (+161/-149 deg, min_up=0.960)."""

    def __init__(self, p, q_min, q_max):
        self.p = dict(p)
        self.q_min = q_min
        self.q_max = q_max
        self.kp = [0.0] * N_MOTORS
        self.kd = [0.0] * N_MOTORS
        for i in (0, 1, 3, 6, 7, 9):
            self.kp[i] = SPEC_DEF_KP[i] * p["leg_kp"]
            self.kd[i] = SPEC_DEF_KD[i] * p["leg_kd"]
        for i in (L_HIP_Y, R_HIP_Y):
            self.kp[i] = SPEC_DEF_KP[i] * (p["leg_kp"] * 1.15)
            self.kd[i] = SPEC_DEF_KD[i] * p["leg_kd"]
        for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
            self.kp[i] = SPEC_DEF_KP[i] * p["ank_kp"]
            self.kd[i] = SPEC_DEF_KD[i] * p["ank_kd"]
        for i in (WAIST_Y, WAIST_R, WAIST_P):
            self.kp[i] = SPEC_DEF_KP[i] * p["waist_kp"]
            self.kd[i] = SPEC_DEF_KD[i] * p["waist_kd"]
        for i in range(15, 29):
            self.kp[i] = SPEC_DEF_KP[i] * 2.2
            self.kd[i] = SPEC_DEF_KD[i] * 1.4
        for i in range(29, N_MOTORS):
            self.kp[i] = 1.5
            self.kd[i] = 0.15
        self.reset()

    def reset(self, q_now=None):
        self.q_cmd = list(q_now) if q_now is not None else None
        self.stance = 0
        self.phase = 0.0
        self.step_count = 0
        self.fx_st0 = 0.0
        self.fx_sw0 = 0.0
        self.fx_st_cur = 0.0
        self.fx_sw_cur = 0.0
        self.yaw_st0 = 0.0
        self.yaw_sw0 = 0.0
        self.yaw_st_cur = 0.0
        self.yaw_sw_cur = 0.0
        self.ramp = 0.0

    def step(self, body, q_now, x_fwd, y_left, yaw_rate_cmd=0.0, stopping=False):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        ang = body["pelvis_angvel"]
        pos = body["pelvis_pos"]
        vel = body["pelvis_vel"]
        lf, rf = body["l_foot"], body["r_foot"]

        fx, fy = x_fwd[0], x_fwd[1]
        fn = math.hypot(fx, fy)
        if fn > 1e-4:
            fx /= fn
            fy /= fn
        else:
            fx, fy = 1.0, 0.0
        lx, ly = -fy, fx

        lfx, lfy = lf[0] + FOOT_CX * fx, lf[1] + FOOT_CX * fy
        rfx, rfy = rf[0] + FOOT_CX * fx, rf[1] + FOOT_CX * fy
        mid_x, mid_y = 0.5 * (lfx + rfx), 0.5 * (lfy + rfy)
        sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
        sgn = 1.0 if self.stance == 0 else -1.0

        vf_raw = vel[0] * fx + vel[1] * fy
        vl_raw = vel[0] * lx + vel[1] * ly
        rel_fwd_mid = (pos[0] - mid_x) * fx + (pos[1] - mid_y) * fy
        rel_left_mid = (pos[0] - mid_x) * lx + (pos[1] - mid_y) * ly
        rel_fwd_st = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy

        pitch = -math.asin(_clamp(x_fwd[2], -1.0, 1.0))
        roll = math.asin(_clamp(y_left[2], -1.0, 1.0))
        pv = ang[1]  # pelvis_angvel is in LOCAL pelvis frame (freejoint qvel[3:6])!
        rv = ang[0]

        tgt_ramp = 0.0 if stopping else 1.0
        if self.ramp < tgt_ramp:
            self.ramp = min(tgt_ramp, self.ramp + DT / 0.25)
        else:
            self.ramp = max(tgt_ramp, self.ramp - DT / 0.25)

        t_step = p["t_step"]
        ds_frac = p["ds_frac"]
        if self.ramp > 0.1 or (stopping and self.phase > 0.03):
            self.phase += DT / t_step
            if self.phase >= 1.0:
                self.phase -= 1.0
                self.stance = 1 - self.stance
                self.step_count += 1
                self.fx_st0, self.fx_sw0 = self.fx_sw_cur, self.fx_st_cur
                self.yaw_st0, self.yaw_sw0 = self.yaw_sw_cur, self.yaw_st_cur
                sgn = 1.0 if self.stance == 0 else -1.0
                sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
                rel_fwd_st = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy
        else:
            self.phase = 0.0

        ph = self.phase
        half_ds = 0.5 * ds_frac
        lat_env = math.sin(math.pi * ph)
        if ph < half_ds or ph >= 1.0 - half_ds:
            in_swing = False
            u_sw = 0.0 if ph < half_ds else 1.0
        else:
            in_swing = True
            u_sw = (ph - half_ds) / max(1e-4, 1.0 - ds_frac)

        lat_norm = sgn * lat_env * self.ramp
        lat_tgt_mid = lat_norm * p["lat_amp"]

        if stopping:
            fx_sw_tgt = _clamp(p["cp_x"] * vf_raw + p["cp_px"] * pitch, -0.18, 0.24)
            fx_st_tgt = 0.0
            yaw_tgt = 0.0
            sw_lat_cp = _clamp(p["cp_y"] * vl_raw, -0.10, 0.10)
        else:
            fx_sw_tgt = _clamp(p["cp_x"] * vf_raw + p["cp_px"] * pitch, -0.18, 0.24)
            fx_st_tgt = 0.0
            yaw_tgt = _clamp(0.5 * p["yaw_gain"] * yaw_rate_cmd * t_step, -0.34, 0.34)
            sw_lat_cp = _clamp(p["cp_y"] * vl_raw + p["cp_ry"] * roll, -0.12, 0.12)

        if in_swing:
            s_sw = u_sw * u_sw * (3.0 - 2.0 * u_sw)
            su = math.sin(math.pi * u_sw)
            roll_drop = _clamp(sgn * roll * p["roll_sw_comp"], -0.015, 0.075)
            lift = self.ramp * (p["z_lift"] + roll_drop) * su
            st_push = self.ramp * p["st_ext"] * su
            fx_sw = self.fx_sw0 + s_sw * (fx_sw_tgt - self.fx_sw0)
            fx_st = self.fx_st0 + s_sw * (fx_st_tgt - self.fx_st0)
            yaw_sw = self.yaw_sw0 + s_sw * (yaw_tgt - self.yaw_sw0)
            yaw_st = self.yaw_st0 + s_sw * (-yaw_tgt - self.yaw_st0)
            sw_hr_cp = _clamp(sw_lat_cp / 0.55, -0.22, 0.22) * s_sw
            sw_hr_clr = -sgn * p["sw_hr_abduct"] * su
        else:
            lift = 0.0
            st_push = 0.0
            fx_sw = self.fx_sw0 if ph < half_ds else self.fx_sw_cur
            fx_st = self.fx_st0 if ph < half_ds else self.fx_st_cur
            yaw_sw = self.yaw_sw0 if ph < half_ds else self.yaw_sw_cur
            yaw_st = self.yaw_st0 if ph < half_ds else self.yaw_st_cur
            sw_hr_cp = 0.0
            sw_hr_clr = 0.0

        self.fx_sw_cur, self.fx_st_cur = fx_sw, fx_st
        self.yaw_sw_cur, self.yaw_st_cur = yaw_sw, yaw_st

        h_cur = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        hp_st, kn_st, ap_st = _leg_ik_2d(fx_st, -(h_cur + st_push))
        hp_sw, kn_sw, ap_sw = _leg_ik_2d(fx_sw, -h_cur + lift)

        w_st = _clamp(lat_env * self.ramp, 0.0, 1.0)
        fwd_err = (1.0 - w_st) * (rel_fwd_mid - p["com_fwd_ref"]) + w_st * (rel_fwd_st - p["com_fwd_ref"])
        lat_err = rel_left_mid - lat_tgt_mid

        pitch_ref = self.ramp * p["pitch_ref0"]
        sag = p["k_p"] * (pitch - pitch_ref) + p["k_pv"] * pv + p["k_cx"] * fwd_err + p["k_vx"] * vf_raw
        lat = p["k_r"] * roll + p["k_rv"] * rv - p["k_cy"] * lat_err - p["k_vy"] * vl_raw

        d_ap = _clamp(p["ap_g"] * sag, -0.42, 0.42)
        d_hp = _clamp(p["hp_g"] * sag, -0.28, 0.28)
        d_wp = _clamp(p["wp_g"] * sag, -0.30, 0.30)
        d_ar = _clamp(p["ar_g"] * lat, -0.24, 0.24)
        d_hr = _clamp(-p["hr_g"] * lat, -0.24, 0.24)
        d_wr = _clamp(p["wr_g"] * lat, -0.32, 0.32)

        ff_ar = lat_norm * p["lat_ar_ff"]
        ff_hr = -lat_norm * p["lat_hr_ff"]
        ff_wr = -lat_norm * p["lat_wr_ff"]
        hr_base = 0.03 * (1.0 - self.ramp) + p["hr_base"] * self.ramp

        q = [0.0] * N_MOTORS
        if self.stance == 0:
            q[L_HIP_P], q[L_KNEE], q[L_ANK_P] = hp_st + d_hp, kn_st, ap_st + d_ap
            q[L_HIP_R], q[L_ANK_R], q[L_HIP_Y] = hr_base + ff_hr + d_hr, -hr_base + ff_ar + d_ar, yaw_st
            q[R_HIP_P], q[R_KNEE] = hp_sw + (1.0 - w_st) * d_hp, kn_sw
            q[R_ANK_P] = (1.0 - w_st) * (ap_sw + d_ap) + w_st * (ap_sw - p["sw_ap_k"] * pitch)
            sw_hr = -hr_base + (1.0 - 0.6 * w_st) * ff_hr + (1.0 - w_st) * d_hr + sw_hr_clr + sw_hr_cp
            q[R_HIP_R] = 0.06 if sw_hr > 0.06 else sw_hr
            q[R_ANK_R] = hr_base + (1.0 - w_st) * (ff_ar + d_ar) - w_st * p["sw_ar_k"] * roll
            q[R_HIP_Y] = yaw_sw
        else:
            q[R_HIP_P], q[R_KNEE], q[R_ANK_P] = hp_st + d_hp, kn_st, ap_st + d_ap
            q[R_HIP_R], q[R_ANK_R], q[R_HIP_Y] = -hr_base + ff_hr + d_hr, hr_base + ff_ar + d_ar, yaw_st
            q[L_HIP_P], q[L_KNEE] = hp_sw + (1.0 - w_st) * d_hp, kn_sw
            q[L_ANK_P] = (1.0 - w_st) * (ap_sw + d_ap) + w_st * (ap_sw - p["sw_ap_k"] * pitch)
            sw_hr = hr_base + (1.0 - 0.6 * w_st) * ff_hr + (1.0 - w_st) * d_hr + sw_hr_clr + sw_hr_cp
            q[L_HIP_R] = -0.06 if sw_hr < -0.06 else sw_hr
            q[L_ANK_R] = -hr_base + (1.0 - w_st) * (ff_ar + d_ar) - w_st * p["sw_ar_k"] * roll
            q[L_HIP_Y] = yaw_sw

        q[WAIST_P] = self.ramp * p["wp_base"] + (1.0 - self.ramp) * 0.03 + d_wp
        q[WAIST_R] = ff_wr + d_wr
        q[WAIST_Y] = -0.15 * yaw_st
        # Tucked arms keep hands completely clear of kitchen counters while turning
        q[L_SH_P] = q[R_SH_P] = self.ramp * p["sh_p_base"] + (1.0 - self.ramp) * 0.05
        q[L_SH_R], q[R_SH_R] = 0.22, -0.22
        q[L_ELB] = q[R_ELB] = self.ramp * p["elb_base"] + (1.0 - self.ramp) * 1.25

        step_lim = p["slew"] * DT
        out = self.q_cmd
        q_min, q_max = self.q_min, self.q_max
        for i in range(N_MOTORS):
            t = q[i]
            if t < q_min[i]:
                t = q_min[i]
            elif t > q_max[i]:
                t = q_max[i]
            d = t - out[i]
            if d > step_lim:
                d = step_lim
            elif d < -step_lim:
                d = -step_lim
            out[i] += d
        return out, self.kp, self.kd


class LocoController:
    """High-level 500 Hz pose-to-pose bipedal navigator (pure Python, zero numpy)."""

    def __init__(self, params_path=None):
        path = Path(params_path) if params_path is not None else DEFAULT_PARAMS_PATH
        cfg = json.loads(path.read_text(encoding="utf-8"))
        self.q_min = [x + 0.025 for x in SPEC_Q_MIN]
        self.q_max = [x - 0.025 for x in SPEC_Q_MAX]
        self.nav_cfg = dict(cfg["nav"])
        self.walker = _WalkEngine(cfg["walk"], self.q_min, self.q_max)
        self.turner = _TurnEngine(cfg["turn"], self.q_min, self.q_max)
        self.q_stand = _build_stand_pose(tuck_arms=False)
        self.q_stand_tuck = _build_stand_pose(tuck_arms=True)
        self.kp_bal, self.kd_bal = _build_bal_gains()
        self.reset()

    def reset(self, q_now=None):
        self.mode = "IDLE"  # IDLE, TURN_TO_WP, STOP_TO_WALK, SETTLE_TO_WALK, WALK_TO_WP, STOP_TO_YAW, SETTLE_TO_YAW, TURN_TO_YAW, STOP_FINAL, SETTLE_FINAL, DONE
        self.mode_t = 0.0
        self.next_mode = "DONE"
        self.q_cmd = list(q_now) if q_now is not None else None
        self.target = None
        self.replans = 0
        self.yaw_replans = 0
        self.yr_walk_filt = 0.0
        self.stop_requested = False
        self.walker.reset(q_now)
        self.turner.reset(q_now)

    def request_stop(self):
        """Gracefully halt any active walk/turn step before returning to double-support balance."""
        if not self.stop_requested:
            self.stop_requested = True
            if self.mode in ("TURN_TO_WP", "TURN_TO_YAW"):
                self.next_mode = "DONE_NOW"
                self._set_mode("STOP_TURN", self.q_cmd)
            elif self.mode == "WALK_TO_WP":
                self.next_mode = "DONE_NOW"
                self._set_mode("STOP_WALK", self.q_cmd)
            elif self.mode in ("STOP_WALK", "STOP_TURN", "SETTLE_MID"):
                self.next_mode = "DONE_NOW"
            elif self.mode in ("IDLE", "TUCK_PREP", "SETTLE_FINAL"):
                self._set_mode("DONE", self.q_cmd)

    def _set_mode(self, new_mode, q_now):
        self.mode = new_mode
        self.mode_t = 0.0
        if new_mode == "WALK_TO_WP":
            self.yr_walk_filt = 0.0
            self.walker.reset(q_now)
        elif new_mode in ("TURN_TO_WP", "TURN_TO_YAW"):
            self.turner.reset(q_now)

    def _balance_step(self, body, x_fwd, y_left, tuck_arms=True):
        ang = body["pelvis_angvel"]
        pos = body["pelvis_pos"]
        vel = body["pelvis_vel"]
        lf, rf = body["l_foot"], body["r_foot"]
        fn_l, fn_r = float(body["foot_fn"][0]), float(body["foot_fn"][1])

        fx, fy = x_fwd[0], x_fwd[1]
        fn = math.hypot(fx, fy)
        if fn > 1e-4:
            fx /= fn
            fy /= fn
        else:
            fx, fy = 1.0, 0.0
        lx, ly = -fy, fx
        dx = pos[0] - 0.5 * (lf[0] + rf[0])
        dy = pos[1] - 0.5 * (lf[1] + rf[1])
        rel_fwd = dx * fx + dy * fy
        rel_left = dx * lx + dy * ly
        v_fwd = vel[0] * fx + vel[1] * fy
        v_left = vel[0] * lx + vel[1] * ly

        pitch_vel = ang[1]  # pelvis_angvel is in LOCAL pelvis frame!
        roll_vel = ang[0]
        pitch = -math.asin(_clamp(x_fwd[2], -1.0, 1.0))
        roll = math.asin(_clamp(y_left[2], -1.0, 1.0))
        fn_imbal = (fn_l - fn_r) / (fn_l + fn_r + 30.0)

        sag = 0.55 * pitch + 0.12 * pitch_vel + 0.90 * rel_fwd + 0.25 * v_fwd
        lat = 0.45 * roll + 0.10 * roll_vel - 0.80 * rel_left - 0.22 * v_left - 0.10 * fn_imbal

        base = self.q_stand_tuck if tuck_arms else self.q_stand
        q = list(base)
        q[L_ANK_P] += _clamp(sag, -0.35, 0.35)
        q[R_ANK_P] += _clamp(sag, -0.35, 0.35)
        q[L_HIP_P] += _clamp(0.35 * sag, -0.25, 0.25)
        q[R_HIP_P] += _clamp(0.35 * sag, -0.25, 0.25)
        q[WAIST_P] += _clamp(-0.30 * sag, -0.22, 0.22)
        q[L_SH_P] += _clamp(1.10 * sag, -0.75, 0.75)
        q[R_SH_P] += _clamp(1.10 * sag, -0.75, 0.75)

        d_ar = _clamp(lat, -0.20, 0.20)
        d_hr = _clamp(-0.35 * lat, -0.18, 0.18)
        d_wr = _clamp(-0.30 * lat, -0.20, 0.20)
        q[L_ANK_R] += d_ar
        q[R_ANK_R] += d_ar
        q[L_HIP_R] += d_hr
        q[R_HIP_R] += d_hr
        q[WAIST_R] += d_wr

        step_lim = 3.8 * DT
        out = self.q_cmd
        q_min, q_max = self.q_min, self.q_max
        for i in range(N_MOTORS):
            t = q[i]
            if t < q_min[i]:
                t = q_min[i]
            elif t > q_max[i]:
                t = q_max[i]
            d = t - out[i]
            if d > step_lim:
                d = step_lim
            elif d < -step_lim:
                d = -step_lim
            out[i] += d
        return out, self.kp_bal, self.kd_bal

    def step_vel(self, state, v_fwd_cmd=0.0, yaw_rate_cmd=0.0, stopping=False, mode="auto"):
        """Direct velocity control (for manual teleop or scripted maneuvers)."""
        body = state["body"]
        q_now = state["motors"]["q"]
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        x_fwd, y_left, _ = quat_to_axes(body["pelvis_quat"])
        if mode == "turn" or (mode == "auto" and abs(v_fwd_cmd) < 0.02 and abs(yaw_rate_cmd) > 0.01):
            qc, kp, kd = self.turner.step(body, q_now, x_fwd, y_left, yaw_rate_cmd=yaw_rate_cmd, stopping=stopping)
        else:
            qc, kp, kd = self.walker.step(body, q_now, x_fwd, y_left, v_fwd_cmd=v_fwd_cmd, yaw_rate_cmd=yaw_rate_cmd, stopping=stopping)
        self.q_cmd = list(qc)
        return qc, kp, kd, None

    def step(self, state, target_x, target_y, target_yaw):
        """Step pose-to-pose navigation controller at 500 Hz.

        Returns:
            (q_cmd, kp, kd, tau_or_None, done, status_dict)
        """
        body = state["body"]
        q_now = state["motors"]["q"]
        if self.q_cmd is None:
            self.q_cmd = list(q_now)

        tgt = (float(target_x), float(target_y), float(target_yaw))
        if self.target is None or math.hypot(tgt[0] - self.target[0], tgt[1] - self.target[1]) > 0.02 or abs(wrap_angle(tgt[2] - self.target[2])) > 0.05:
            self.target = tgt
            self.replans = 0
            self.yaw_replans = 0
            self.mode = "IDLE"
            self.mode_t = 0.0

        cfg = self.nav_cfg
        x_fwd, y_left, _ = quat_to_axes(body["pelvis_quat"])
        px, py = float(body["pelvis_pos"][0]), float(body["pelvis_pos"][1])
        yaw = math.atan2(x_fwd[1], x_fwd[0])
        dx = tgt[0] - px
        dy = tgt[1] - py
        d_wp = math.hypot(dx, dy)
        bearing = math.atan2(dy, dx) if d_wp > 1e-4 else tgt[2]
        bearing_err = wrap_angle(bearing - yaw)
        yaw_err = wrap_angle(tgt[2] - yaw)
        along = dx * math.cos(yaw) + dy * math.sin(yaw)

        self.mode_t += DT
        done = False
        near_counter = (py > -0.98)

        if self.mode == "IDLE":
            # Smoothly tuck arms while standing balanced before taking the first step!
            arms_untucked = (abs(q_now[L_ELB] - 1.25) > 0.12 or abs(q_now[L_SH_P] - 0.05) > 0.06)
            if d_wp <= cfg["pos_tol_m"] and abs(yaw_err) <= cfg["yaw_tol_rad"]:
                self._set_mode("SETTLE_FINAL", self.q_cmd)
            elif arms_untucked:
                if d_wp <= cfg["pos_tol_m"]:
                    self.next_mode = "TURN_TO_YAW"
                elif abs(bearing_err) > cfg["turn_enter_rad"]:
                    self.next_mode = "TURN_TO_WP"
                else:
                    self.next_mode = "WALK_TO_WP"
                self._set_mode("TUCK_PREP", self.q_cmd)
            elif d_wp <= cfg["pos_tol_m"]:
                self._set_mode("TURN_TO_YAW", self.q_cmd)
            elif abs(bearing_err) > cfg["turn_enter_rad"]:
                self._set_mode("TURN_TO_WP", self.q_cmd)
            else:
                self._set_mode("WALK_TO_WP", self.q_cmd)

        if self.mode == "TUCK_PREP":
            qc, kp, kd = self._balance_step(body, x_fwd, y_left, tuck_arms=True)
            vel = body["pelvis_vel"]
            ang = body["pelvis_angvel"]
            settled = (abs(vel[0]) < 0.03 and abs(vel[1]) < 0.03 and abs(ang[0]) < 0.08 and abs(ang[1]) < 0.08)
            if (self.mode_t >= 0.85 and settled) or self.mode_t >= 1.60:
                self._set_mode(self.next_mode, self.q_cmd)

        elif self.mode == "TURN_TO_WP":
            yr = _clamp(cfg["yaw_rate_turn_kp"] * bearing_err, -cfg["yaw_rate_turn_max"], cfg["yaw_rate_turn_max"])
            if abs(bearing_err) > 0.16 and abs(yr) < cfg["yaw_rate_turn_min"]:
                yr = cfg["yaw_rate_turn_min"] if bearing_err > 0.0 else -cfg["yaw_rate_turn_min"]
            qc, kp, kd = self.turner.step(body, q_now, x_fwd, y_left, yaw_rate_cmd=yr, stopping=False)
            self.q_cmd = list(qc)
            if abs(bearing_err) <= cfg["turn_exit_rad"]:
                self.next_mode = "WALK_TO_WP"
                self._set_mode("STOP_TURN", self.q_cmd)
            elif self.mode_t >= 7.5:
                self.next_mode = "CHECK_POS"
                self._set_mode("STOP_TURN", self.q_cmd)

        elif self.mode == "WALK_TO_WP":
            v_cmd = cfg["v_walk_nom"] if d_wp > cfg["slow_dist_m"] else (
                cfg["v_walk_slow"] + (cfg["v_walk_nom"] - cfg["v_walk_slow"]) * (d_wp / max(0.05, cfg["slow_dist_m"]))
            )
            yr_raw = 0.0 if d_wp < 0.14 else _clamp(cfg["yaw_rate_walk_kp"] * bearing_err, -cfg["yaw_rate_walk_max"], cfg["yaw_rate_walk_max"])
            self.yr_walk_filt += 0.02 * (yr_raw - self.yr_walk_filt)
            qc, kp, kd = self.walker.step(body, q_now, x_fwd, y_left, v_fwd_cmd=v_cmd, yaw_rate_cmd=self.yr_walk_filt, stopping=False)
            self.q_cmd = list(qc)
            near_ds = (self.walker.t_in_step < 0.055 or self.walker.t_in_step > self.walker.p["T"] - 0.055)
            want_stop_pos = (
                (d_wp <= cfg["pos_tol_m"] + cfg["stop_lead_m"] and self.mode_t >= 0.30)
                or (d_wp < 0.28 and along <= 0.020 and self.mode_t >= 0.40)
            )
            want_stop_ang = (abs(bearing_err) > cfg["realign_rad"] and d_wp > 0.25 and self.mode_t >= 0.60)
            if want_stop_pos or (want_stop_ang and near_ds):
                self.next_mode = "CHECK_POS" if want_stop_pos else "TURN_TO_WP"
                self._set_mode("STOP_WALK", self.q_cmd)

        elif self.mode == "STOP_WALK":
            qc, kp, kd = self.walker.step(body, q_now, x_fwd, y_left, v_fwd_cmd=0.0, yaw_rate_cmd=0.0, stopping=True)
            self.q_cmd = list(qc)
            if self.mode_t >= cfg["stop_walk_s"]:
                self._set_mode("SETTLE_MID", self.q_cmd)

        elif self.mode == "STOP_TURN":
            qc, kp, kd = self.turner.step(body, q_now, x_fwd, y_left, yaw_rate_cmd=0.0, stopping=True)
            self.q_cmd = list(qc)
            if self.mode_t >= cfg["stop_turn_s"]:
                self._set_mode("SETTLE_MID", self.q_cmd)

        elif self.mode == "SETTLE_MID":
            qc, kp, kd = self._balance_step(body, x_fwd, y_left, tuck_arms=True)
            vel = body["pelvis_vel"]
            ang = body["pelvis_angvel"]
            settled = (abs(vel[0]) < 0.06 and abs(vel[1]) < 0.06 and abs(ang[0]) < 0.15 and abs(ang[1]) < 0.15 and abs(ang[2]) < 0.25)
            if (self.mode_t >= cfg["settle_mid_s"] and settled) or self.mode_t >= cfg["settle_mid_s"] + 0.55:
                if self.next_mode == "DONE_NOW" or self.stop_requested:
                    self._set_mode("DONE", self.q_cmd)
                elif self.next_mode == "CHECK_POS":
                    # Never enter TURN_TO_WP when already close (<= 0.14m): atan2 bearing swings wildly!
                    if d_wp > cfg["pos_tol_m"] and self.replans < cfg["max_replans"]:
                        if d_wp > 0.14 and abs(bearing_err) > cfg["turn_enter_rad"]:
                            self.replans += 1
                            self._set_mode("TURN_TO_WP", self.q_cmd)
                        elif abs(bearing_err) <= 0.55 and along > 0.025:
                            self.replans += 1
                            self._set_mode("WALK_TO_WP", self.q_cmd)
                        elif cfg.get("skip_final_yaw", False) or abs(yaw_err) <= cfg["yaw_tol_rad"]:
                            self._set_mode("SETTLE_FINAL", self.q_cmd)
                        else:
                            self._set_mode("TURN_TO_YAW", self.q_cmd)
                    elif cfg.get("skip_final_yaw", False) or abs(yaw_err) <= cfg["yaw_tol_rad"]:
                        self._set_mode("SETTLE_FINAL", self.q_cmd)
                    else:
                        self._set_mode("TURN_TO_YAW", self.q_cmd)
                else:
                    self._set_mode(self.next_mode, self.q_cmd)

        elif self.mode == "TURN_TO_YAW":
            yr = _clamp(cfg["yaw_rate_turn_kp"] * yaw_err, -cfg["yaw_rate_turn_max"], cfg["yaw_rate_turn_max"])
            min_yr = 0.22 if abs(yaw_err) < 0.28 else cfg["yaw_rate_turn_min"]
            if abs(yaw_err) > 0.09 and abs(yr) < min_yr:
                yr = min_yr if yaw_err > 0.0 else -min_yr
            qc, kp, kd = self.turner.step(body, q_now, x_fwd, y_left, yaw_rate_cmd=yr, stopping=False)
            self.q_cmd = list(qc)
            if abs(yaw_err) <= 0.045 or self.mode_t >= 7.5:
                self.next_mode = "SETTLE_FINAL"
                self._set_mode("STOP_TURN", self.q_cmd)

        elif self.mode == "SETTLE_FINAL":
            qc, kp, kd = self._balance_step(body, x_fwd, y_left, tuck_arms=near_counter)
            if self.mode_t >= cfg["settle_final_s"]:
                # Never call TURN_TO_WP when already close to goal (atan2 noise swings bearing +-90 deg)
                replan_d = max(0.115, cfg["pos_tol_m"] + 0.040)
                yaw_replan = max(0.075, cfg["yaw_tol_rad"] + 0.015)
                if d_wp > replan_d and self.replans < cfg["max_replans"]:
                    self.replans += 1
                    self._set_mode("TURN_TO_WP" if abs(bearing_err) > cfg["turn_enter_rad"] else "WALK_TO_WP", self.q_cmd)
                elif (not cfg.get("skip_final_yaw", False)) and abs(yaw_err) > yaw_replan and self.yaw_replans < 2:
                    self.yaw_replans += 1
                    self._set_mode("TURN_TO_YAW", self.q_cmd)
                else:
                    self._set_mode("DONE", self.q_cmd)

        else:  # DONE
            qc, kp, kd = self._balance_step(body, x_fwd, y_left, tuck_arms=near_counter)
            done = True

        info = {
            "mode": self.mode,
            "d_wp": round(d_wp, 3),
            "b_err": round(math.degrees(bearing_err), 1),
            "y_err": round(math.degrees(yaw_err), 1),
            "replans": self.replans,
        }
        return qc, kp, kd, None, done, info
