"""Layer 0 3D-IK LIPM capture-point bipedal walker primitive (500 Hz, zero numpy)."""
import math

from prim_spec import (
    DT, L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_SH_P, L_SH_R,
    N_MOTORS, R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_HIP_Y, R_KNEE, R_SH_P, R_SH_R,
    WAIST_P, WAIST_R, WAIST_Y, clamp,
)

L1, L2, FOOT_CX = 0.3366, 0.3000, 0.035


def wrap_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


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


class WalkPrim:
    """500 Hz 3D-IK LIPM capture-point forward walker."""

    def __init__(self, robot, p):
        self.p = dict(p)
        self.q_min = [x + 0.025 for x in robot.q_min]
        self.q_max = [x - 0.025 for x in robot.q_max]
        kp, kd = [0.0] * N_MOTORS, [0.0] * N_MOTORS
        kpl, kdl, kpa, kda = p["kp_leg"], p["kd_leg"], p["kp_ank"], p["kd_ank"]
        for i in (0, 1, 3, 6, 7, 9):
            kp[i], kd[i] = robot.def_kp[i] * kpl, robot.def_kd[i] * kdl
        for i in (L_HIP_Y, R_HIP_Y):
            kp[i], kd[i] = robot.def_kp[i] * kpl * 1.2, robot.def_kd[i] * max(1.8, kdl * 0.85)
        for i in (L_ANK_P, L_ANK_R, R_ANK_P, R_ANK_R):
            kp[i], kd[i] = robot.def_kp[i] * kpa, robot.def_kd[i] * kda
        for i in (WAIST_Y, WAIST_R, WAIST_P):
            kp[i], kd[i] = robot.def_kp[i] * 2.6, robot.def_kd[i] * 2.1
        for i in range(15, 29):
            kp[i], kd[i] = robot.def_kp[i] * 2.2, robot.def_kd[i] * 1.6
        for i in range(29, N_MOTORS):
            kp[i], kd[i] = 1.5, 0.15
        self.kp, self.kd = kp, kd
        self.reset()

    def reset(self, q_now=None):
        self.q_cmd = list(q_now) if q_now is not None else None
        self.stance, self.t_in_step, self.ramp = 0, 0.0, 0.0
        self.fx_l = self.fy_l = self.fx_r = self.fy_r = 0.0
        self.fx_sw0 = self.fy_sw0 = self.fx_st0 = self.fy_st0 = 0.0
        self.hy_l = self.hy_r = self.hy_sw0 = self.hy_st0 = 0.0
        self.vf_est = self.vl_est = 0.0

    def step(self, body, q_now, x_fwd, y_left, v_fwd=0.0, yaw_rate=0.0, stopping=False):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        T, omega = p["T"], 3.797
        ang, pos, vel = body["pelvis_angvel"], body["pelvis_pos"], body["pelvis_vel"]
        lf, rf = body["l_foot"], body["r_foot"]
        fn = math.hypot(x_fwd[0], x_fwd[1])
        fx, fy = (x_fwd[0] / fn, x_fwd[1] / fn) if fn > 1e-4 else (1.0, 0.0)
        lx, ly = -fy, fx
        self.vf_est += 0.14 * (vel[0] * fx + vel[1] * fy - self.vf_est)
        self.vl_est += 0.14 * (vel[0] * lx + vel[1] * ly - self.vl_est)
        pitch, roll = -math.asin(clamp(x_fwd[2], -1.0, 1.0)), math.asin(clamp(y_left[2], -1.0, 1.0))

        tgt_r = 0.0 if stopping else 1.0
        self.ramp = min(tgt_r, self.ramp + DT / 0.30) if self.ramp < tgt_r else max(tgt_r, self.ramp - DT / 0.30)
        if self.ramp > 0.08 or (stopping and self.t_in_step > 0.01):
            self.t_in_step += DT
            if self.t_in_step >= T:
                self.t_in_step -= T
                self.stance = 1 - self.stance
                if self.stance == 0:
                    self.fx_st0, self.fy_st0, self.hy_st0 = self.fx_l, self.fy_l, self.hy_l
                    self.fx_sw0, self.fy_sw0, self.hy_sw0 = self.fx_r, self.fy_r, self.hy_r
                else:
                    self.fx_st0, self.fy_st0, self.hy_st0 = self.fx_r, self.fy_r, self.hy_r
                    self.fx_sw0, self.fy_sw0, self.hy_sw0 = self.fx_l, self.fy_l, self.hy_l
        else:
            self.t_in_step = 0.0

        u = clamp(self.t_in_step / T, 0.0, 1.0)
        sgn = 1.0 if self.stance == 0 else -1.0
        s, su = u * u * (3.0 - 2.0 * u), math.sin(math.pi * u)
        lift, st_push = self.ramp * p["z_lift"] * su * su, self.ramp * p["st_ext"] * su
        lfx, lfy = lf[0] + FOOT_CX * fx, lf[1] + FOOT_CX * fy
        rfx, rfy = rf[0] + FOOT_CX * fx, rf[1] + FOOT_CX * fy
        sfx, sfy = (lfx, lfy) if self.stance == 0 else (rfx, rfy)
        rel_f = (pos[0] - sfx) * fx + (pos[1] - sfy) * fy
        rel_l = (pos[0] - 0.5 * (lfx + rfx)) * lx + (pos[1] - 0.5 * (lfy + rfy)) * ly
        st_y = -sgn * p["y_sway"] * su * self.ramp

        if stopping:
            yaw_t, fx_st_t = 0.0, 0.0
            fx_sw_t = clamp(p["k_cp_x"] * self.vf_est / omega + p["k_cp_px"] * pitch, -0.18, 0.24)
        else:
            xs = p["step_x_ff"] * v_fwd * T
            fx_sw_t = clamp(0.5 * xs + p["k_cp_x"] * (self.vf_est - v_fwd) / omega + p["k_cp_px"] * pitch, -0.18, 0.26)
            fx_st_t = clamp(-p["st_push_x"] * xs, -0.16, 0.16)
            yaw_t = clamp(0.5 * p["yaw_gain"] * yaw_rate * T, -0.32, 0.32)
        fy_sw_t = clamp(-sgn * p["half_w"] + p["k_cp_y"] * self.vl_est / omega - p["k_cp_ry"] * roll - 0.5 * st_y, -0.17, 0.17)
        if self.stance == 0:
            fy_sw_t = min(fy_sw_t, st_y + 0.055)
        else:
            fy_sw_t = max(fy_sw_t, st_y - 0.055)

        fx_st = self.fx_st0 + s * (fx_st_t - self.fx_st0)
        fy_st = (self.fy_st0 + s * (st_y - self.fy_st0)) if stopping else st_y
        fx_sw, fy_sw = self.fx_sw0 + s * (fx_sw_t - self.fx_sw0), self.fy_sw0 + s * (fy_sw_t - self.fy_sw0)
        hy_st, hy_sw = self.hy_st0 + s * (-yaw_t - self.hy_st0), self.hy_sw0 + s * (yaw_t - self.hy_sw0)

        h_cur = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        if self.stance == 0:
            self.fx_l, self.fy_l, self.hy_l, self.fx_r, self.fy_r, self.hy_r = fx_st, fy_st, hy_st, fx_sw, fy_sw, hy_sw
            hp_l, hr_l, kn_l, ap_l, ar_l = leg_ik_3d(fx_st, fy_st, -(h_cur + st_push))
            hp_r, hr_r, kn_r, ap_r, ar_r = leg_ik_3d(fx_sw, fy_sw, -h_cur + lift)
        else:
            self.fx_r, self.fy_r, self.hy_r, self.fx_l, self.fy_l, self.hy_l = fx_st, fy_st, hy_st, fx_sw, fy_sw, hy_sw
            hp_r, hr_r, kn_r, ap_r, ar_r = leg_ik_3d(fx_st, fy_st, -(h_cur + st_push))
            hp_l, hr_l, kn_l, ap_l, ar_l = leg_ik_3d(fx_sw, fy_sw, -h_cur + lift)

        pref = self.ramp * (p["pitch_ref"] + p["fwd_lean"] * v_fwd)
        sag = p["k_p"] * (pitch - pref) + p["k_pv"] * ang[1] + p["k_cx"] * (rel_f - p["cx_ref"]) + p["k_vx"] * (self.vf_est - v_fwd)
        lat = p["k_r"] * roll + p["k_rv"] * ang[0] - p["k_cy"] * (rel_l - sgn * p["y_sway"] * su * self.ramp) - p["k_vy"] * self.vl_est
        d_ap, d_hp, d_ar = clamp(sag, -0.40, 0.40), clamp(p["hp_g"] * sag, -0.30, 0.30), clamp(lat, -0.25, 0.25)
        if self.stance == 0:
            ap_l += d_ap; hp_l += d_hp; ar_l += d_ar; ap_r -= pitch; ar_r -= roll
        else:
            ap_r += d_ap; hp_r += d_hp; ar_r += d_ar; ap_l -= pitch; ar_l -= roll

        q = [0.0] * N_MOTORS
        q[0:6] = [hp_l, hr_l, self.hy_l, kn_l, ap_l, ar_l]
        q[6:12] = [hp_r, hr_r, self.hy_r, kn_r, ap_r, ar_r]
        q[WAIST_P] = self.ramp * p["wp"] + (1.0 - self.ramp) * 0.03 + clamp(p["wp_g"] * sag, -0.35, 0.35)
        q[WAIST_R] = clamp(p["wr_g"] * lat, -0.35, 0.35) - sgn * p["wr_sway"] * su * self.ramp
        q[WAIST_Y] = -0.18 * hy_st
        sp_b, d_sp, asw = self.ramp * p["sp"] + (1.0 - self.ramp) * 0.05, clamp(p["sp_g"] * sag, -0.90, 0.90), p["arm_sw"] * (self.fx_l - self.fx_r)
        q[L_SH_P], q[R_SH_P], q[L_SH_R], q[R_SH_R] = sp_b + d_sp + asw, sp_b + d_sp - asw, 0.22, -0.22
        q[L_ELB] = q[R_ELB] = self.ramp * p["elb"] + (1.0 - self.ramp) * 1.25

        lim = p["slew"] * DT
        out = self.q_cmd
        for i in range(N_MOTORS):
            out[i] += clamp(clamp(q[i], self.q_min[i], self.q_max[i]) - out[i], -lim, lim)
        return list(out), self.kp, self.kd
