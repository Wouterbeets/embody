"""Layer 2 competing task strategies for TurnOnSinkFaucet composing prim_manip (500 Hz)."""
from prim_arm_fk import lift_wps
from prim_manip import sweep_faucet_comb_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _faucet_right_knife(cx=1.255, cy=-0.890):
    ad = {"adapt_door": True, "adapt_door_cx": cx, "adapt_door_cy": cy, "wr_r_pref": -1.55}
    wps = lift_wps("right", height=0.795, wp_end=0.18, wy_end=0.25) + [
        {"label": "pre_hi", "side": "right", "target": (1.43, -0.34, 1.18), "height": 0.795, "wp": 0.28, "wy": 0.40, "com_fwd": 0.036, "dur": 0.65, "early_advance": False, "arm_kp_s": 8.0, **ad},
    ]
    for i, (xd, yd, zd) in enumerate([(1.425, -0.065, 1.005), (1.410, -0.055, 1.005), (1.440, -0.075, 1.015)]):
        wps += [
            {"label": f"r{i}_abv", "side": "right", "target": (xd, yd, 1.14), "height": 0.795, "wp": 0.48, "wy": 0.52, "com_fwd": 0.074, "dur": 0.65, "early_advance": False, "arm_kp_s": 9.0, **ad},
            {"label": f"r{i}_drp", "side": "right", "target": (xd, yd, zd),   "height": 0.795, "wp": 0.48, "wy": 0.52, "com_fwd": 0.078, "dur": 0.65, "early_advance": False, "arm_kp_s": 9.5, **ad},
            {"label": f"r{i}_psh", "side": "right", "target": (1.585, yd, zd),"height": 0.795, "wp": 0.48, "wy": 0.05, "com_fwd": 0.072, "dur": 1.10, "early_advance": False, "arm_kp_s": 10.5, "arm_kd_s": 3.2, "waist_y_kp_s": 4.2, "waist_y_kd_s": 2.4, **ad},
        ]
    wps += [
        {"label": "ret1", "side": "right", "target": (1.44, -0.45, 1.18), "height": 0.770, "wp": 0.15, "wy": 0.0, "com_fwd": 0.015, "dur": 0.60, "arm_kp_s": 3.5},
        {"label": "ret2", "side": "right", "target": (1.36, -0.74, 1.14), "height": 0.760, "wp": 0.05, "wy": 0.0, "com_fwd": 0.005, "dur": 0.60, "arm_kp_s": 3.5},
    ]
    return wps


class FaucetTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        w_center = sweep_faucet_comb_wps(1.545, -0.068, 1.000, 0.070)
        w_close  = sweep_faucet_comb_wps(1.555, -0.068, 1.000, 0.070)
        w_left   = sweep_faucet_comb_wps(1.535, -0.068, 1.000, 0.070)
        w_rk     = _faucet_right_knife(1.255, -0.890)
        super().__init__(robot, nav_bus, {
            # sim_stance basin probe (seed 242): rknife 3/8 solved, 1/8 fell; short_c 3/12 solved, 6/12 fell -> rknife first.
            "TurnOnSinkFaucet": [
                {"id": "faucet_rknife",   "stance": (1.255, -0.890, HALF_PI),         "pos_tol": 0.034, "yaw_tol": 0.070, "want": 0.994, "wps": w_rk},
                {"id": "faucet_short_c",  "stance": (1.545, -0.888, HALF_PI + 0.015), "pos_tol": 0.034, "yaw_tol": 0.070, "want": 0.990, "wps": w_center},
                {"id": "faucet_short_r",  "stance": (1.555, -0.882, HALF_PI),         "pos_tol": 0.034, "yaw_tol": 0.070, "want": 0.985, "wps": w_close},
                {"id": "faucet_short_l",  "stance": (1.535, -0.900, HALF_PI),         "pos_tol": 0.034, "yaw_tol": 0.070, "want": 0.980, "wps": w_left},
                
            ],
        })
