"""Layer 0 gripper overlays, pose adaptation, and contact-recoil safety primitives (500 Hz)."""
from prim_arm_fk import L_ARM_IDXS, R_ARM_IDXS
from prim_spec import clamp


def adapt_posture(wp, pose_init, wy_tgt, cf_tgt, wp_tgt=0.03):
    """Apply latched start-pose waist yaw/pitch & forward-lean compensation for task waypoints."""
    if not wp or pose_init is None:
        return wy_tgt, cf_tgt, wp_tgt
    px0, py0, yaw_err0 = pose_init
    if wp.get("adapt_faucet"):
        cx = float(wp.get("adapt_faucet_cx", 1.56))
        wy_tgt = clamp(wy_tgt - yaw_err0 + 1.2 * (px0 - cx), -0.95, 0.95)
        cf_tgt = clamp(cf_tgt + (-0.88 - py0) * 0.65, 0.03, 0.095)
    elif wp.get("adapt_coffee_v2"):
        cf_tgt = clamp(0.040 + (-0.985 - py0) * 0.55, 0.024, 0.056)
    elif wp.get("adapt_mw"):
        wy_tgt = clamp(wy_tgt - yaw_err0 + 1.1 * (px0 - 3.28), -1.35, 1.35)
        cf_tgt = clamp(cf_tgt + (-0.92 - py0) * 0.70, -0.02, 0.095)
        wp_tgt = clamp(wp_tgt + (-0.92 - py0) * 1.20, 0.0, 0.45)
    elif wp.get("adapt_door"):
        cx = float(wp.get("adapt_door_cx", px0))
        cy = float(wp.get("adapt_door_cy", -0.875))
        wy_tgt = clamp(wy_tgt - yaw_err0 + 1.0 * (px0 - cx), -1.15, 1.15)
        cf_tgt = clamp(cf_tgt + (cy - py0) * 0.70, 0.005, 0.085)
        wp_tgt = clamp(wp_tgt + (cy - py0) * 1.10, 0.0, 0.42)
    elif wp.get("adapt_yaw"):
        wy_tgt = clamp(wy_tgt - yaw_err0, -0.90, 0.90)
    return wy_tgt, cf_tgt, wp_tgt


def apply_grip_overlay(tgt, wp, side):
    """Apply closed-fist or pinch finger joint targets for handle hooking/grasping."""
    if not wp or side is None:
        return
    for idx, val in (wp.get("grip_q") or {}).items():  # explicit finger joint targets {motor index: angle} (e.g. curl ONE finger round a bar)
        tgt[int(idx)] = float(val)
    g = wp.get("grip")
    if g == "close":
        if side == "left":
            tgt[32] = tgt[33] = tgt[34] = tgt[35] = -0.80
        else:
            tgt[39] = tgt[40] = tgt[41] = tgt[42] = 0.80
    elif g == "pinch":
        if side == "left":
            tgt[29], tgt[30], tgt[31] = 0.0, 0.90, 1.45
            tgt[32], tgt[33], tgt[34], tgt[35] = -1.35, -1.45, -1.35, -1.45
        else:
            tgt[36], tgt[37], tgt[38] = 0.0, -0.90, -1.45
            tgt[39], tgt[40], tgt[41], tgt[42] = 1.35, 1.45, 1.35, 1.45


def apply_arm_gains(base_kp, base_kd, def_kp, def_kd, wp, side):
    """Return per-waypoint (kp, kd) stiffness/damping overrides without mutating base arrays."""
    need_kp = wp and side and ("arm_kp_s" in wp or "waist_y_kp_s" in wp or wp.get("grip") == "pinch" or wp.get("grip_q"))
    need_kd = wp and side and ("arm_kd_s" in wp or "waist_y_kd_s" in wp)
    kp_out = list(base_kp) if need_kp else base_kp
    kd_out = list(base_kd) if need_kd else base_kd
    if need_kp:
        if "arm_kp_s" in wp:
            sc = float(wp["arm_kp_s"])
            for idx in (R_ARM_IDXS if side == "right" else L_ARM_IDXS):
                kp_out[idx] = def_kp[idx] * sc
        if "waist_y_kp_s" in wp:
            kp_out[12] = def_kp[12] * float(wp["waist_y_kp_s"])
        if wp.get("grip") == "pinch" or wp.get("grip_q"):
            g0 = 36 if side == "right" else 29
            for idx in range(g0, g0 + 7):
                kp_out[idx] = float(wp.get("grip_kp", 5.50))
    if need_kd:
        if "arm_kd_s" in wp:
            sc = float(wp["arm_kd_s"])
            for idx in (R_ARM_IDXS if side == "right" else L_ARM_IDXS):
                kd_out[idx] = def_kd[idx] * sc
        if "waist_y_kd_s" in wp:
            kd_out[12] = def_kd[12] * float(wp["waist_y_kd_s"])
    return kp_out, kd_out
