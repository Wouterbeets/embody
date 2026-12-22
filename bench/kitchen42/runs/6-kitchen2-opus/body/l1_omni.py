"""L1: one continuous omnidirectional capture-point walker (vx, vy, yaw rate) steering straight to a pose, then planting (500 Hz)."""
import math

from l0_com import FOOT_CENTER_X
from l0_spec import (
    DT, L_ELB, L_SH_P, L_SH_R, N_MOTORS, R_ELB, R_SH_P, R_SH_R, WAIST_P, WAIST_R, WAIST_Y, clamp,
)
from l1_gait import WalkPrim, leg_ik_3d

OMEGA = 3.797


def wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class OmniGait(WalkPrim):
    """WalkPrim plus lateral velocity: the swing foot leads and the stance foot trails the commanded travel on both axes."""

    def __init__(self, robot, p):
        super().__init__(robot, p)
        for i in (2, 8):
            self.kp[i], self.kd[i] = self.kp[i] * p.get("hy_kp", 1.0), self.kd[i] * p.get("hy_kd", 1.0)

    def reset(self, q_now=None):
        super().reset(q_now)
        self.wz_est = 0.0

    def step(self, body, q_now, x_fwd, y_left, v_fwd=0.0, v_lat=0.0, yaw_rate=0.0, stopping=False):
        p = self.p
        if self.q_cmd is None:
            self.q_cmd = list(q_now)
        T = p["T"]
        ang, pos, vel = body["pelvis_angvel"], body["pelvis_pos"], body["pelvis_vel"]
        fx, fy, soles, (pitch, roll) = self._frame(body, x_fwd, y_left)
        lx, ly = -fy, fx
        a = p.get("v_a", 0.14)
        self.vf_est += a * (vel[0] * fx + vel[1] * fy - self.vf_est)
        self.vl_est += a * (vel[0] * lx + vel[1] * ly - self.vl_est)
        self._ramp(stopping)
        self._advance_clock(stopping, body["foot_fn"])
        if stopping:
            v_fwd = v_lat = yaw_rate = 0.0

        u = clamp(self.t_in_step / T, 0.0, 1.0)
        sgn = 1.0 if self.stance == 0 else -1.0
        ue = min(1.0, u / p.get("sw_e", 1.0))
        s, su = ue * ue * (3.0 - 2.0 * ue), math.sin(math.pi * u)
        lift, st_push = self.ramp * p["z_lift"] * su * su, self.ramp * p["st_ext"] * su
        (lsx, lsy), (rsx, rsy) = soles
        rel_f = (pos[0] - soles[self.stance][0]) * fx + (pos[1] - soles[self.stance][1]) * fy
        rel_l = (pos[0] - 0.5 * (lsx + rsx)) * lx + (pos[1] - 0.5 * (lsy + rsy)) * ly

        xs, ys = p["step_x_ff"] * v_fwd * T, p.get("step_y_ff", 1.0) * v_lat * T
        fx_sw_t = clamp(0.5 * xs + p["k_cp_x"] * (self.vf_est - v_fwd) / OMEGA + p["k_cp_px"] * pitch, -p.get("fx_lo", 0.18), p.get("fx_hi", 0.26))
        fx_st_t = clamp(-p["st_push_x"] * xs, -0.16, 0.16)
        fy_st_t = clamp(-p.get("st_push_y", 0.5) * ys, -0.10, 0.10)
        self.wz_est += 0.06 * (ang[2] - self.wz_est)
        yaw_t = clamp(0.5 * T * (p["yaw_gain"] * yaw_rate + p.get("k_yw", 1.0) * (yaw_rate - self.wz_est)), -0.32, 0.32)
        lim = p.get("fy_lim", 0.17)
        fy_sw_t = clamp(0.5 * ys - sgn * p["half_w"] + p["k_cp_y"] * (self.vl_est - v_lat) / OMEGA - p["k_cp_ry"] * roll, -lim, lim)
        fy_sw_t = sgn * min(sgn * fy_sw_t, p.get("sep", 0.055) + sgn * fy_st_t)

        st0, sw0 = self.st0, self.sw0
        st = [st0[0] + s * (fx_st_t - st0[0]), s * fy_st_t, st0[2] + s * (-yaw_t - st0[2])]
        if stopping:
            st[1] = st0[1] * (1.0 - s)
        sw = [sw0[0] + s * (fx_sw_t - sw0[0]), sw0[1] + s * (fy_sw_t - sw0[1]), sw0[2] + s * (yaw_t - sw0[2])]
        self.foot = [st, sw] if self.stance == 0 else [sw, st]
        h_cur = 0.603 * (1.0 - self.ramp) + p["h_walk"] * self.ramp
        hp_st, hr_st, kn_st, ap_st, ar_st = leg_ik_3d(st[0], st[1], -(h_cur + st_push))
        hp_sw, hr_sw, kn_sw, ap_sw, ar_sw = leg_ik_3d(sw[0], sw[1], -h_cur + lift)

        pref = self.ramp * (p["pitch_ref"] + p["fwd_lean"] * v_fwd)
        sag = p["k_p"] * (pitch - pref) + p["k_pv"] * ang[1] + p["k_cx"] * (rel_f - p["cx_ref"]) + p["k_vx"] * (self.vf_est - v_fwd)
        lat = p["k_r"] * roll + p["k_rv"] * ang[0] - p["k_cy"] * rel_l - p["k_vy"] * (self.vl_est - v_lat)
        d_ap, d_hp, d_ar = clamp(sag, -0.40, 0.40), clamp(p["hp_g"] * sag, -0.30, 0.30), clamp(lat, -0.25, 0.25)

        q = [0.0] * N_MOTORS
        a, b = (0, 6) if self.stance == 0 else (6, 0)
        q[a:a + 6] = [hp_st + d_hp, hr_st, st[2], kn_st, ap_st + d_ap, ar_st + d_ar]
        q[b:b + 6] = [hp_sw, hr_sw, sw[2], kn_sw, ap_sw - pitch, ar_sw - roll]
        q[a + 2] -= clamp(p.get("ky_st", 0.0) * (yaw_rate - ang[2]), -0.30, 0.30)     # loaded hip damps yaw rate at once
        q[WAIST_P] = self.ramp * p["wp"] + (1.0 - self.ramp) * 0.03 + clamp(p["wp_g"] * sag, -0.35, 0.35)
        q[WAIST_R] = clamp(p["wr_g"] * lat, -0.35, 0.35) - sgn * p["wr_sway"] * su * self.ramp
        q[WAIST_Y] = -0.18 * st[2]
        sp_b, d_sp = self.ramp * p["sp"] + (1.0 - self.ramp) * 0.05, clamp(p["sp_g"] * sag, -0.90, 0.90)
        asw = p["arm_sw"] * (self.foot[0][0] - self.foot[1][0])
        q[L_SH_P], q[R_SH_P], q[L_SH_R], q[R_SH_R] = sp_b + d_sp + asw, sp_b + d_sp - asw, 0.22, -0.22
        q[L_ELB] = q[R_ELB] = self.ramp * p["elb"] + (1.0 - self.ramp) * 1.25
        return self._emit(q)


