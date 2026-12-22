"""Layer 0 500 Hz closed-loop DLS Cartesian IK + CoM-aware whole-body manipulation servo."""
import math

from prim_blade import blade_axes, blade_ik_step
from prim_mass import mass_offset
from prim_arm_fk import (
    EEF_OFFSET, FOOT_CENTER_X, L_ARM_IDXS, L_TIP_FROM_EEF, L_TIP_OFFSET,
    R_ARM_IDXS, R_TIP_FROM_EEF, R_TIP_OFFSET, arm_fk_jac, est_com_pelv,
    quat_rot, solve_3x3, stand_leg_pose,
)
from prim_grasp import adapt_posture, apply_arm_gains, apply_grip_overlay
from prim_spec import (
    DT, HALF_PI, L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_KNEE, L_SH_P, L_SH_R,
    L_WR_P, L_WR_R, L_WR_Y, N_MOTORS, R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R,
    R_KNEE, R_SH_P, R_SH_R, R_WR_P, R_WR_R, R_WR_Y, WAIST_P, WAIST_R, WAIST_Y, clamp,
)


class ArmServoPrim:
    """500 Hz standing whole-body Cartesian arm servo composing prim_arm_fk + prim_grasp."""

    def __init__(self, robot):
        self.robot = robot
        self.q_min = [x + 0.025 for x in robot.q_min]
        self.q_max = [x - 0.025 for x in robot.q_max]
        kp, kd = [0.0] * N_MOTORS, [0.0] * N_MOTORS
        for i in (0, 1, 2, 3, 6, 7, 8, 9):
            kp[i], kd[i] = robot.def_kp[i] * 2.05, robot.def_kd[i] * 1.40
        for i in (4, 5, 10, 11):
            kp[i], kd[i] = robot.def_kp[i] * 2.85, robot.def_kd[i] * 1.75
        for i in (12, 13, 14):
            kp[i], kd[i] = robot.def_kp[i] * 2.60, robot.def_kd[i] * 1.45
        for i in range(15, 29):
            kp[i], kd[i] = robot.def_kp[i] * 4.20, robot.def_kd[i] * 1.65
        for i in range(29, 43):
            kp[i], kd[i] = 2.50, 0.25
        self.kp, self.kd = kp, kd
        self.reset([0.0] * N_MOTORS)

    def reset(self, q_now, waypoints=None):
        self.q_cmd = list(q_now)
        self.ik_q = list(q_now)
        self.waypoints = list(waypoints) if waypoints else []
        self.wp_idx, self.wp_t, self.done = 0, 0.0, False
        self.err_int = [0.0, 0.0, 0.0]
        self.last_ee_err = 1.0
        self.last_ee = (0.0, 0.0, 0.0)
        self.cur_h, self.cur_wp, self.cur_wy, self.cur_wr, self.cur_cf = 0.752, float(q_now[WAIST_P]), float(q_now[WAIST_Y]), float(q_now[WAIST_R]), 0.0
        self.wp_start_ee, self.last_side, self.pose_init, self.tap_t = None, None, None, 0.0
        self.frozen_arm = None
        self.ok_ticks = 0
        self.cf_trim = 0.0
        self.mass_blend = 0.0
        self.j_int = [0.0] * 7
        self.feel = 0.0     # m the fixture stands deeper than the eye said, felt by the hand (wp "feel")
        self.anchor = None  # where the eye last saw the object this pass works on

    def _ee_world(self, state, side, q_now, p_pos, p_quat):
        _, ee_q, _, _ = arm_fk_jac(q_now, side, p_pos, p_quat, ee_offset=EEF_OFFSET)
        hp = state["body"]["r_hand" if side == "right" else "l_hand"]
        dp = quat_rot(ee_q, R_TIP_FROM_EEF if side == "right" else L_TIP_FROM_EEF)
        return (hp[0] + dp[0], hp[1] + dp[1], hp[2] + dp[2])

    def _adv(self, to_last=False):
        self.wp_idx = (len(self.waypoints) - 1) if to_last else (self.wp_idx + 1)
        nxt = self.waypoints[self.wp_idx] if self.wp_idx < len(self.waypoints) else {}
        keep = self.err_int if nxt.get("carry") else [0.0, 0.0, 0.0]     # the integral holds the arm up: dropping it sags the hand ~10 cm
        self.wp_t, self.tap_t, self.err_int, self.wp_start_ee = 0.0, 0.0, list(keep), None
        if self.wp_idx >= len(self.waypoints):
            self.done = True

    def _blade(self, wp, side, a_idxs, ee, p_pos, p_quat, q_now, tgt, d):
        """Eye-guided hand: wp["aim"](object xy) -> tip target; the object is re-read from the eye while wp["track"]."""
        c = d.get("cube")
        if c is not None and (self.anchor is None or (wp.get("track") and d["cube_age"] < 60 and d["cube_n"] >= 3)):
            self.anchor = (c[0], c[1])
        if self.wp_start_ee is None:
            self.wp_start_ee = ee
        tt = wp["aim"](self.anchor)
        us = clamp(self.wp_t / (wp["dur"] * 0.85), 0.0, 1.0)
        u = us * us * (3.0 - 2.0 * us)
        ref = [self.wp_start_ee[k] + u * (tt[k] - self.wp_start_ee[k]) for k in range(3)]
        self.ik_q[WAIST_Y], self.ik_q[WAIST_R], self.ik_q[WAIST_P] = q_now[WAIST_Y], q_now[WAIST_R], q_now[WAIST_P]
        blade_ik_step(self.ik_q, side, p_pos, p_quat, ref,
                      blade_axes(HALF_PI + wp.get("yaw", 0.0), wp.get("pitch", 0.2), wp.get("roll", 0.0)), self.q_min, self.q_max, step=0.012)
        ki = wp.get("ki", 5.0) * DT
        for k, j in enumerate(a_idxs):  # joint integral cancels the PD droop, so the measured arm sits on the IK pose
            self.j_int[k] = clamp(self.j_int[k] + ki * (self.ik_q[j] - q_now[j]), -0.22, 0.22)
            tgt[j] = self.ik_q[j] + self.j_int[k]
        self.last_ee_err = math.dist(tt, ee)
        if self.wp_t >= wp["dur"] and (self.last_ee_err < wp.get("tol", 1.0) or self.wp_t >= 1.6 * wp["dur"]):
            self._adv()

    def step(self, state):
        body, q_now, d = state["body"], state["motors"]["q"], state["derived"]
        p_pos = tuple(float(x) for x in body["pelvis_pos"])
        p_quat = tuple(float(x) for x in body["pelvis_quat"])
        p_vel, p_ang = body["pelvis_vel"], body["pelvis_angvel"]
        lf, rf = body["l_foot"], body["r_foot"]
        x_fwd, y_left, z_up = d["axes"]
        fn = math.hypot(x_fwd[0], x_fwd[1])
        fx, fy = (x_fwd[0] / fn, x_fwd[1] / fn) if fn > 1e-4 else (1.0, 0.0)
        lx, ly = -fy, fx

        raw_ok = bool((state.get("task") or {}).get("success", False))
        self.ok_ticks = (self.ok_ticks + 1) if raw_ok else 0
        cur_wp = self.waypoints[self.wp_idx] if (self.waypoints and self.wp_idx < len(self.waypoints)) else None
        ok_thr = int(cur_wp.get("freeze_ok_ticks", 150)) if cur_wp else 150
        retract_ok = bool(cur_wp.get("retract_on_ok")) if cur_wp else False
        task_ok = (self.ok_ticks >= ok_thr) and (not retract_ok)  # follow through past threshold, then hold!
        if retract_ok and self.ok_ticks >= ok_thr and self.wp_idx < len(self.waypoints) - 2:
            self._adv(to_last=False)
            while self.wp_idx < len(self.waypoints) - 1 and self.waypoints[self.wp_idx].get("retract_on_ok"):
                self.wp_idx += 1
        if task_ok:
            if self.frozen_arm is None:
                # freeze_relax: hold the MEASURED arm pose (zero residual push) instead of the commanded one, so a hand
                # driven into a door at its joint limit stops shoving the body sideways for the 500-tick hold.
                self.frozen_arm = list(q_now[15:29]) if (cur_wp and cur_wp.get("freeze_relax")) else list(self.q_cmd[15:29])
            wp = None
            side = None
            self.cur_cf += clamp(0.0 - self.cur_cf, -0.08 * DT, 0.08 * DT)
        else:
            self.frozen_arm = None
            wp = self.waypoints[self.wp_idx] if (self.waypoints and self.wp_idx < len(self.waypoints)) else None
            if wp is not None:
                self.wp_t += DT
                self.last_side = wp["side"]
                if self.pose_init is None:
                    ye = math.atan2(x_fwd[1], x_fwd[0]) - HALF_PI
                    ye = (ye + math.pi) % (2.0 * math.pi) - math.pi
                    self.pose_init = (p_pos[0], p_pos[1], ye)
            else:
                self.done = bool(self.waypoints)

            side = wp["side"] if wp else self.last_side
            wy_t, cf_t, wp_t = adapt_posture(
                wp, self.pose_init,
                float(wp.get("wy", 0.0)) if wp else 0.0,
                float(wp.get("com_fwd", 0.0)) if wp else 0.0,
                float(wp.get("wp", 0.03)) if wp else 0.03,
            )
            if wp is not None and "fwd_hold" in wp and self.pose_init is not None:
                # hold the pelvis where the (kinematically planned) waypoints assumed it: integral trim of the CoM-forward target on
                # the measured forward displacement since the strategy began (the CoM regression is off in twisted-waist poses).
                e = float(wp["fwd_hold"]) - ((p_pos[0] - self.pose_init[0]) * fx + (p_pos[1] - self.pose_init[1]) * fy)
                if "hold_py" in wp:  # robot facing +y: absolute world y the plan assumed (cancels the stance y error too)
                    e = float(wp["hold_py"]) - p_pos[1]
                self.cf_trim = clamp(self.cf_trim + 0.45 * e * DT, -0.06, 0.06)
                cf_t += self.cf_trim
            if wp is not None and "hold_px" in wp:
                # robot facing +y, hand ~0.49 m ahead: waist yaw cancels the hand's world-x error from pelvis x / yaw stance error.
                ye = math.atan2(x_fwd[1], x_fwd[0]) - HALF_PI
                wy_t += clamp(2.04 * (p_pos[0] - float(wp["hold_px"])) - ye, -0.25, 0.25)
            self.cur_h += clamp((float(wp.get("height", 0.752)) if wp else 0.752) - self.cur_h, -0.10 * DT, 0.10 * DT)
            self.cur_wp += clamp(wp_t - self.cur_wp, -0.95 * DT, 0.95 * DT)
            self.cur_wy += clamp(wy_t - self.cur_wy, -1.30 * DT, 1.30 * DT)
            self.cur_wr += clamp((float(wp.get("wr", 0.0)) if wp else 0.0) - self.cur_wr, -0.80 * DT, 0.80 * DT)
            self.cur_cf += clamp(cf_t - self.cur_cf, -0.12 * DT, 0.12 * DT)

        hp, hr, kn, ap = stand_leg_pose(self.cur_h)
        tgt = [0.0] * N_MOTORS
        tgt[L_HIP_P], tgt[R_HIP_P], tgt[L_HIP_R], tgt[R_HIP_R] = hp, hp, hr, -hr
        tgt[L_KNEE], tgt[R_KNEE], tgt[L_ANK_P], tgt[R_ANK_P] = kn, kn, ap, ap
        tgt[L_ANK_R], tgt[R_ANK_R], tgt[WAIST_Y], tgt[WAIST_R], tgt[WAIST_P] = -0.95 * hr, 0.95 * hr, self.cur_wy, self.cur_wr, self.cur_wp
        tgt[L_SH_P], tgt[L_SH_R], tgt[L_ELB] = 0.18, 0.22, 0.60
        tgt[R_SH_P], tgt[R_SH_R], tgt[R_ELB] = 0.18, -0.22, 0.60

        if wp is not None:
            a_idxs = R_ARM_IDXS if side == "right" else L_ARM_IDXS
            ee = self._ee_world(state, side, q_now, p_pos, p_quat)
            self.last_ee = ee
            if wp.get("type") == "joint":
                if wp.get("interp"):  # smooth joint-space move over dur (slow contact sweeps) instead of a rate-limited jump
                    if self.wp_start_ee is None:
                        self.wp_start_ee, self.wp_q0 = ee, [self.q_cmd[j] for j in a_idxs]
                    us = clamp(self.wp_t / max(0.1, wp["dur"] * 0.9), 0.0, 1.0)
                    u = us * us * (3.0 - 2.0 * us)
                    for k, j in enumerate(a_idxs):
                        tgt[j] = self.ik_q[j] = self.wp_q0[k] + u * (wp["q_arm"][k] - self.wp_q0[k])
                else:
                    for k, j in enumerate(a_idxs):
                        tgt[j] = self.ik_q[j] = wp["q_arm"][k]
                self.last_ee_err = 0.0
                if self.wp_t >= wp["dur"]:
                    self._adv()
            elif wp.get("type") == "blade":
                self._blade(wp, side, a_idxs, ee, p_pos, p_quat, q_now, tgt, d)
            else:
                if self.wp_start_ee is None:
                    self.wp_start_ee = ee
                tt = wp.get("target")
                if tt is not None:
                    tt = (tt[0], tt[1] + self.feel, tt[2])
                fl = wp.get("feel")
                if fl and self.wp_t >= 0.72 * wp["dur"] + 0.25:     # touch corrects the eye's depth: reach on until the front stops the finger
                    if tt[1] - ee[1] < 0.030 and self.feel < fl["max"]:
                        self.feel += 0.06 * DT
                        self.wp_t -= DT
                    else:
                        self.feel = clamp(ee[1] - fl["y"], 0.0, fl["max"])
                        self._adv()
                        wp = self.waypoints[self.wp_idx]
                        self.wp_start_ee = ee
                        tt = wp.get("target") or ee
                        tt = (tt[0], tt[1] + self.feel, tt[2]) if "target" in wp else tt
                if "rel" in wp:  # target relative to where the tip was when this waypoint began (hold-here = (0,0,0))
                    tt = tuple(self.wp_start_ee[k] + float(wp["rel"][k]) for k in range(3))
                us = clamp(self.wp_t / max(0.15, wp["dur"] * 0.72), 0.0, 1.0)
                u = us * us * (3.0 - 2.0 * us)
                ex, ey, ez = tt[0] - ee[0], tt[1] - ee[1], tt[2] - ee[2]
                em = math.sqrt(ex * ex + ey * ey + ez * ez)
                self.last_ee_err = em
                if em < 0.28:
                    for k, ek in enumerate((ex, ey, ez)):
                        self.err_int[k] = clamp(self.err_int[k] + ek * DT, -0.09, 0.09)
                        if wp.get("unwind") and self.err_int[k] * ek < 0.0:     # past the target: the push that broke the friction must not overshoot
                            self.err_int[k] = 0.0
                ki_y = float(wp.get("ki_y", 1.85))
                tx = self.wp_start_ee[0] + u * (tt[0] - self.wp_start_ee[0]) + 1.85 * self.err_int[0]
                ty = self.wp_start_ee[1] + u * (tt[1] - self.wp_start_ee[1]) + ki_y * self.err_int[1]
                tz = self.wp_start_ee[2] + u * (tt[2] - self.wp_start_ee[2]) + 1.85 * self.err_int[2]
                self.ik_q[WAIST_Y], self.ik_q[WAIST_R], self.ik_q[WAIST_P] = q_now[WAIST_Y], q_now[WAIST_R], q_now[WAIST_P]
                ee_off = R_TIP_OFFSET if side == "right" else L_TIP_OFFSET
                wr_pref = wp.get("wr_r_pref")
                for _ in range(3):
                    efk, _, J, idxs = arm_fk_jac(self.ik_q, side, p_pos, p_quat, ee_offset=ee_off)
                    dx, dy, dz = tx - efk[0], ty - efk[1], tz - efk[2]
                    if dx * dx + dy * dy + dz * dz < 9e-6:
                        break
                    a00 = a11 = a22 = 0.0016
                    a01 = a02 = a12 = 0.0
                    for jx, jy, jz in J:
                        a00 += jx * jx; a01 += jx * jy; a02 += jx * jz
                        a11 += jy * jy; a12 += jy * jz; a22 += jz * jz
                    y0, y1, y2 = solve_3x3(((a00, a01, a02), (a01, a11, a12), (a02, a12, a22)), (dx, dy, dz))
                    for k, j in enumerate(idxs):
                        jx, jy, jz = J[k]
                        dq = jx * y0 + jy * y1 + jz * y2
                        if wr_pref is not None and j in (L_WR_R, R_WR_R):
                            dq += 0.14 * (float(wr_pref) - self.ik_q[j])
                        elif j in (L_WR_R, L_WR_P, L_WR_Y, R_WR_R, R_WR_P, R_WR_Y):
                            dq += 0.025 * (-self.ik_q[j])
                        self.ik_q[j] = clamp(self.ik_q[j] + clamp(dq, -0.25, 0.25), self.q_min[j], self.q_max[j])
                for j in a_idxs:
                    tgt[j] = self.ik_q[j]
                tol, extra = wp.get("settle", (9.0, 0.0))     # precision gate: go on only when the tip is within tol, wait at most extra s
                if (self.wp_t >= wp["dur"] and (em <= tol or self.wp_t >= wp["dur"] + extra)) or (self.wp_t >= 0.35 and em <= wp.get("tol", 0.03) and wp.get("early_advance", True)):
                    self._adv()
        elif side is not None:
            for j in (R_ARM_IDXS if side == "right" else L_ARM_IDXS):
                tgt[j] = self.ik_q[j]

        cx, cy, cz = est_com_pelv(q_now)
        cwx = p_pos[0] + cx * x_fwd[0] + cy * y_left[0] + cz * z_up[0]
        cwy = p_pos[1] + cx * x_fwd[1] + cy * y_left[1] + cz * z_up[1]
        cwz = p_pos[2] + cx * x_fwd[2] + cy * y_left[2] + cz * z_up[2]
        if wp is not None and wp.get("com_model") == "mass":
            # measured-hand whole-body mass model (valid in twisted-waist / arm-across poses where the joint regression is not)
            mo = mass_offset(q_now, body, d["axes"])
            self.mass_blend = min(1.0, self.mass_blend + DT / 0.6)  # fade the model switch in (no step in the balance error)
            cwx += self.mass_blend * (p_pos[0] + mo[0] - cwx)
            cwy += self.mass_blend * (p_pos[1] + mo[1] - cwy)
        else:
            self.mass_blend = max(0.0, self.mass_blend - DT / 0.6)
        cdx = cwx - (0.5 * (lf[0] + rf[0]) + FOOT_CENTER_X * fx)
        cdy = cwy - (0.5 * (lf[1] + rf[1]) + FOOT_CENTER_X * fy)
        raw_cf = cdx * fx + cdy * fy
        ox, oy, oz = cwx - p_pos[0], cwy - p_pos[1], cwz - p_pos[2]
        vxc = p_vel[0] + (p_ang[1] * oz - p_ang[2] * oy)
        vyc = p_vel[1] + (p_ang[2] * ox - p_ang[0] * oz)
        vf, vl = vxc * fx + vyc * fy, vxc * lx + vyc * ly

        if wp is not None and wp.get("contact_advance") and self.wp_t >= float(wp.get("contact_after", 0.22)):
            if d.get("cortex_edge_r" if side == "right" else "cortex_edge_l"):
                self._adv()
        if wp is not None and "fwd_abort" in wp and self.pose_init is not None and self.wp_idx < len(self.waypoints) - 1:
            if (p_pos[0] - self.pose_init[0]) * fx + (p_pos[1] - self.pose_init[1]) * fy > float(wp["fwd_abort"]):
                k = next((i for i in range(self.wp_idx + 1, len(self.waypoints)) if self.waypoints[i].get("abort_to")), len(self.waypoints) - 1)
                self.wp_idx = k - 1
                self._adv()
        if wp is not None and "tap_y_thresh" in wp:
            self.tap_t = (self.tap_t + DT) if self.last_ee[1] >= float(wp["tap_y_thresh"]) else 0.0
            if self.tap_t >= float(wp.get("tap_hold_s", 0.06)):
                self._adv(to_last=True)
        if not raw_ok and wp is not None and wp.get("recoil_to_last") and self.wp_t >= float(wp.get("recoil_after", 0.40)):
            if raw_cf < float(wp.get("recoil_cf", -0.025)) or vf < float(wp.get("recoil_vf", -0.15)):
                self._adv(to_last=True)

        pitch, roll = -math.asin(clamp(x_fwd[2], -1.0, 1.0)), math.asin(clamp(y_left[2], -1.0, 1.0))
        fn_l, fn_r = float(body["foot_fn"][0]), float(body["foot_fn"][1])
        sag = 3.80 * (raw_cf - self.cur_cf) + 0.65 * vf + 0.62 * pitch + 0.12 * p_ang[1]
        lat = 0.78 * roll + 0.12 * p_ang[0] - 2.30 * (cdx * lx + cdy * ly) - 0.60 * vl - 0.16 * (fn_l - fn_r) / (fn_l + fn_r + 30.0)
        tgt[L_ANK_P] += clamp(1.18 * sag, -0.45, 0.45); tgt[R_ANK_P] += clamp(1.18 * sag, -0.45, 0.45)
        tgt[L_HIP_P] += clamp(0.18 * sag, -0.25, 0.25); tgt[R_HIP_P] += clamp(0.18 * sag, -0.25, 0.25)
        fsp = clamp(0.70 * sag + 0.35 * max(0.0, self.cur_wp), -0.35, 1.00)
        if task_ok and self.frozen_arm is not None:
            for k in range(14):
                tgt[15 + k] = self.frozen_arm[k]
        else:
            if side != "left":
                if wp is not None and wp.get("idle_arm_back"):
                    tgt[L_SH_P], tgt[L_SH_R], tgt[L_ELB] = 0.55, 0.25, 1.55
                else:
                    tgt[L_SH_P], tgt[L_ELB] = clamp(0.25 + fsp, -1.2, 2.0), 0.35
            if side != "right":
                tgt[R_SH_P], tgt[R_ELB] = clamp(0.25 + fsp, -1.2, 2.0), 0.35
        if wp is None:
            tgt[WAIST_P] += clamp(-0.20 * sag, -0.18, 0.18)
        d_ar, d_hr, d_wr = clamp(0.80 * lat, -0.24, 0.24), clamp(-0.40 * lat, -0.22, 0.22), clamp(-0.35 * lat, -0.20, 0.20)
        if wp is not None and "lat_wr" in wp:  # planned-pose waypoints: keep the torso roll the plan assumed (ankles/hips balance)
            d_wr *= float(wp["lat_wr"])
        tgt[L_ANK_R] += d_ar; tgt[R_ANK_R] += d_ar; tgt[L_HIP_R] += d_hr; tgt[R_HIP_R] += d_hr; tgt[WAIST_R] += d_wr
        apply_grip_overlay(tgt, wp, side)

        out = self.q_cmd
        for i in range(N_MOTORS):
            lim = 5.5 * DT if 15 <= i <= 28 else 4.2 * DT
            out[i] += clamp(clamp(tgt[i], self.q_min[i], self.q_max[i]) - out[i], -lim, lim)
        kp_out, kd_out = apply_arm_gains(self.kp, self.kd, self.robot.def_kp, self.robot.def_kd, wp, side)
        return list(out), kp_out, kd_out, self.done, (wp["label"] if wp else "done")
