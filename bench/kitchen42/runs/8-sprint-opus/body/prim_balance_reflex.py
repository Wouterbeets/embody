"""Layer 0 atomic 500 Hz squat manifold, CoM/angvel balance reflex, and arm unhook."""
import math

from prim_spec import (
    L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_KNEE, L_SH_P, L_SH_R, L_SH_Y,
    R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_KNEE, R_SH_P, R_SH_R, R_SH_Y,
    WAIST_P, WAIST_R, WAIST_Y, clamp,
)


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
    fn_l, fn_r = float(body["foot_fn"][0]), float(body["foot_fn"][1])
    pitch = -math.asin(clamp(x_fwd[2], -1.0, 1.0))
    roll = math.asin(clamp(y_left[2], -1.0, 1.0))
    fn_imbal = (fn_l - fn_r) / (fn_l + fn_r + 30.0)

    tgt_fwd = -0.02 * (1.0 - squat_s)
    sag = (
        0.55 * pitch + 0.12 * float(ang[1])
        + 0.90 * (derived["rel_fwd"] - tgt_fwd) + 0.25 * derived["v_fwd"]
    )
    lat = (
        0.45 * roll + 0.10 * float(ang[0])
        - 0.80 * derived["rel_left"] - 0.22 * derived["v_left"] - 0.10 * fn_imbal
    )

    q = list(base_q)
    d_ap, d_hp = clamp(sag, -0.35, 0.35), clamp(0.35 * sag, -0.25, 0.25)
    d_wp, d_sp = clamp(-0.30 * sag, -0.22, 0.22), clamp(1.10 * sag, -0.75, 0.75)
    d_ar, d_hr = clamp(lat, -0.20, 0.20), clamp(-0.35 * lat, -0.18, 0.18)
    d_wr = clamp(-0.30 * lat, -0.20, 0.20)

    q[L_ANK_P] += d_ap
    q[R_ANK_P] += d_ap
    q[L_HIP_P] += d_hp
    q[R_HIP_P] += d_hp
    q[WAIST_P] += d_wp
    q[L_SH_P] += d_sp
    q[R_SH_P] += d_sp
    q[L_ANK_R] += d_ar
    q[R_ANK_R] += d_ar
    q[L_HIP_R] += d_hr
    q[R_HIP_R] += d_hr
    q[WAIST_R] += d_wr
    counterweight(q, derived)
    return robot.safe_q(q)


CW = {"m": 0.045, "g": 20.0, "hip": 0.30, "sh": 1.0, "elb": -0.4, "lift": 0.5, "ank": 0.0, "wr": 0.0}


def counterweight(q, derived, cw=CW):
    """Lateral one-leg catch: as the capture point nears a foot's centre the OTHER leg unloads at once (shortens, abducts)
    and its arm goes out as a counterweight: the CoP jumps to the loaded foot early instead of the slow topple over its edge."""
    cpl = derived.get("cp_l")
    if cpl is None:
        return 0.0
    e = clamp((abs(cpl) - derived["cp_hw"] + cw["m"]) * cw["g"], 0.0, 1.0)
    if e <= 0.0:
        return 0.0
    lf = cw["lift"] * e
    if cpl < 0.0:  # toppling to the right: stand on the right foot, left leg + left arm go up and out left
        q[L_HIP_R] += cw["hip"] * e
        q[L_KNEE] += lf
        q[L_HIP_P] -= 0.5 * lf
        q[L_ANK_P] -= 0.5 * lf
        q[L_SH_R] += cw["sh"] * e
        q[L_ELB] += cw["elb"] * e
        q[R_ANK_R] += cw["ank"] * e
        q[WAIST_R] += cw["wr"] * e
    else:
        q[R_HIP_R] -= cw["hip"] * e
        q[R_KNEE] += lf
        q[R_HIP_P] -= 0.5 * lf
        q[R_ANK_P] -= 0.5 * lf
        q[R_SH_R] -= cw["sh"] * e
        q[R_ELB] += cw["elb"] * e
        q[L_ANK_R] -= cw["ank"] * e
        q[WAIST_R] -= cw["wr"] * e
    return e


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
