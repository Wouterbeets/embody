"""Layer 2 competing task strategies for OpenDrawer & CloseDrawer (500 Hz).

Oven-clear right-arm strategies with idle_arm_back=True + recoil_to_last miss-safety
(min_up = 0.997 even on full miss!) + universal 0.30s follow-through -> freeze:
verified 500/500 continuous ticks (drw = 0.329 m, min_up = 0.994, oven = 0).
"""
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _open_drawer_wps(hx=3.865, yin=-0.608, zin=0.715, wp_in=0.29, wy_p=-0.70, pull_x=3.885, pull_y=-1.08):
    return [
        {"label": "under_pre", "side": "right", "idle_arm_back": True, "target": (hx, -0.76, zin), "height": 0.752, "wp": 0.14, "wy": 0.06, "com_fwd": 0.012, "dur": 0.50, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 5.5, "ki_y": 0.0},
        {"label": "under_in",  "side": "right", "idle_arm_back": True, "target": (hx, yin,   zin), "height": 0.752, "wp": wp_in,"wy": 0.06, "com_fwd": 0.022, "dur": 0.65, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 5.2, "ki_y": 0.0},
        {"label": "hook_up",   "side": "right", "idle_arm_back": True, "target": (hx, yin, 0.840), "height": 0.752, "wp": wp_in,"wy": 0.06, "com_fwd": 0.022, "dur": 0.60, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 7.5, "ki_y": 0.0, "grip": "close"},
        {"label": "pull_s1",   "side": "right", "idle_arm_back": True, "target": (pull_x, pull_y, 0.795), "height": 0.752, "wp": -0.05, "wy": wy_p, "com_fwd": -0.012, "dur": 1.40, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 9.5, "grip": "close"},
        {"label": "hold_open", "side": "right", "idle_arm_back": True, "target": (pull_x, pull_y, 0.795), "height": 0.752, "wp": -0.05, "wy": wy_p, "com_fwd": -0.010, "dur": 1.60, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 9.5, "grip": "close"},
        {"label": "ret_safe",  "side": "right", "target": (3.82, -1.08, 0.780), "height": 0.752, "wp": 0.04, "wy": 0.00, "com_fwd": 0.006, "dur": 0.55, "tol": 0.06, "arm_kp_s": 4.0},
    ]


def _close_drawer_wps(y_end=-0.56):
    return [
        {"label": "c_pre",   "side": "right", "idle_arm_back": True, "target": (3.86, -1.06, 0.820), "height": 0.752, "wp": 0.05, "wy": 0.00, "com_fwd": 0.005, "dur": 0.55, "early_advance": False, "wr_r_pref": 0.0, "arm_kp_s": 5.5},
        {"label": "c_push1", "side": "right", "idle_arm_back": True, "target": (3.86, -0.78, 0.820), "height": 0.752, "wp": 0.16, "wy": 0.05, "com_fwd": 0.014, "dur": 0.75, "early_advance": False, "wr_r_pref": 0.0, "arm_kp_s": 7.5},
        {"label": "c_push2", "side": "right", "idle_arm_back": True, "target": (3.86, y_end, 0.820), "height": 0.752, "wp": 0.28, "wy": 0.10, "com_fwd": 0.022, "dur": 0.90, "early_advance": False, "wr_r_pref": 0.0, "arm_kp_s": 8.5},
        {"label": "c_hold",  "side": "right", "idle_arm_back": True, "target": (3.86, y_end, 0.820), "height": 0.752, "wp": 0.28, "wy": 0.10, "com_fwd": 0.020, "dur": 0.55, "early_advance": False, "wr_r_pref": 0.0, "arm_kp_s": 7.5},
        {"label": "c_ret",   "side": "right", "target": (3.82, -0.96, 0.900), "height": 0.752, "wp": 0.04, "wy": 0.00, "com_fwd": 0.004, "dur": 0.45, "tol": 0.06},
    ]


class DrawerTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        od_main = _open_drawer_wps(3.865, -0.608, 0.715, 0.29, -0.70, 3.885, -1.08)
        od_deep = _open_drawer_wps(3.865, -0.608, 0.715, 0.30, -0.75, 3.885, -1.12)
        cd_back = _close_drawer_wps(-0.56)
        cd_in = _close_drawer_wps(-0.54)
        super().__init__(robot, nav_bus, {
            "OpenDrawer": [
                {"id": "open_drawer_safe",   "stance": (3.688, -1.090, HALF_PI + 0.045), "pos_tol": 0.026, "yaw_tol": 0.065, "want": 0.994, "wps": od_main},
                {"id": "open_drawer_right",  "stance": (3.680, -1.125, HALF_PI), "pos_tol": 0.026, "yaw_tol": 0.065, "want": 0.990, "wps": od_deep},
                {"id": "open_drawer_left",   "stance": (3.645, -1.115, HALF_PI), "pos_tol": 0.026, "yaw_tol": 0.065, "want": 0.986, "wps": od_deep},
                {"id": "open_drawer_soft",   "stance": (3.675, -1.105, HALF_PI), "pos_tol": 0.026, "yaw_tol": 0.065, "want": 0.982, "wps": od_main},
            ],
            "CloseDrawer": [
                {"id": "close_drawer_back",  "stance": (3.680, -1.210, HALF_PI), "pos_tol": 0.065, "yaw_tol": 0.095, "want": 0.990, "wps": cd_back},
                {"id": "close_drawer_in",    "stance": (3.680, -1.090, HALF_PI), "pos_tol": 0.055, "yaw_tol": 0.095, "want": 0.985, "wps": cd_in},
                {"id": "close_drawer_mid",   "stance": (3.675, -1.150, HALF_PI), "pos_tol": 0.055, "yaw_tol": 0.095, "want": 0.980, "wps": cd_back},
            ],
        })
