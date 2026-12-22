"""L0: every standing balance law in one place (500 Hz).

- squat_manifold: the crouch-to-stand posture family.
- balance_reflex: free standing, from pelvis tilt, LOCAL angular rate and pelvis-over-feet offset.
- ReachBalance:   manipulation stance, from the whole-body CoM estimate and a commanded forward lean.
"""
from l0_com import FOOT_CENTER_X, est_com_pelv
from l0_spec import (
    L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_KNEE, L_SH_P, L_SH_R, L_SH_Y,
    R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_KNEE, R_SH_P, R_SH_R, R_SH_Y,
    WAIST_P, WAIST_R, WAIST_Y, clamp, heading, tilt,
)


def load_imbalance(body):
    fn_l, fn_r = float(body["foot_fn"][0]), float(body["foot_fn"][1])
    return fn_l - fn_r, fn_l + fn_r + 30.0


def add_both(q, left, right, delta):
    q[left] += delta
    q[right] += delta


def squat_manifold(robot, s, tuck_arms=False):
    """Continuous standing-squat manifold s in [0 (deep squat) .. 1 (full stand)]."""
    s = clamp(s, 0.0, 1.0)
    if s <= 0.5:
        u = s * 2.0
        hp = -2.05 + u * 0.60
        kn = 2.45 - u * 0.55
        ap = -0.84 + u * 0.04
        wp = 0.42 - u * 0.07
        sp = -1.55 + u * 0.35
        el = 1.45 - u * 0.25
        hr = 0.14 - u * 0.06
    else:
        u = (s - 0.5) * 2.0
        hp = -1.45 + u * 1.13
        kn = 1.90 - u * 1.25
        ap = -0.80 + u * 0.44
        wp = 0.35 - u * 0.32
        sp_hi = 0.05 if tuck_arms else 0.18
        el_hi = 1.25 if tuck_arms else 0.60
        sp = -1.20 + u * (sp_hi + 1.20)
        el = 1.20 + u * (el_hi - 1.20)
        hr = 0.08 - u * 0.05
    return robot.pose({
        L_HIP_P: hp, R_HIP_P: hp, L_HIP_R: hr, R_HIP_R: -hr,
        L_KNEE: kn, R_KNEE: kn, L_ANK_P: ap, R_ANK_P: ap,
        L_ANK_R: -0.25 * hr, R_ANK_R: 0.25 * hr,
        WAIST_P: wp, WAIST_R: 0.0, WAIST_Y: 0.0,
        L_SH_P: sp, R_SH_P: sp, L_SH_R: 0.22, R_SH_R: -0.22, L_ELB: el, R_ELB: el,
    })


def balance_reflex(robot, base_q, body, derived, squat_s=1.0):
    """500 Hz closed-loop ankle/hip/waist/shoulder reflex using LOCAL pelvis_angvel."""
    x_fwd, y_left, _ = derived["axes"]
    ang = body["pelvis_angvel"]
    pitch, roll = tilt(x_fwd, y_left)
    dfn, sfn = load_imbalance(body)

    tgt_fwd = -0.02 * (1.0 - squat_s)
    sag = (
        0.55 * pitch + 0.12 * float(ang[1])
        + 0.90 * (derived["rel_fwd"] - tgt_fwd) + 0.25 * derived["v_fwd"]
    )
    lat = (
        0.45 * roll + 0.10 * float(ang[0])
        - 0.80 * derived["rel_left"] - 0.22 * derived["v_left"] - 0.10 * (dfn / sfn)
    )

    q = list(base_q)
    add_both(q, L_ANK_P, R_ANK_P, clamp(sag, -0.35, 0.35))
    add_both(q, L_HIP_P, R_HIP_P, clamp(0.35 * sag, -0.25, 0.25))
    add_both(q, L_SH_P, R_SH_P, clamp(1.10 * sag, -0.75, 0.75))
    add_both(q, L_ANK_R, R_ANK_R, clamp(lat, -0.20, 0.20))
    add_both(q, L_HIP_R, R_HIP_R, clamp(-0.35 * lat, -0.18, 0.18))
    q[WAIST_P] += clamp(-0.30 * sag, -0.22, 0.22)
    q[WAIST_R] += clamp(-0.30 * lat, -0.20, 0.20)
    return robot.safe_q(q)


