"""L1: capture-point stepping gaits sharing one leg-IK, frame, gain and slew base (500 Hz, zero numpy)."""
import math

from l0_com import FOOT_CENTER_X
from l0_spec import (
    DT, L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_SH_P, L_SH_R,
    N_MOTORS, R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_HIP_Y, R_KNEE, R_SH_P, R_SH_R,
    WAIST_P, WAIST_R, WAIST_Y, clamp, heading, slew_into, tilt,
)

L1, L2 = 0.3366, 0.3000
LEGS = (L_HIP_P, L_HIP_R, L_KNEE, R_HIP_P, R_HIP_R, R_KNEE)
HIP_YAWS = (L_HIP_Y, R_HIP_Y)
ANKLES = (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R)
WAIST = (WAIST_Y, WAIST_R, WAIST_P)
ARMS = range(15, 29)


def leg_ik_2d(fx, fz):
    r2 = fx * fx + fz * fz
    r = math.sqrt(r2)
    r_max = L1 + L2 - 0.004
    if r > r_max:
        s = r_max / r
        fx, fz, r, r2 = fx * s, fz * s, r_max, r_max * r_max
    elif r < 0.16:
        s = 0.16 / r
        fx, fz, r, r2 = fx * s, fz * s, 0.16, 0.0256
    kn = math.acos(clamp((r2 - L1 * L1 - L2 * L2) / (2.0 * L1 * L2), -1.0, 1.0))
    hp = math.atan2(-fx, -fz) - math.acos(clamp((L1 * L1 + r2 - L2 * L2) / (2.0 * L1 * r), -1.0, 1.0))
    return hp, kn, -(hp + kn)


def leg_ik_3d(fx, fy, fz):
    hr = math.atan2(fy, 0.15 if -fz < 0.15 else -fz)
    hp, kn, ap = leg_ik_2d(fx, -math.hypot(fy, fz))
    return hp, hr, kn, ap, -hr


class Gait:
    """Gains, stance bookkeeping, heading frame and command slew common to both gaits.

    stance 0 stands on the left foot, stance 1 on the right; sgn is +1 / -1 respectively.
    """

    RAMP_S = 0.25

    def __init__(self, robot, p, groups):
        self.p = dict(p)
        self.q_min, self.q_max = robot.servo_limits()
        self.kp, self.kd = robot.gain_table(groups, hand=(1.5, 0.15))
        self.reset()

    def reset(self, q_now=None):
        self.q_cmd = list(q_now) if q_now is not None else None
        self.stance, self.ramp = 0, 0.0

    def _ramp(self, stopping):
        tgt = 0.0 if stopping else 1.0
        rate = DT / self.RAMP_S
        self.ramp = min(tgt, self.ramp + rate) if self.ramp < tgt else max(tgt, self.ramp - rate)

    def _frame(self, body, x_fwd, y_left):
        """Heading axes, sole centres, and pelvis tilt."""
        fx, fy = heading(x_fwd)
        lf, rf = body["l_foot"], body["r_foot"]
        soles = (
            (lf[0] + FOOT_CENTER_X * fx, lf[1] + FOOT_CENTER_X * fy),
            (rf[0] + FOOT_CENTER_X * fx, rf[1] + FOOT_CENTER_X * fy),
        )
        return fx, fy, soles, tilt(x_fwd, y_left)

    def _emit(self, q):
        lim = self.p["slew"] * DT
        return slew_into(self.q_cmd, q, self.q_min, self.q_max, lim), self.kp, self.kd


