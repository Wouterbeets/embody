"""Layer 2 competing task strategies for PickPlaceCounterToSink (500 Hz)."""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _pp_right_wps(ox=1.7809, oy=-0.3416, oz=0.9332):
    return lift_wps("right", height=0.768, wp_end=0.18, wy_end=-0.08) + [
        {"label": "pp_pre",   "side": "right", "target": (ox + 0.10, -0.60, 1.15), "height": 0.768, "wp": 0.24, "wy": -0.06, "com_fwd": 0.022, "dur": 0.65, "tol": 0.045, "adapt_yaw": True},
        {"label": "pp_over",  "side": "right", "target": (ox + 0.10, oy, 1.09), "height": 0.768, "wp": 0.32, "wy": -0.08, "com_fwd": 0.034, "dur": 0.85, "tol": 0.030, "early_advance": False, "adapt_yaw": True},
        {"label": "pp_down",  "side": "right", "target": (ox + 0.09, oy, oz + 0.009), "height": 0.768, "wp": 0.34, "wy": -0.08, "com_fwd": 0.036, "dur": 0.80, "tol": 0.025, "early_advance": False, "arm_kp_s": 3.0, "adapt_yaw": True},
        {"label": "pp_sweep", "side": "right", "target": (ox - 0.37, oy - 0.01, oz + 0.009), "height": 0.768, "wp": 0.34, "wy": 0.35, "com_fwd": 0.036, "dur": 1.35, "tol": 0.030, "early_advance": False, "arm_kp_s": 4.2, "adapt_yaw": True},
        {"label": "pp_sw2_u", "side": "right", "target": (ox + 0.11, oy + 0.02, 1.06), "height": 0.768, "wp": 0.34, "wy": -0.10, "com_fwd": 0.036, "dur": 0.75, "tol": 0.035, "adapt_yaw": True},
        {"label": "pp_sw2_d", "side": "right", "target": (ox + 0.10, oy + 0.02, oz + 0.007), "height": 0.768, "wp": 0.35, "wy": -0.10, "com_fwd": 0.038, "dur": 0.70, "tol": 0.025, "early_advance": False, "arm_kp_s": 3.0, "adapt_yaw": True},
        {"label": "pp_sw2",   "side": "right", "target": (ox - 0.40, oy, oz + 0.007), "height": 0.768, "wp": 0.35, "wy": 0.37, "com_fwd": 0.038, "dur": 1.40, "tol": 0.030, "early_advance": False, "arm_kp_s": 4.3, "adapt_yaw": True},
        {"label": "pp_lift",  "side": "right", "target": (ox - 0.25, oy - 0.14, 1.13), "height": 0.768, "wp": 0.22, "wy": 0.12, "com_fwd": 0.012, "dur": 0.55, "tol": 0.050},
        {"label": "retract",  "side": "right", "target": (ox - 0.05, -0.66, 1.16), "height": 0.760, "wp": 0.10, "wy": 0.00, "com_fwd": 0.000, "dur": 0.70, "tol": 0.060},
    ]


def _pp_left_wps(ox=0.6480, oy=-0.4711, oz=0.9332):
    return lift_wps("left", height=0.768, wp_end=0.18, wy_end=0.08) + [
        {"label": "ppl_pre",  "side": "left", "target": (ox - 0.10, -0.64, 1.15), "height": 0.768, "wp": 0.24, "wy": 0.06, "com_fwd": 0.022, "dur": 0.65, "tol": 0.045, "adapt_yaw": True},
        {"label": "ppl_over", "side": "left", "target": (ox - 0.10, oy, 1.09), "height": 0.768, "wp": 0.32, "wy": 0.08, "com_fwd": 0.034, "dur": 0.85, "tol": 0.030, "early_advance": False, "adapt_yaw": True},
        {"label": "ppl_down", "side": "left", "target": (ox - 0.09, oy, oz + 0.009), "height": 0.768, "wp": 0.34, "wy": 0.08, "com_fwd": 0.036, "dur": 0.80, "tol": 0.025, "early_advance": False, "arm_kp_s": 3.0, "adapt_yaw": True},
        {"label": "ppl_swp",  "side": "left", "target": (ox + 0.37, oy - 0.01, oz + 0.009), "height": 0.768, "wp": 0.34, "wy": -0.35, "com_fwd": 0.036, "dur": 1.35, "tol": 0.030, "early_advance": False, "arm_kp_s": 4.2, "adapt_yaw": True},
        {"label": "ppl_ret",  "side": "left", "target": (ox + 0.05, -0.66, 1.16), "height": 0.760, "wp": 0.10, "wy": 0.00, "com_fwd": 0.000, "dur": 0.70, "tol": 0.060},
    ]


class PickPlaceTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wr, wl = _pp_right_wps(), _pp_left_wps()
        super().__init__(robot, nav_bus, {
            "PickPlaceCounterToSink": [
                {"id": "pickplace_right_c", "stance": (1.620, -0.940, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.990, "wps": wr},
                {"id": "pickplace_right_l", "stance": (1.590, -0.940, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.985, "wps": wr},
                {"id": "pickplace_left_fb", "stance": (0.810, -0.960, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.980, "wps": wl},
            ],
        })
