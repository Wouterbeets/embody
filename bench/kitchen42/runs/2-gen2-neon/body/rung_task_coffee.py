"""Layer 2 competing task strategies for StartCoffeeMachine (500 Hz)."""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _coffee_wps(bx=0.4503, by=-0.3735, bz1=1.1464):
    return lift_wps("right", height=0.765, wp_end=0.14, wy_end=0.08) + [
        {"label": "pre_hi", "side": "right", "target": (bx + 0.010, by - 0.16, bz1 + 0.080), "height": 0.765, "wp": 0.20, "wy": 0.14, "com_fwd": 0.028, "dur": 0.65, "tol": 0.045},
        {"label": "press_hi1", "side": "right", "target": (bx + 0.010, by + 0.0185, bz1 + 0.080), "height": 0.765, "wp": 0.26, "wy": 0.18, "com_fwd": 0.040, "dur": 1.10, "tol": 0.020, "arm_kp_s": 1.6, "ki_y": 0.0, "recoil_to_last": True, "recoil_cf": 0.010, "recoil_vf": -0.09, "recoil_after": 0.25, "tap_y_thresh": by - 0.0205, "tap_hold_s": 0.02, "adapt_coffee_v2": True},
        {"label": "retract", "side": "right", "target": (bx + 0.010, by - 0.1865, 1.2000), "height": 0.765, "wp": 0.20, "wy": 0.06, "com_fwd": 0.030, "dur": 0.95, "tol": 0.060, "early_advance": False, "arm_kp_s": 1.6},
    ]


class CoffeeTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wps = _coffee_wps()
        super().__init__(robot, nav_bus, {
            "StartCoffeeMachine": [
                {"id": "coffee_tap_center", "stance": (0.470, -0.985, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.990, "wps": wps},
                {"id": "coffee_tap_close",  "stance": (0.470, -0.965, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.985, "wps": wps},
                {"id": "coffee_tap_left",   "stance": (0.452, -0.985, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.045, "want": 0.980, "wps": wps},
            ],
        })