NAV = {
    "vf": 0.60, "vb": 0.30, "vl": 0.30, "yr": 1.2, "kx": 2.0, "ky": 2.5, "acc": 1.2, "face": 0.80,
    "stop_s": 0.27, "settle_s": 0.35, "ki": 1.5, "plant_p": 0.018, "plant_y": 0.05, "of": 0.0, "ol": 0.0, "sq": 0.92,
}


class PoseWalker:
    """Drive the pelvis to (x, y, yaw): steer with OmniGait, plant when the smoothed pose is inside, then settle on two feet."""

    def __init__(self, robot, params, stand):
        self.gait = OmniGait(robot, params)
        self.n = dict(NAV, **{k: v for k, v in params.items() if k in NAV})
        self.stand = stand      # stand(state, q_cmd) -> (q, kp, kd): the in-place balance law used after planting
        self.reset()

    def reset(self, q_now=None):
        self.gait.reset(q_now)
        self.mode, self.t = "go", 0.0
        self.vf = self.vl = self.yr = 0.0
        self.buf, self.k, self.sum, self.ix, self.iy, self.yaw_u = None, 0, None, 0.0, 0.0, None

    def _cycle_mean(self, now):
        """Mean of (x, y, yaw, vx, vy, wz) over exactly one gait cycle: step sway and yaw ripple cancel."""
        if self.buf is None:
            size = max(2, int(round(2.0 * self.gait.p["T"] / DT)))
            self.buf, self.sum = [now] * size, [v * size for v in now]
        old, self.buf[self.k] = self.buf[self.k], now
        self.k = (self.k + 1) % len(self.buf)
        for i in range(6):
            self.sum[i] += now[i] - old[i]
        return [v / len(self.buf) for v in self.sum]

    def step(self, state, q_cmd, goal, through=False):
        """One tick towards goal; returns (q, kp, kd, planted). through=True never plants (intermediate waypoint)."""
        n, g, body, ax = self.n, self.gait, state["body"], state["derived"]["axes"]
        x, y = body["pelvis_pos"][0], body["pelvis_pos"][1]
        yaw = math.atan2(ax[0][1], ax[0][0])
        vx, vy, wz = body["pelvis_vel"][0], body["pelvis_vel"][1], body["pelvis_angvel"][2]
        self.yaw_u = yaw if self.yaw_u is None else self.yaw_u + wrap(yaw - self.yaw_u)
        m = self._cycle_mean((x, y, self.yaw_u, vx, vy, wz))
        lag = g.p["T"]              # the mean is half a cycle old: extrapolate with the mean velocity
        s = (m[0] + lag * m[3], m[1] + lag * m[4], m[2] + lag * m[5])
        self.t += DT
        c0, s0 = math.cos(goal[2]), math.sin(goal[2])
        gx, gy = goal[0] + n["of"] * c0 - n["ol"] * s0, goal[1] + n["of"] * s0 + n["ol"] * c0
        dx, dy = gx - s[0], gy - s[1]
        dist = math.hypot(dx, dy)
        yt = goal[2]
        if dist > n["face"]:
            yt = math.atan2(dy, dx)
        ye = wrap(yt - yaw)          # yaw loop: instantaneous (the cycle mean is too late for it)
        ym = wrap(yt - m[2])
        if self.mode == "go":
            c, sn = math.cos(yaw), math.sin(yaw)
            v = n["vf"] if through else min(n["vf"], n["kx"] * dist)
            if dist < 0.15 and not through:
                self.ix = clamp(self.ix + n["ki"] * dx * DT, -0.12, 0.12)
                self.iy = clamp(self.iy + n["ki"] * dy * DT, -0.12, 0.12)
            ux, uy = dx / max(dist, 1e-6) * v + self.ix, dy / max(dist, 1e-6) * v + self.iy
            f, l = ux * c + uy * sn, -ux * sn + uy * c
            k = max(1.0, f / n["vf"], -f / n["vb"], abs(l) / n["vl"])
            f, l = f / k, l / k
            if dist > n["face"]:
                f *= clamp(1.4 - abs(ye), 0.0, 1.0)
                l *= clamp(1.4 - abs(ye), 0.0, 1.0)
            r = clamp(n["ky"] * ye, -n["yr"], n["yr"])
            lim = n["acc"] * DT
            self.vf += clamp(f - self.vf, -lim, lim)
            self.vl += clamp(l - self.vl, -lim, lim)
            self.yr += clamp(r - self.yr, -5.0 * lim, 5.0 * lim)
            was = g.stance
            q, kp, kd = g.step(body, state["motors"]["q"], ax[0], ax[1], self.vf, self.vl, self.yr)
            if not through and g.stance != was and self.t > 0.25:
                if dist < n["plant_p"] and abs(ym) < n["plant_y"] and abs(ye) < 2.0 * n["plant_y"] and math.hypot(m[3], m[4]) < 0.10:
                    self.mode, self.t = "plant", 0.0
            return q, kp, kd, False
        if self.mode == "plant":
            q, kp, kd = g.step(body, state["motors"]["q"], ax[0], ax[1], stopping=True)
            if self.t < n["stop_s"]:
                return q, kp, kd, False
            self.mode, self.t = "settle", 0.0
            self.nplant = getattr(self, "nplant", 0) + 1
        q, kp, kd = self.stand(state, q_cmd)
        return q, kp, kd, self.t >= n["settle_s"]
