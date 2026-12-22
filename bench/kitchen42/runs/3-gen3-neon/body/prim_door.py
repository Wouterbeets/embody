"""Layer 0 reusable parameterized door-opening primitives (500 Hz): hook_and_pull & under_door_sweep.

Used across overhead double-door cabinets (OpenCabinet) and microwave doors (OpenMicrowave).
Uses compliant guarded door-face slide (y_in past door plane) + adapt_door arrival-scatter
compensation so hook/pull basins tolerate realistic +/-2 cm XY and +/-0.04 rad yaw arrival scatter.
"""


def hook_and_pull_wps(
    side,
    stance_x,
    stance_y,
    x_in,
    x_hook,
    y_in,
    z_t,
    pull1_xyz,
    pull2_xyz,
    ret_xyz,
    wy_in=0.0,
    wy_hook=0.14,
    wy_p1=-0.25,
    wy_p2=-0.78,
    hold_xyz=None,
    hold_wy=None,
):
    """Compliant guarded slide behind a vertical handle bar + pinch + arc pull."""
    s = 1.0 if side == "left" else -1.0
    wr_pref = -s * 1.55
    ad = {"adapt_door": True, "adapt_door_cx": float(stance_x), "adapt_door_cy": float(stance_y)}
    wps = [
        {"label": "lift1",  "type": "joint", "side": side, "q_arm": (0.28, s * 0.55, s * 1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2",  "type": "joint", "side": side, "q_arm": (-1.85, s * 0.55, s * 1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.60},
        {"label": "pre_hi", "side": side, "target": (x_in, -0.60, z_t),   "height": 0.805, "wp": 0.14, "wy": wy_in,   "com_fwd": 0.015, "dur": 0.60, "early_advance": False, "arm_kp_s": 7.5, "wr_r_pref": wr_pref, **ad},
        {"label": "in",     "side": side, "target": (x_in, y_in, z_t),    "height": 0.805, "wp": 0.30, "wy": wy_in,   "com_fwd": 0.056, "dur": 0.70, "early_advance": False, "arm_kp_s": 7.5, "wr_r_pref": wr_pref, **ad},
        {"label": "hook",   "side": side, "target": (x_hook, y_in, z_t),  "height": 0.805, "wp": 0.30, "wy": wy_hook, "com_fwd": 0.056, "dur": 0.80, "early_advance": False, "arm_kp_s": 9.0, "wr_r_pref": wr_pref, **ad},
        {"label": "pinch",  "side": side, "target": (x_hook, y_in, z_t),  "height": 0.805, "wp": 0.30, "wy": wy_hook, "com_fwd": 0.056, "dur": 0.35, "early_advance": False, "arm_kp_s": 9.0, "grip": "pinch", "wr_r_pref": wr_pref, **ad},
        {"label": "pull1",  "side": side, "target": pull1_xyz,            "height": 0.805, "wp": 0.14, "wy": wy_p1,   "com_fwd": 0.008, "dur": 0.85, "early_advance": False, "arm_kp_s": 11.0, "grip": "pinch", "wr_r_pref": wr_pref, **ad},
        {"label": "pull2",  "side": side, "target": pull2_xyz,            "height": 0.805, "wp": 0.06, "wy": wy_p2,   "com_fwd": 0.000, "dur": 0.95, "early_advance": False, "arm_kp_s": 11.5, "grip": "pinch", "wr_r_pref": wr_pref, **ad},
    ]
    if hold_xyz is not None:
        wps.append({"label": "hold", "side": side, "target": hold_xyz, "height": 0.790, "wp": 0.05, "wy": float(hold_wy or 0.0), "com_fwd": 0.000, "dur": 1.25, "early_advance": False, "arm_kp_s": 6.5, "wr_r_pref": wr_pref})
    wps.append({"label": "ret1", "side": side, "target": ret_xyz, "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.65, "arm_kp_s": 3.5})
    return wps


def under_door_sweep_wps(side, swing_sgn, cx, stance_x, stance_y, z_under=1.24, z_push=1.58, hold_s=1.25):
    """Pass arm under cracked overhead door, rise inside, and sweep wide open to +/-1.57 rad.

    swing_sgn = +1: left-hinged door sweeping toward -x (right arm)
    swing_sgn = -1: right-hinged door sweeping toward +x (left arm)
    """
    sh_r = -0.55 if side == "right" else 0.55
    sh_y = -1.45 if side == "right" else 1.45
    sh_y2 = -1.20 if side == "right" else 1.20
    mx = lambda x_l: x_l if swing_sgn == 1 else (2.0 * cx - x_l)
    ad = {"adapt_door": True, "adapt_door_cx": float(stance_x), "adapt_door_cy": float(stance_y)}
    return [
        {"label": "lift1", "type": "joint", "side": side, "q_arm": (0.28, sh_r, sh_y, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2", "type": "joint", "side": side, "q_arm": (-1.50, sh_r, sh_y2, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.55},
        {"label": "u_pre", "side": side, "target": (mx(1.94), -0.78, z_under), "height": 0.805, "wp": 0.10, "wy": -swing_sgn * 0.35, "com_fwd": 0.010, "dur": 0.55, "wr_r_pref": 0.0, **ad},
        {"label": "u_in1", "side": side, "target": (mx(2.12), -0.46, z_under), "height": 0.805, "wp": 0.24, "wy": -swing_sgn * 0.58, "com_fwd": 0.032, "dur": 0.65, "early_advance": False, "wr_r_pref": 0.0, **ad},
        {"label": "u_up1", "side": side, "target": (mx(2.12), -0.46, z_push),  "height": 0.805, "wp": 0.24, "wy": -swing_sgn * 0.56, "com_fwd": 0.032, "dur": 0.65, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, **ad},
        {"label": "push1", "side": side, "target": (mx(1.90), -0.72, z_push),  "height": 0.805, "wp": 0.14, "wy": -swing_sgn * 0.15, "com_fwd": 0.010, "dur": 0.80, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, **ad},
        {"label": "push2", "side": side, "target": (mx(1.66), -0.92, z_push),  "height": 0.805, "wp": 0.06, "wy": swing_sgn * 0.35,  "com_fwd": 0.000, "dur": 0.90, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, **ad},
        {"label": "push3", "side": side, "target": (mx(1.50), -0.90, z_push),  "height": 0.805, "wp": 0.04, "wy": swing_sgn * 0.72,  "com_fwd": 0.000, "dur": 1.00, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, **ad},
        {"label": "hold",  "side": side, "target": (mx(1.50), -0.90, z_push),  "height": 0.805, "wp": 0.04, "wy": swing_sgn * 0.72,  "com_fwd": 0.000, "dur": hold_s, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0},
        {"label": "ret1",  "side": side, "target": (mx(1.65), -0.82, 1.22),    "height": 0.760, "wp": 0.04, "wy": 0.00,              "com_fwd": 0.000, "dur": 0.65, "arm_kp_s": 3.5},
    ]
