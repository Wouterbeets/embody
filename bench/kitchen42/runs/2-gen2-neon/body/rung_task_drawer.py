"""Layer 2 competing task strategies for OpenDrawer & CloseDrawer (500 Hz).

Oven-clear right-arm strategies with idle_arm_back=True + recoil_to_last miss-safety
(min_up = 0.997 even on full miss!) + universal 0.30s follow-through -> freeze:
verified 500/500 continuous ticks (drw = 0.329 m, min_up = 0.994, oven = 0).
"""
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _open_drawer_wps(hx=3.865, yin=-0.605, zin=0.725, kp_in=4.0):
    return [
        {"label": "under_pre", "side": "right", "idle_arm_back": True, "target": (hx, -0.78, zin), "height": 0.752, "wp": 0.12, "wy": 0.05, "com_fwd": 0.010, "dur": 0.45, "tol": 0.03, "wr_r_pref": 1.50, "arm_kp_s": 4.5},
        {"label": "under_in",  "side": "right", "idle_arm_back": True, "target": (hx, yin,   zin), "height": 0.752, "wp": 0.24, "wy": 0.05, "com_fwd": 0.016, "dur": 0.65, "tol": 0.02, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": kp_in},
        {"label": "hook_up",   "side": "right", "idle_arm_back": True, "target": (hx, yin, 0.825), "height": 0.752, "wp": 0.24, "wy": 0.05, "com_fwd": 0.016, "dur": 0.50, "tol": 0.02, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 5.5, "grip": "close"},
        {"label": "pull_s1",   "side": "right", "idle_arm_back": True, "target": (hx + 0.06, -1.26, 0.800), "height": 0.752, "wp": -0.04, "wy": -0.45, "com_fwd": -0.014, "dur": 1.35, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 9.5, "grip": "close", "recoil_to_last": True, "recoil_after": 0.35, "recoil_cf": -0.016, "recoil_vf": -0.08},
        {"label": "hold_open", "side": "right", "idle_arm_back": True, "target": (hx + 0.06, -1.26, 0.800), "height": 0.752, "wp": 0.02,  "wy": -0.45, "com_fwd": 0.004,  "dur": 1.20, "early_advance": False, "wr_r_pref": 1.50, "arm_kp_s": 6.5, "grip": "close", "recoil_to_last": True, "recoil_after": 0.05, "recoil_cf": -0.016, "recoil_vf": -0.08},
        {"label": "ret_safe",  "side": "right", "target": (3.82, -1.06, 0.780), "height": 0.752, "wp": 0.04, "wy": 0.00, "com_fwd": 0.006, "dur": 0.55, "tol": 0.06, "arm_kp_s": 4.0},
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
        od_main = _open_drawer_wps(3.865, -0.605, 0.725, 4.0)
        od_soft = _open_drawer_wps(3.865, -0.610, 0.720, 3.5)
        cd_back = _close_drawer_wps(-0.56)
        cd_in = _close_drawer_wps(-0.54)
        super().__init__(robot, nav_bus, {
            "OpenDrawer": [
                {"id": "open_drawer_safe",   "stance": (3.680, -1.070, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.060, "want": 0.994, "wps": od_main},
                {"id": "open_drawer_right",  "stance": (3.700, -1.070, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.060, "want": 0.990, "wps": od_main},
                {"id": "open_drawer_left",   "stance": (3.665, -1.070, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.060, "want": 0.986, "wps": od_main},
                {"id": "open_drawer_soft",   "stance": (3.685, -1.065, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.060, "want": 0.982, "wps": od_soft},
            ],
            "CloseDrawer": [
                {"id": "close_drawer_back",  "stance": (3.680, -1.240, HALF_PI), "pos_tol": 0.025, "yaw_tol": 0.080, "want": 0.990, "wps": cd_back},
                {"id": "close_drawer_in",    "stance": (3.680, -1.080, HALF_PI), "pos_tol": 0.025, "yaw_tol": 0.080, "want": 0.985, "wps": cd_in},
                {"id": "close_drawer_mid",   "stance": (3.675, -1.160, HALF_PI), "pos_tol": 0.025, "yaw_tol": 0.080, "want": 0.980, "wps": cd_back},
            ],
        })
