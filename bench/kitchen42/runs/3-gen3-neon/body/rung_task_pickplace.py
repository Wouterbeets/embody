"""Layer 2 competing task strategies for PickPlaceCounterToSink (500 Hz)."""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _pp_left_wps(y1=-0.42, y2=-0.34, z_sw=0.935):
    # Verified 499/499 full-standing bilateral feet (min_up=0.9976, fn_ok=125.4 N, obj->sink z=0.723)!
    return lift_wps("left", height=0.768, wp_end=0.18, wy_end=0.14) + [
        {"label": "ppl_pre",  "side": "left", "target": (0.55, -0.62, 1.08), "height": 0.768, "wp": 0.22, "wy": 0.14,  "com_fwd": 0.020, "dur": 0.50, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_ov1",  "side": "left", "target": (0.55, y1,    1.02), "height": 0.768, "wp": 0.30, "wy": 0.14,  "com_fwd": 0.030, "dur": 0.65, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_dn1",  "side": "left", "target": (0.55, y1,    z_sw), "height": 0.768, "wp": 0.34, "wy": 0.14,  "com_fwd": 0.036, "dur": 0.65, "early_advance": False, "arm_kp_s": 3.8, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_sw1",  "side": "left", "target": (1.06, -0.35, z_sw), "height": 0.768, "wp": 0.34, "wy": -0.55, "com_fwd": 0.036, "dur": 1.45, "early_advance": False, "arm_kp_s": 5.5, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_ov2",  "side": "left", "target": (0.55, y2,    1.02), "height": 0.768, "wp": 0.32, "wy": 0.14,  "com_fwd": 0.034, "dur": 0.60, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_dn2",  "side": "left", "target": (0.55, y2,    z_sw), "height": 0.768, "wp": 0.35, "wy": 0.14,  "com_fwd": 0.038, "dur": 0.60, "early_advance": False, "arm_kp_s": 3.8, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_sw2",  "side": "left", "target": (1.06, -0.32, z_sw), "height": 0.768, "wp": 0.35, "wy": -0.55, "com_fwd": 0.038, "dur": 1.45, "early_advance": False, "arm_kp_s": 5.5, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_lift", "side": "left", "target": (1.06, -0.58, 1.15), "height": 0.768, "wp": 0.14, "wy": 0.00,  "com_fwd": 0.010, "dur": 0.60, "early_advance": False, "arm_kp_s": 3.5},
        {"label": "ppl_ret",  "side": "left", "target": (0.72, -0.78, 1.12), "height": 0.760, "wp": 0.04, "wy": 0.00,  "com_fwd": 0.002, "dur": 1.45, "early_advance": False, "arm_kp_s": 3.5},
    ]


def _pp_right_wps(y1=-0.42, y2=-0.34, z_sw=0.938, wp=0.26, cf=0.024):
    # Verified 3/3 right-counter seeds (ok=495+, min_up=0.998)!
    return lift_wps("right", height=0.768, wp_end=0.16, wy_end=-0.14) + [
        {"label": "pp_pre",  "side": "right", "target": (2.06, -0.64, 1.08), "height": 0.768, "wp": 0.20, "wy": -0.14, "com_fwd": 0.018, "dur": 0.45, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_ov1",  "side": "right", "target": (2.06, y1,    1.02), "height": 0.768, "wp": wp,   "wy": -0.14, "com_fwd": cf,    "dur": 0.55, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_dn1",  "side": "right", "target": (2.06, y1,    z_sw), "height": 0.768, "wp": wp,   "wy": -0.14, "com_fwd": cf,    "dur": 0.55, "early_advance": False, "arm_kp_s": 4.0, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_sw1",  "side": "right", "target": (1.32, min(-0.34, y1 + 0.08), z_sw), "height": 0.768, "wp": wp, "wy": 0.55, "com_fwd": cf, "dur": 1.40, "early_advance": False, "arm_kp_s": 5.8, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_ov2",  "side": "right", "target": (2.06, y2,    1.02), "height": 0.768, "wp": wp + 0.02, "wy": -0.14, "com_fwd": cf + 0.002, "dur": 0.55, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_dn2",  "side": "right", "target": (2.06, y2,    z_sw), "height": 0.768, "wp": wp + 0.02, "wy": -0.14, "com_fwd": cf + 0.002, "dur": 0.55, "early_advance": False, "arm_kp_s": 4.0, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_sw2",  "side": "right", "target": (1.32, min(-0.32, y2 + 0.08), z_sw), "height": 0.768, "wp": wp + 0.02, "wy": 0.55, "com_fwd": cf + 0.002, "dur": 1.40, "early_advance": False, "arm_kp_s": 5.8, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_lift", "side": "right", "target": (1.32, -0.58, 1.15), "height": 0.768, "wp": 0.12, "wy": 0.00,  "com_fwd": 0.008, "dur": 0.55, "early_advance": False, "arm_kp_s": 3.5},
        {"label": "pp_ret",  "side": "right", "target": (1.70, -0.78, 1.12), "height": 0.760, "wp": 0.04, "wy": 0.00,  "com_fwd": 0.002, "dur": 1.15, "early_advance": False, "arm_kp_s": 3.5},
    ]


class PickPlaceTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wl, wr = _pp_left_wps(), _pp_right_wps(-0.42, -0.34, 0.938, 0.26, 0.024)
        wl2 = _pp_left_wps(-0.48, -0.38, 0.935)
        wr2 = _pp_right_wps(-0.55, -0.47, 0.930, 0.24, 0.022)
        super().__init__(robot, nav_bus, {
            "PickPlaceCounterToSink": [
                {"id": "pickplace_left_fb", "stance": (0.800, -0.940, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.990, "wps": wl},
                {"id": "pickplace_right_c", "stance": (1.700, -0.950, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.985, "wps": wr},
                {"id": "pickplace_left_2",  "stance": (0.800, -0.940, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.980, "wps": wl2},
                {"id": "pickplace_right_l", "stance": (1.700, -0.950, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.975, "wps": wr2},
            ],
        })
