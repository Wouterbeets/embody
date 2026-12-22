"""Layer 0 yaw-invariant capture-point turner & omnidirectional micro-stepper primitive (500 Hz)."""
import math

from prim_gait_walk import FOOT_CX, leg_ik_2d
from prim_spec import (
    DT, L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_SH_P, L_SH_R,
    N_MOTORS, R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_HIP_Y, R_KNEE, R_SH_P, R_SH_R,
    WAIST_P, WAIST_R, WAIST_Y, clamp,
)


class TurnPrim:
    """500 Hz capture-point in-place turner and omnidirectional CoM-bias micro-stepper."""

    def __init__(self, robot, p):
        self.p = dict(p)
        self.q_min = [x + 0.025 for x in robot.q_min]
        self.q_max = [x - 0.025 for x in robot.q_max]
        kp, kd = [0.0] * N_MOTORS, [0.0] * N_MOTORS
        for i in (0, 1, 3, 6, 7, 9):
            kp[i], kd[i] = robot.def_kp[i] * p["leg_kp"], robot.def_kd[i] * p["leg_kd"]
        for i in (L_HIP_Y, R_HIP_Y):
            kp[i], kd[i] = robot.def_kp[i] * p["leg_kp"] * 1.15, robot.def_kd[i] * p["leg_kd"]
        for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
            kp[i], kd[i] = robot.def_kp[i] * p["ank_kp"], robot.def_kd[i] * p["ank_kd"]
        for i in (WAIST_Y, WAIST_R, WAIST_P):
            kp[i], kd[i] = robot.def_kp[i] * p["waist_kp"], robot.def_kd[i] * p["waist_kd"]
        for i in range(15, 29):
            kp[i], kd[i] = robot.def_kp[i] * 2.2, robot.def_kd[i] * 1.4
        for i in range(29, N_MOTORS):
            kp[i], kd[i] = 1.5, 0.15
        self.kp, self.kd = kp, kd
        self.reset()

    def reset(self, q_now=None):
        self.q_cmd = list(q_now) if q_now is not None else None
        self.stance, self.phase, self.ramp = 0, 0.0, 0.0
        self.fx_st0 = self.fx_sw0 = self.fx_st_c = self.fx_sw_c = 0.0
        self.yw_st0 = self.yw_sw0 = self.yw_st_c = self.yw_sw_c = 0.0

    def step(self, body, q_now, x_fwd, y_left, yaw_rate=0.0, stopping=False, fwd_bias=0.0, lat_bias=0.0, step_f=0.0, step_l=0.0):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        ang, pos, vel = body["pelvis_angvel"], body["pelvis_pos"], body["pelvis_vel"]
        lf, rf = body["l_foot"], body["r_foot"]
        fn = math.hypot(x_fwd[0], x_fwd[1])
        fx, fy = (x_fwd[0] / fn, x_fwd[1] / fn) if fn > 1e-4 else (1.0, 0.0)
        lx, ly = -fy, fx
        lfx, lfy = lf[0] + FOOT_CX * fx, lf[1] + FOOT_CX * fy
        rfx, rfy = rf[0] + FOOT_CX * fx, rf[1] + FOOT_CX * fy
        mx, my = 0.5 * (lfx + rfx), 0.5 * (lfy + rfy)
        sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
        sgn = 1.0 if self.stance == 0 else -1.0

        vf = vel[0] * fx + vel[1] * fy
        vl = vel[0] * lx + vel[1] * ly
        rf_m = (pos[0] - mx) * fx + (pos[1] - my) * fy - fwd_bias
        rl_m = (pos[0] - mx) * lx + (pos[1] - my) * ly - lat_bias
        rf_s = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy - fwd_bias
        pitch, roll = -math.asin(clamp(x_fwd[2], -1.0, 1.0)), math.asin(clamp(y_left[2], -1.0, 1.0))

        tgt_r = 0.0 if stopping else 1.0
        self.ramp = min(tgt_r, self.ramp + DT / 0.25) if self.ramp < tgt_r else max(tgt_r, self.ramp - DT / 0.25)
        t_step, dsf = p["t_step"], p["ds_frac"]
        if self.ramp > 0.1 or (stopping and self.phase > 0.03):
            self.phase += DT / t_step
            if self.phase >= 1.0:
                self.phase -= 1.0
                self.stance = 1 - self.stance
                self.fx_st0, self.fx_sw0 = self.fx_sw_c, self.fx_st_c
                self.yw_st0, self.yw_sw0 = self.yw_sw_c, self.yw_st_c
                sgn = 1.0 if self.stance == 0 else -1.0
                sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
                rf_s = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy - fwd_bias
        else:
            self.phase = 0.0

        ph, hds = self.phase, 0.5 * dsf
        lenv = math.sin(math.pi * ph)
        in_sw = hds <= ph < 1.0 - hds
        u_sw = ((ph - hds) / max(1e-4, 1.0 - dsf)) if in_sw else (0.0 if ph < hds else 1.0)
        lnorm = sgn * lenv * self.ramp
        fx_sw_t = clamp(p["cp_x"] * vf + p["cp_px"] * pitch - step_f, -0.18, 0.24)
        yaw_t = 0.0 if stopping else clamp(0.5 * p["yaw_gain"] * yaw_rate * t_step, -0.34, 0.34)
        sw_lcp = clamp(p["cp_y"] * vl, -0.10, 0.10) if stopping else clamp(p["cp_y"] * vl + p["cp_ry"] * roll + step_l, -0.12, 0.12)

        if in_sw:
            s_sw, su = u_sw * u_sw * (3.0 - 2.0 * u_sw), math.sin(math.pi * u_sw)
            lift = self.ramp * (p["z_lift"] + clamp(sgn * roll * p["roll_sw_comp"], -0.015, 0.075)) * su
            st_p = self.ramp * p["st_ext"] * su
            fx_sw, fx_st = self.fx_sw0 + s_sw * (fx_sw_t - self.fx_sw0), self.fx_st0 * (1.0 - s_sw)
            yw_sw, yw_st = self.yw_sw0 + s_sw * (yaw_t - self.yw_sw0), self.yw_st0 + s_sw * (-yaw_t - self.yw_st0)
            sw_hrcp, sw_hrcl = clamp(sw_lcp / 0.55, -0.22, 0.22) * s_sw, -sgn * p["sw_hr_abduct"] * su
        else:
            lift = st_p = sw_hrcp = sw_hrcl = 0.0
            fx_sw, fx_st = (self.fx_sw0, self.fx_st0) if ph < hds else (self.fx_sw_c, self.fx_st_c)
            yw_sw, yw_st = (self.yw_sw0, self.yw_st0) if ph < hds else (self.yw_sw_c, self.yw_st_c)
        self.fx_sw_c, self.fx_st_c, self.yw_sw_c, self.yw_st_c = fx_sw, fx_st, yw_sw, yw_st

        hc = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        hp_st, kn_st, ap_st = leg_ik_2d(fx_st, -(hc + st_p))
        hp_sw, kn_sw, ap_sw = leg_ik_2d(fx_sw, -hc + lift)
        ws = clamp(lenv * self.ramp, 0.0, 1.0)
        sag = p["k_p"] * (pitch - self.ramp * p["pitch_ref0"]) + p["k_pv"] * ang[1] + p["k_cx"] * ((1.0 - ws) * rf_m + ws * rf_s - p["com_fwd_ref"]) + p["k_vx"] * vf
        lat = p["k_r"] * roll + p["k_rv"] * ang[0] - p["k_cy"] * (rl_m - lnorm * p["lat_amp"]) - p["k_vy"] * vl
        d_ap, d_hp, d_wp = clamp(p["ap_g"] * sag, -0.42, 0.42), clamp(p["hp_g"] * sag, -0.28, 0.28), clamp(p["wp_g"] * sag, -0.30, 0.30)
        d_ar, d_hr, d_wr = clamp(p["ar_g"] * lat, -0.24, 0.24), clamp(-p["hr_g"] * lat, -0.24, 0.24), clamp(p["wr_g"] * lat, -0.32, 0.32)
        ff_ar, ff_hr, ff_wr = lnorm * p["lat_ar_ff"], -lnorm * p["lat_hr_ff"], -lnorm * p["lat_wr_ff"]
        hrb = 0.03 * (1.0 - self.ramp) + p["hr_base"] * self.ramp

        q = [0.0] * N_MOTORS
        if self.stance == 0:
            q[L_HIP_P], q[L_KNEE], q[L_ANK_P], q[L_HIP_R], q[L_ANK_R], q[L_HIP_Y] = hp_st + d_hp, kn_st, ap_st + d_ap, hrb + ff_hr + d_hr, -hrb + ff_ar + d_ar, yw_st
            q[R_HIP_P], q[R_KNEE], q[R_ANK_P] = hp_sw + (1.0 - ws) * d_hp, kn_sw, (1.0 - ws) * (ap_sw + d_ap) + ws * (ap_sw - p["sw_ap_k"] * pitch)
            q[R_HIP_R] = min(0.06, -hrb + (1.0 - 0.6 * ws) * ff_hr + (1.0 - ws) * d_hr + sw_hrcl + sw_hrcp)
            q[R_ANK_R], q[R_HIP_Y] = hrb + (1.0 - ws) * (ff_ar + d_ar) - ws * p["sw_ar_k"] * roll, yw_sw
        else:
            q[R_HIP_P], q[R_KNEE], q[R_ANK_P], q[R_HIP_R], q[R_ANK_R], q[R_HIP_Y] = hp_st + d_hp, kn_st, ap_st + d_ap, -hrb + ff_hr + d_hr, hrb + ff_ar + d_ar, yw_st
            q[L_HIP_P], q[L_KNEE], q[L_ANK_P] = hp_sw + (1.0 - ws) * d_hp, kn_sw, (1.0 - ws) * (ap_sw + d_ap) + ws * (ap_sw - p["sw_ap_k"] * pitch)
            q[L_HIP_R] = max(-0.06, hrb + (1.0 - 0.6 * ws) * ff_hr + (1.0 - ws) * d_hr + sw_hrcl + sw_hrcp)
            q[L_ANK_R], q[L_HIP_Y] = -hrb + (1.0 - ws) * (ff_ar + d_ar) - ws * p["sw_ar_k"] * roll, yw_sw

        q[WAIST_P], q[WAIST_R], q[WAIST_Y] = self.ramp * p["wp_base"] + (1.0 - self.ramp) * 0.03 + d_wp, ff_wr + d_wr, -0.15 * yw_st
        q[L_SH_P] = q[R_SH_P] = self.ramp * p["sh_p_base"] + (1.0 - self.ramp) * 0.05
        q[L_SH_R], q[R_SH_R], q[L_ELB], q[R_ELB] = 0.22, -0.22, self.ramp * p["elb_base"] + (1.0 - self.ramp) * 1.25, self.ramp * p["elb_base"] + (1.0 - self.ramp) * 1.25
        lim = p["slew"] * DT
        out = self.q_cmd
        for i in range(N_MOTORS):
            out[i] += clamp(clamp(q[i], self.q_min[i], self.q_max[i]) - out[i], -lim, lim)
        return list(out), self.kp, self.kd