class WalkPrim(Gait):
    """3D-IK LIPM capture-point forward walker. Foot state is [x, y, yaw] per side in the hip frame."""

    RAMP_S = 0.30

    def __init__(self, robot, p):
        super().__init__(robot, p, (
            (LEGS, p["kp_leg"], p["kd_leg"]),
            (HIP_YAWS, p["kp_leg"], max(1.8, p["kd_leg"] * 0.85), 1.2),
            (ANKLES, p["kp_ank"], p["kd_ank"]),
            (WAIST, 2.6, 2.1),
            (ARMS, 2.2, 1.6),
        ))

    def reset(self, q_now=None):
        super().reset(q_now)
        self.t_in_step = 0.0
        self.foot = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
        self.st0 = self.sw0 = (0.0, 0.0, 0.0)
        self.vf_est = self.vl_est = 0.0

    def _advance_clock(self, stopping, foot_fn):
        T = self.p["T"]
        if self.ramp > 0.08 or (stopping and self.t_in_step > 0.01):
            self.t_in_step += DT
            if self.t_in_step >= T or (self.t_in_step >= T * self.p.get("td", 9.0) and foot_fn[1 - self.stance] > 25.0):
                self.t_in_step = max(0.0, self.t_in_step - T)
                self.stance = 1 - self.stance
                self.st0, self.sw0 = tuple(self.foot[self.stance]), tuple(self.foot[1 - self.stance])
        else:
            self.t_in_step = 0.0

    def step(self, body, q_now, x_fwd, y_left, v_fwd=0.0, yaw_rate=0.0, stopping=False):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        T, omega = p["T"], 3.797
        ang, pos, vel = body["pelvis_angvel"], body["pelvis_pos"], body["pelvis_vel"]
        fx, fy, soles, (pitch, roll) = self._frame(body, x_fwd, y_left)
        lx, ly = -fy, fx
        self.vf_est += p.get("v_a", 0.14) * (vel[0] * fx + vel[1] * fy - self.vf_est)
        self.vl_est += p.get("v_a", 0.14) * (vel[0] * lx + vel[1] * ly - self.vl_est)
        self._ramp(stopping)
        self._advance_clock(stopping, body["foot_fn"])

        u = clamp(self.t_in_step / T, 0.0, 1.0)
        sgn = 1.0 if self.stance == 0 else -1.0
        ue = min(1.0, u / p.get("sw_e", 1.0))
        s, su = ue * ue * (3.0 - 2.0 * ue), math.sin(math.pi * u)
        lift, st_push = self.ramp * p["z_lift"] * su * su, self.ramp * p["st_ext"] * su
        (lsx, lsy), (rsx, rsy) = soles
        rel_f = (pos[0] - soles[self.stance][0]) * fx + (pos[1] - soles[self.stance][1]) * fy
        rel_l = (pos[0] - 0.5 * (lsx + rsx)) * lx + (pos[1] - 0.5 * (lsy + rsy)) * ly
        st_y = -sgn * p["y_sway"] * su * self.ramp

        if stopping:
            yaw_t, fx_st_t = 0.0, 0.0
            fx_sw_t = clamp(p["k_cp_x"] * self.vf_est / omega + p["k_cp_px"] * pitch, -p.get("fx_lo", 0.18), p.get("fx_hi", 0.24))
        else:
            xs = p["step_x_ff"] * v_fwd * T
            fx_sw_t = clamp(0.5 * xs + p["k_cp_x"] * (self.vf_est - v_fwd) / omega + p["k_cp_px"] * pitch, -p.get("fx_lo", 0.18), p.get("fx_hi", 0.26))
            fx_st_t = clamp(-p["st_push_x"] * xs, -0.16, 0.16)
            yaw_t = clamp(0.5 * p["yaw_gain"] * yaw_rate * T, -0.32, 0.32)
        fy_sw_t = clamp(-sgn * p["half_w"] + p["k_cp_y"] * self.vl_est / omega - p["k_cp_ry"] * roll - 0.5 * st_y, -p.get("fy_lim", 0.17), p.get("fy_lim", 0.17))
        fy_sw_t = sgn * min(sgn * fy_sw_t, sgn * st_y + p.get("sep", 0.055))

        st0, sw0 = self.st0, self.sw0
        st = [
            st0[0] + s * (fx_st_t - st0[0]),
            (st0[1] + s * (st_y - st0[1])) if stopping else st_y,
            st0[2] + s * (-yaw_t - st0[2]),
        ]
        sw = [sw0[0] + s * (fx_sw_t - sw0[0]), sw0[1] + s * (fy_sw_t - sw0[1]), sw0[2] + s * (yaw_t - sw0[2])]
        self.foot = [st, sw] if self.stance == 0 else [sw, st]
        h_cur = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        hp_st, hr_st, kn_st, ap_st, ar_st = leg_ik_3d(st[0], st[1], -(h_cur + st_push))
        hp_sw, hr_sw, kn_sw, ap_sw, ar_sw = leg_ik_3d(sw[0], sw[1], -h_cur + lift)

        pref = self.ramp * (p["pitch_ref"] + p["fwd_lean"] * v_fwd)
        sag = p["k_p"] * (pitch - pref) + p["k_pv"] * ang[1] + p["k_cx"] * (rel_f - p["cx_ref"]) + p["k_vx"] * (self.vf_est - v_fwd)
        lat = p["k_r"] * roll + p["k_rv"] * ang[0] - p["k_cy"] * (rel_l - sgn * p["y_sway"] * su * self.ramp) - p["k_vy"] * self.vl_est
        d_ap, d_hp, d_ar = clamp(sag, -0.40, 0.40), clamp(p["hp_g"] * sag, -0.30, 0.30), clamp(lat, -0.25, 0.25)

        q = [0.0] * N_MOTORS
        a, b = (0, 6) if self.stance == 0 else (6, 0)
        q[a:a + 6] = [hp_st + d_hp, hr_st, st[2], kn_st, ap_st + d_ap, ar_st + d_ar]
        q[b:b + 6] = [hp_sw, hr_sw, sw[2], kn_sw, ap_sw - pitch, ar_sw - roll]
        q[WAIST_P] = self.ramp * p["wp"] + (1.0 - self.ramp) * 0.03 + clamp(p["wp_g"] * sag, -0.35, 0.35)
        q[WAIST_R] = clamp(p["wr_g"] * lat, -0.35, 0.35) - sgn * p["wr_sway"] * su * self.ramp
        q[WAIST_Y] = -0.18 * st[2]
        sp_b, d_sp = self.ramp * p["sp"] + (1.0 - self.ramp) * 0.05, clamp(p["sp_g"] * sag, -0.90, 0.90)
        asw = p["arm_sw"] * (self.foot[0][0] - self.foot[1][0])
        q[L_SH_P], q[R_SH_P], q[L_SH_R], q[R_SH_R] = sp_b + d_sp + asw, sp_b + d_sp - asw, 0.22, -0.22
        q[L_ELB] = q[R_ELB] = self.ramp * p["elb"] + (1.0 - self.ramp) * 1.25
        return self._emit(q)


