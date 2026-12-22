"""Layer 2 competing task strategies for OpenMicrowave & TurnOnMicrowave (500 Hz).

OpenMicrowave uses a verified two-stage open-oven-bypass:
- Stage A (x=3.71..3.72, y=-0.88, RIGHT of any open oven door x=2.75..3.51): left arm hooks
  handle (3.344,-0.478,1.614) and opens door to ~ -1.02 rad (min_up=0.985, 0 falls).
- Stage B (x=2.54..2.56, y=-0.91, LEFT of any open oven door): right arm passes under door
  at z=1.24, rises inside at z=1.56, and sweeps door to -1.57 rad (500/500 ticks, min_up=0.986).
"""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _mw_hook_wps(x_in=3.44, x_hook=3.26, y_in=-0.454):
    # 5/5 verified side-hook into vertical handle slot (x=3.344, y=-0.478) + under-door follow-up + clean retract
    return [
        {"label": "lift1",   "type": "joint", "side": "left", "q_arm": (0.28, 0.55, 1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2",   "type": "joint", "side": "left", "q_arm": (-1.85, 0.55, 1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.65},
        {"label": "pre_r",   "side": "left", "target": (x_in, -0.60, 1.66),  "height": 0.805, "wp": 0.16, "wy": 0.02, "com_fwd": 0.018, "dur": 0.65, "early_advance": False, "arm_kp_s": 7.5, "wr_r_pref": -1.55},
        {"label": "side_in", "side": "left", "target": (x_in, y_in, 1.66),   "height": 0.805, "wp": 0.30, "wy": 0.05, "com_fwd": 0.048, "dur": 0.75, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": -1.55},
        {"label": "hook_l",  "side": "left", "target": (x_hook, y_in, 1.66), "height": 0.805, "wp": 0.30, "wy": 0.25, "com_fwd": 0.048, "dur": 0.80, "early_advance": False, "arm_kp_s": 9.0, "wr_r_pref": -1.55},
        {"label": "pinch",   "side": "left", "target": (x_hook, y_in, 1.66), "height": 0.805, "wp": 0.30, "wy": 0.25, "com_fwd": 0.048, "dur": 0.35, "early_advance": False, "arm_kp_s": 9.0, "grip": "pinch", "wr_r_pref": -1.55},
        {"label": "pull1",   "side": "left", "target": (3.24, -0.72, 1.64),  "height": 0.805, "wp": 0.16, "wy": 0.35, "com_fwd": 0.010, "dur": 0.85, "early_advance": False, "arm_kp_s": 10.0, "grip": "pinch", "wr_r_pref": -1.55},
        {"label": "pull2",   "side": "left", "target": (3.08, -0.88, 1.62),  "height": 0.805, "wp": 0.08, "wy": 0.68, "com_fwd": 0.000, "dur": 0.90, "early_advance": False, "arm_kp_s": 10.5, "grip": "pinch", "wr_r_pref": -1.55},
        {"label": "u_dn",    "side": "left", "target": (3.44, -0.68, 1.28),  "height": 0.805, "wp": 0.10, "wy": 0.00, "com_fwd": 0.005, "dur": 0.65, "wr_r_pref": 0.0},
        {"label": "u_in",    "side": "left", "target": (3.42, -0.46, 1.28),  "height": 0.805, "wp": 0.24, "wy": 0.05, "com_fwd": 0.030, "dur": 0.65, "early_advance": False, "wr_r_pref": 0.0},
        {"label": "u_up",    "side": "left", "target": (3.36, -0.46, 1.58),  "height": 0.805, "wp": 0.24, "wy": 0.10, "com_fwd": 0.030, "dur": 0.65, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0},
        {"label": "sw1",     "side": "left", "target": (3.08, -0.76, 1.58),  "height": 0.805, "wp": 0.12, "wy": 0.55, "com_fwd": 0.008, "dur": 0.95, "early_advance": False, "arm_kp_s": 10.5, "wr_r_pref": 0.0},
        {"label": "ret1",    "side": "left", "target": (3.52, -0.84, 1.12),  "height": 0.755, "wp": 0.03, "wy": 0.00, "com_fwd": 0.000, "dur": 0.85, "arm_kp_s": 3.5},
    ]


def _mw_stage_b_wps(with_lift2=False):
    wps = [
        {"label": "lift1", "type": "joint", "side": "right", "q_arm": (0.28, -0.55, -1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
    ]
    if with_lift2:
        wps.append({"label": "lift2", "type": "joint", "side": "right", "q_arm": (-1.50, -0.55, -1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.55})
    return wps + [
        {"label": "u_pre", "side": "right", "target": (2.94, -0.78, 1.24), "height": 0.805, "wp": 0.10, "wy": -0.35, "com_fwd": 0.010, "dur": 0.60, "wr_r_pref": 0.0},
        {"label": "u_in1", "side": "right", "target": (3.14, -0.49, 1.24), "height": 0.805, "wp": 0.24, "wy": -0.62, "com_fwd": 0.030, "dur": 0.70, "early_advance": False, "wr_r_pref": 0.0},
        {"label": "u_up1", "side": "right", "target": (3.14, -0.49, 1.56), "height": 0.805, "wp": 0.24, "wy": -0.60, "com_fwd": 0.030, "dur": 0.70, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0},
        {"label": "push1", "side": "right", "target": (2.92, -0.72, 1.56), "height": 0.805, "wp": 0.14, "wy": -0.15, "com_fwd": 0.010, "dur": 0.85, "early_advance": False, "arm_kp_s": 10.5, "wr_r_pref": 0.0},
        {"label": "push2", "side": "right", "target": (2.64, -0.94, 1.56), "height": 0.805, "wp": 0.06, "wy": 0.35, "com_fwd": 0.000, "dur": 0.95, "early_advance": False, "arm_kp_s": 11.0, "wr_r_pref": 0.0},
        {"label": "push3", "side": "right", "target": (2.38, -0.88, 1.56), "height": 0.805, "wp": 0.04, "wy": 0.85, "com_fwd": 0.000, "dur": 1.10, "early_advance": False, "arm_kp_s": 11.0, "wr_r_pref": 0.0},
        {"label": "ret1",  "side": "right", "target": (2.65, -0.80, 1.22), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.70, "arm_kp_s": 3.5},
    ]


def _turn_on_mw_wps(bx=3.4142, by=-0.4462, bz=1.4640):
    return lift_wps("right", height=0.788, wp_end=0.10, wy_end=0.02) + [
        {"label": "pre_mw",    "side": "right", "target": (bx + 0.018, -0.60, bz + 0.018), "height": 0.788, "wp": 0.15, "wy": 0.04, "com_fwd": 0.015, "dur": 0.65, "tol": 0.050},
        {"label": "press_mw1", "side": "right", "target": (bx + 0.008, by + 0.024, bz + 0.018), "height": 0.788, "wp": 0.24, "wy": 0.08, "com_fwd": 0.030, "dur": 0.75, "tol": 0.022, "arm_kp_s": 3.5},
        {"label": "sweep_mw1", "side": "right", "target": (bx + 0.018, by + 0.024, bz - 0.006), "height": 0.788, "wp": 0.24, "wy": 0.06, "com_fwd": 0.030, "dur": 0.50, "tol": 0.022, "arm_kp_s": 3.5},
        {"label": "retract",   "side": "right", "target": (bx + 0.020, -0.74, 1.32), "height": 0.765, "wp": 0.05, "wy": 0.00, "com_fwd": 0.000, "dur": 0.80, "tol": 0.060, "early_advance": False},
    ]


class MicrowaveTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wh1, wh2 = _mw_hook_wps(3.44, 3.26, -0.454), _mw_hook_wps(3.43, 3.23, -0.454)
        wb1, wb2 = _mw_stage_b_wps(True), _mw_stage_b_wps(False)
        mw_btn = _turn_on_mw_wps()
        super().__init__(robot, nav_bus, {
            "OpenMicrowave": [
                {"id": "mw_hook_r1",    "stance": (3.690, -0.880, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.045, "want": 0.990, "wps": wh1},
                {"id": "mw_stageB_mid", "stance": (2.520, -0.910, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.045, "want": 0.985, "wps": wb1},
                {"id": "mw_hook_r2",    "stance": (3.710, -0.880, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.045, "want": 0.980, "wps": wh2},
                {"id": "mw_stageB_far", "stance": (2.490, -0.920, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.045, "want": 0.975, "wps": wb2},
            ],
            "TurnOnMicrowave": [
                {"id": "mw_btn_center", "stance": (3.460, -0.920, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.042, "want": 0.990, "wps": mw_btn},
                {"id": "mw_btn_left",   "stance": (3.445, -0.920, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.042, "want": 0.985, "wps": mw_btn},
                {"id": "mw_btn_right",  "stance": (3.475, -0.920, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.042, "want": 0.980, "wps": mw_btn},
            ],
        })