def stand_hold(robot, q_cmd, body, derived, tuck_arms, squat_s=1.0, max_rate=3.8):
    """One slewed (q, kp, kd) tick of closed-loop standing on the squat manifold."""
    tgt = balance_reflex(robot, squat_manifold(robot, squat_s, tuck_arms=tuck_arms), body, derived, squat_s=squat_s)
    return robot.slew(q_cmd, tgt, max_rate=max_rate), robot.kp_bal, robot.kd_bal


class ReachBalance:
    """Manipulation stance feedback: call sense() once per tick, then apply()."""

    def __init__(self):
        self.fwd = self.left = self.v_fwd = self.v_left = 0.0

    def sense(self, q_now, body, axes):
        """CoM offset from the mid-sole point and CoM velocity, both in the heading frame."""
        x_fwd, y_left, z_up = axes
        p_pos, p_vel, p_ang = body["pelvis_pos"], body["pelvis_vel"], body["pelvis_angvel"]
        lf, rf = body["l_foot"], body["r_foot"]
        fx, fy = heading(x_fwd)
        lx, ly = -fy, fx
        cx, cy, cz = est_com_pelv(q_now)
        cwx = p_pos[0] + cx * x_fwd[0] + cy * y_left[0] + cz * z_up[0]
        cwy = p_pos[1] + cx * x_fwd[1] + cy * y_left[1] + cz * z_up[1]
        cwz = p_pos[2] + cx * x_fwd[2] + cy * y_left[2] + cz * z_up[2]
        cdx = cwx - (0.5 * (lf[0] + rf[0]) + FOOT_CENTER_X * fx)
        cdy = cwy - (0.5 * (lf[1] + rf[1]) + FOOT_CENTER_X * fy)
        ox, oy, oz = cwx - p_pos[0], cwy - p_pos[1], cwz - p_pos[2]
        vxc = p_vel[0] + (p_ang[1] * oz - p_ang[2] * oy)
        vyc = p_vel[1] + (p_ang[2] * ox - p_ang[0] * oz)
        self.fwd, self.left = cdx * fx + cdy * fy, cdx * lx + cdy * ly
        self.v_fwd, self.v_left = vxc * fx + vyc * fy, vxc * lx + vyc * ly

    def apply(self, tgt, body, axes, lean):
        """Add ankle/hip/waist-roll corrections to tgt; returns the sagittal error for arm counter-swing."""
        p_ang = body["pelvis_angvel"]
        pitch, roll = tilt(axes[0], axes[1])
        dfn, sfn = load_imbalance(body)
        sag = 3.80 * (self.fwd - lean) + 0.65 * self.v_fwd + 0.62 * pitch + 0.12 * p_ang[1]
        lat = 0.78 * roll + 0.12 * p_ang[0] - 2.30 * self.left - 0.60 * self.v_left - 0.16 * dfn / sfn
        add_both(tgt, L_ANK_P, R_ANK_P, clamp(1.18 * sag, -0.45, 0.45))
        add_both(tgt, L_HIP_P, R_HIP_P, clamp(0.18 * sag, -0.25, 0.25))
        add_both(tgt, L_ANK_R, R_ANK_R, clamp(0.80 * lat, -0.24, 0.24))
        add_both(tgt, L_HIP_R, R_HIP_R, clamp(-0.40 * lat, -0.22, 0.22))
        tgt[WAIST_R] += clamp(-0.35 * lat, -0.20, 0.20)
        return sag


def unhook_arms_overlay(robot, tgt, phase_t):
    """3-stage high-lift -> overhead-fold -> side-tuck clear of sink basin & countertop."""
    q = list(tgt)
    if phase_t < 0.65:
        q[L_SH_P], q[L_SH_R], q[L_SH_Y], q[L_ELB] = -0.35, 2.05, 0.0, 0.25
        q[R_SH_P], q[R_SH_R], q[R_SH_Y], q[R_ELB] = -0.35, -2.05, 0.0, 0.25
    elif phase_t < 1.35:
        q[L_SH_P], q[L_SH_R], q[L_SH_Y], q[L_ELB] = -1.75, 1.20, 0.0, 1.45
        q[R_SH_P], q[R_SH_R], q[R_SH_Y], q[R_ELB] = -1.75, -1.20, 0.0, 1.45
    elif phase_t < 2.00:
        q[L_SH_P], q[L_SH_R], q[L_SH_Y], q[L_ELB] = 0.12, 0.30, 0.0, 1.35
        q[R_SH_P], q[R_SH_R], q[R_SH_Y], q[R_ELB] = 0.12, -0.30, 0.0, 1.35
    return robot.safe_q(q)
