"""Layer 0 reusable parameterized manipulation primitives (500 Hz).

Provides clean, stance-scatter-tolerant composable waypoint generators:
- press_button_wps(): gravity-compensated compliant button press + vertical wipe + clean retract
  (verified 7/7 bilateral standing on StartCoffeeMachine).
- sweep_faucet_comb_wps(): short-stroke multi-drop lever sweep clearing spout & paper-towel holder
  (verified 4/7 bilateral standing, fn_ok=106-128 N on TurnOnSinkFaucet).
"""
from prim_arm_fk import lift_wps


def press_button_wps(
    side,
    bx,
    by,
    bz,
    height=0.765,
    wy=0.22,
    wp=0.24,
    com_fwd=0.028,
    kp_press=3.2,
    z_comp=0.035,
    wipe_dz=0.040,
    push_dy=0.022,
    ret_z=None,
    retract_on_ok=False,
    soft_ret=False,
):
    """Compliant button press + small vertical wipe + safe retract & hold."""
    s = 1.0 if side == "right" else -1.0
    rz = (bz + 0.04) if ret_z is None else ret_z
    rk = {"retract_on_ok": True} if retract_on_ok else {}
    return lift_wps(side, height=height, wp_end=0.14, wy_end=s * 0.10) + [
        {"label": "pre_btn", "side": side, "target": (bx, by - 0.16, bz + z_comp), "height": height, "wp": wp * 0.75, "wy": wy, "com_fwd": com_fwd * 0.65, "dur": 0.65, "early_advance": False, "arm_kp_s": 5.5, "adapt_yaw": True, "freeze_ok_ticks": 10, **rk},
        {"label": "press1",  "side": side, "target": (bx, by + push_dy, bz + z_comp), "height": height, "wp": wp, "wy": wy, "com_fwd": com_fwd, "dur": 0.70, "early_advance": False, "arm_kp_s": kp_press, "ki_y": 0.6, "adapt_yaw": True, "freeze_ok_ticks": 10, **rk},
        {"label": "wipe1",   "side": side, "target": (bx, by + push_dy, bz + z_comp - wipe_dz), "height": height, "wp": wp, "wy": wy, "com_fwd": com_fwd, "dur": 0.55, "early_advance": False, "arm_kp_s": kp_press, "ki_y": 0.6, "adapt_yaw": True, "freeze_ok_ticks": 10, **rk},
    ] + ([
        # soft_ret: keep the forward lean while the arm withdraws (sim_stance: stiff retract threw the body backward after a good press).
        {"label": "retract", "side": side, "target": (bx + s * 0.04, by - 0.17, rz), "height": height, "wp": wp * 0.80, "wy": wy * 0.7, "com_fwd": com_fwd * 0.85, "dur": 0.90, "early_advance": False, "arm_kp_s": 4.0, "freeze_ok_ticks": 10},
        {"label": "hold",    "side": side, "target": (bx + s * 0.05, by - 0.26, min(rz, 1.24)), "height": height, "wp": wp * 0.50, "wy": wy * 0.4, "com_fwd": com_fwd * 0.60, "dur": 1.80, "early_advance": False, "arm_kp_s": 3.5, "freeze_ok_ticks": 10},
    ] if soft_ret else [
        {"label": "retract", "side": side, "target": (bx + s * 0.04, by - 0.28, rz), "height": height, "wp": 0.06, "wy": 0.0, "com_fwd": 0.005, "dur": 0.70, "early_advance": False, "arm_kp_s": 4.0, "freeze_ok_ticks": 10},
        {"label": "hold",    "side": side, "target": (bx + s * 0.05, -0.76, min(rz, 1.24)), "height": 0.760, "wp": 0.03, "wy": 0.0, "com_fwd": 0.002, "dur": 1.35, "early_advance": False, "arm_kp_s": 3.5, "freeze_ok_ticks": 10},
    ])


def sweep_faucet_comb_wps(cx=1.545, dy=-0.068, zd0=1.000, cf=0.070):
    """Short-stroke 3-drop lever sweep staying strictly <= x=1.585 (clear of paper-towel roll)."""
    ad = {"adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55}
    wps = lift_wps("left", height=0.790, wp_end=0.20, wy_end=-0.20) + [
        {"label": "pre_hi",  "side": "left", "target": (1.560, -0.360, 1.240), "height": 0.790, "wp": 0.28, "wy": -0.28, "com_fwd": 0.030, "dur": 0.70, "early_advance": False, "arm_kp_s": 8.0, "arm_kd_s": 3.0, **ad},
        {"label": "at_side", "side": "left", "target": (1.560, dy,     1.165), "height": 0.790, "wp": 0.46, "wy": -0.32, "com_fwd": 0.062, "dur": 0.75, "early_advance": False, "arm_kp_s": 8.5, "arm_kd_s": 3.0, **ad},
    ]
    for i, (xd, yd, zd) in enumerate([
        (1.422, dy, zd0),
        (1.408, dy + 0.015, zd0 - 0.004),
        (1.434, dy - 0.012, zd0 + 0.002),
    ]):
        wps += [
            {"label": f"s{i}_abv", "side": "left", "target": (xd, yd, 1.150),        "height": 0.790, "wp": 0.47, "wy": -0.44, "com_fwd": cf - 0.004, "dur": 0.60, "early_advance": False, "arm_kp_s": 8.5,  "arm_kd_s": 3.0, **ad},
            {"label": f"s{i}_drp", "side": "left", "target": (xd, yd, zd),           "height": 0.790, "wp": 0.47, "wy": -0.48, "com_fwd": cf,         "dur": 0.60, "early_advance": False, "arm_kp_s": 9.0,  "arm_kd_s": 3.0, **ad},
            {"label": f"s{i}_psh", "side": "left", "target": (1.585, yd, zd - 0.006),"height": 0.790, "wp": 0.47, "wy": -0.72, "com_fwd": cf,         "dur": 1.15, "early_advance": False, "arm_kp_s": 10.5, "arm_kd_s": 3.2, "waist_y_kp_s": 4.2, "waist_y_kd_s": 2.4, **ad},
        ]
    wps += [
        {"label": "ret1", "side": "left", "target": (1.55, -0.42, 1.18), "height": 0.780, "wp": 0.22, "wy": -0.15, "com_fwd": 0.020, "dur": 0.60, "arm_kp_s": 3.5},
        {"label": "ret2", "side": "left", "target": (1.50, -0.74, 1.15), "height": 0.760, "wp": 0.06, "wy": 0.00,  "com_fwd": 0.005, "dur": 0.65, "arm_kp_s": 3.5},
    ]
    return wps