class TurnPrim(Gait):
    """Yaw-invariant capture-point in-place turner and omnidirectional CoM-bias micro-stepper."""

    def __init__(self, robot, p):
        super().__init__(robot, p, (
            (LEGS, p["leg_kp"], p["leg_kd"]),
            (HIP_YAWS, p["leg_kp"], p["leg_kd"], 1.15),
            (ANKLES, p["ank_kp"], p["ank_kd"]),
            (WAIST, p["waist_kp"], p["waist_kd"]),
            (ARMS, 2.2, 1.4),
        ))

    def reset(self, q_now=None):
        super().reset(q_now)
        self.phase = 0.0
        self.st0 = self.sw0 = self.st_c = self.sw_c = (0.0, 0.0)

    def _advance_clock(self, stopping, foot_fn):
        if self.ramp > 0.1 or (stopping and self.phase > 0.03):
            self.phase += DT / self.p["t_step"]
            if self.phase >= 1.0:
                self.phase -= 1.0
                self.stance = 1 - self.stance
                self.st0, self.sw0 = self.sw_c, self.st_c
        else:
            self.phase = 0.0

    def step(self, body, q_now, x_fwd, y_left, yaw_rate=0.0, stopping=False, fwd_bias=0.0, lat_bias=0.0, step_f=0.0, step_l=0.0):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        ang, pos, vel = body["pelvis_angvel"], body["pelvis_pos"], body["pelvis_vel"]
        fx, fy, soles, (pitch, roll) = self._frame(body, x_fwd, y_left)
        lx, ly = -fy, fx
        self._ramp(stopping)
        self._advance_clock(stopping, body["foot_fn"])
        sgn = 1.0 if self.stance == 0 else -1.0
        (lsx, lsy), (rsx, rsy) = soles
        mx, my = 0.5 * (lsx + rsx), 0.5 * (lsy + rsy)
        sfx, sfy = soles[self.stance]
        vf = vel[0] * fx + vel[1] * fy
        vl = vel[0] * lx + vel[1] * ly
        rf_m = (pos[0] - mx) * fx + (pos[1] - my) * fy - fwd_bias
        rl_m = (pos[0] - mx) * lx + (pos[1] - my) * ly - lat_bias
        rf_s = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy - fwd_bias

        t_step, dsf = p["t_step"], p["ds_frac"]
        ph, hds = self.phase, 0.5 * dsf
        lenv = math.sin(math.pi * ph)
        in_sw = hds <= ph < 1.0 - hds
        lnorm = sgn * lenv * self.ramp
        fx_sw_t = clamp(p["cp_x"] * vf + p["cp_px"] * pitch - step_f, -0.18, 0.24)
        yaw_t = 0.0 if stopping else clamp(0.5 * p["yaw_gain"] * yaw_rate * t_step, -0.34, 0.34)
        sw_lcp = clamp(p["cp_y"] * vl, -0.10, 0.10) if stopping else clamp(p["cp_y"] * vl + p["cp_ry"] * roll + step_l, -0.12, 0.12)

        lift = st_p = sw_hrcp = sw_hrcl = 0.0
        if in_sw:
            u_sw = (ph - hds) / max(1e-4, 1.0 - dsf)
            s_sw, su = u_sw * u_sw * (3.0 - 2.0 * u_sw), math.sin(math.pi * u_sw)
            lift = self.ramp * (p["z_lift"] + clamp(sgn * roll * p["roll_sw_comp"], -0.015, 0.075)) * su
            st_p = self.ramp * p["st_ext"] * su
            sw = (self.sw0[0] + s_sw * (fx_sw_t - self.sw0[0]), self.sw0[1] + s_sw * (yaw_t - self.sw0[1]))
            st = (self.st0[0] * (1.0 - s_sw), self.st0[1] + s_sw * (-yaw_t - self.st0[1]))
            sw_hrcp, sw_hrcl = clamp(sw_lcp / 0.55, -0.22, 0.22) * s_sw, -sgn * p["sw_hr_abduct"] * su
        elif ph < hds:
            sw, st = self.sw0, self.st0
        else:
            sw, st = self.sw_c, self.st_c
        self.sw_c, self.st_c = sw, st

        hc = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        hp_st, kn_st, ap_st = leg_ik_2d(st[0], -(hc + st_p))
        hp_sw, kn_sw, ap_sw = leg_ik_2d(sw[0], -hc + lift)
        ws = clamp(lenv * self.ramp, 0.0, 1.0)
        sag = p["k_p"] * (pitch - self.ramp * p["pitch_ref0"]) + p["k_pv"] * ang[1] + p["k_cx"] * ((1.0 - ws) * rf_m + ws * rf_s - p["com_fwd_ref"]) + p["k_vx"] * vf
        lat = p["k_r"] * roll + p["k_rv"] * ang[0] - p["k_cy"] * (rl_m - lnorm * p["lat_amp"]) - p["k_vy"] * vl
        d_ap, d_hp, d_wp = clamp(p["ap_g"] * sag, -0.42, 0.42), clamp(p["hp_g"] * sag, -0.28, 0.28), clamp(p["wp_g"] * sag, -0.30, 0.30)
        d_ar, d_hr, d_wr = clamp(p["ar_g"] * lat, -0.24, 0.24), clamp(-p["hr_g"] * lat, -0.24, 0.24), clamp(p["wr_g"] * lat, -0.32, 0.32)
        ff_ar, ff_hr, ff_wr = lnorm * p["lat_ar_ff"], -lnorm * p["lat_hr_ff"], -lnorm * p["lat_wr_ff"]
        hrb = 0.03 * (1.0 - self.ramp) + p["hr_base"] * self.ramp
        hrs = sgn * hrb

        q = [0.0] * N_MOTORS
        a, b = (0, 6) if self.stance == 0 else (6, 0)
        q[a:a + 6] = [hp_st + d_hp, hrs + ff_hr + d_hr, st[1], kn_st, ap_st + d_ap, -hrs + ff_ar + d_ar]
        sw_hr = -hrs + (1.0 - 0.6 * ws) * ff_hr + (1.0 - ws) * d_hr + sw_hrcl + sw_hrcp
        q[b:b + 6] = [
            hp_sw + (1.0 - ws) * d_hp, sgn * min(0.06, sgn * sw_hr), sw[1], kn_sw,
            (1.0 - ws) * (ap_sw + d_ap) + ws * (ap_sw - p["sw_ap_k"] * pitch),
            hrs + (1.0 - ws) * (ff_ar + d_ar) - ws * p["sw_ar_k"] * roll,
        ]
        q[WAIST_P], q[WAIST_R], q[WAIST_Y] = self.ramp * p["wp_base"] + (1.0 - self.ramp) * 0.03 + d_wp, ff_wr + d_wr, -0.15 * st[1]
        q[L_SH_P] = q[R_SH_P] = self.ramp * p["sh_p_base"] + (1.0 - self.ramp) * 0.05
        q[L_SH_R], q[R_SH_R] = 0.22, -0.22
        q[L_ELB] = q[R_ELB] = self.ramp * p["elb_base"] + (1.0 - self.ramp) * 1.25
        return self._emit(q)
