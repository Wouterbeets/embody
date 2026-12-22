"""Layer 2 competing task strategies for TurnOnSinkFaucet (500 Hz, 4/7 basin PASS, 0 falls)."""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _faucet_wrr55(cx=1.59, dy=-0.040, cf_drop=0.083):
    # Verified 4/7 PASS (0/7 falls, 0/7 inv): flat-bar diagonal shaft push + damped waist-yaw torque!
    return lift_wps("left", height=0.790, wp_end=0.22, wy_end=-0.20) + [
        {"label": "pre_side",  "side": "left", "target": (1.560, -0.340, 1.150), "height": 0.790, "wp": 0.34, "wy": -0.32, "com_fwd": 0.038,   "dur": 0.60, "tol": 0.040, "early_advance": False, "arm_kp_s": 8.0,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "at_side",   "side": "left", "target": (1.560, dy, 1.150),     "height": 0.790, "wp": 0.49, "wy": -0.32, "com_fwd": 0.068,   "dur": 0.75, "tol": 0.030, "early_advance": False, "arm_kp_s": 8.0,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "above_gap", "side": "left", "target": (1.450, dy, 1.140),     "height": 0.790, "wp": 0.49, "wy": -0.48, "com_fwd": 0.072,   "dur": 0.80, "tol": 0.020, "early_advance": False, "arm_kp_s": 8.0,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "drop_gap",  "side": "left", "target": (1.444, dy, 1.005),     "height": 0.790, "wp": 0.49, "wy": -0.56, "com_fwd": cf_drop, "dur": 0.80, "tol": 0.020, "early_advance": False, "arm_kp_s": 8.5,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "push_x1",   "side": "left", "target": (1.620, dy, 1.004),     "height": 0.790, "wp": 0.49, "wy": -0.88, "com_fwd": cf_drop, "dur": 1.45, "tol": 0.030, "early_advance": False, "arm_kp_s": 13.5, "arm_kd_s": 3.5, "waist_y_kp_s": 6.0, "waist_y_kd_s": 2.8, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "push_x2",   "side": "left", "target": (1.740, dy, 1.000),     "height": 0.790, "wp": 0.49, "wy": -0.90, "com_fwd": 0.081,   "dur": 1.15, "tol": 0.030, "early_advance": False, "arm_kp_s": 14.5, "arm_kd_s": 3.5, "waist_y_kp_s": 6.0, "waist_y_kd_s": 2.8, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "p2_above",  "side": "left", "target": (1.444, dy, 1.140),     "height": 0.790, "wp": 0.49, "wy": -0.48, "com_fwd": 0.072,   "dur": 0.70, "tol": 0.020, "early_advance": False, "arm_kp_s": 8.0,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "p2_drop",   "side": "left", "target": (1.438, dy, 1.005),     "height": 0.790, "wp": 0.49, "wy": -0.56, "com_fwd": cf_drop, "dur": 0.75, "tol": 0.020, "early_advance": False, "arm_kp_s": 8.5,  "arm_kd_s": 3.0, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "p2_push",   "side": "left", "target": (1.740, dy, 1.000),     "height": 0.790, "wp": 0.49, "wy": -0.90, "com_fwd": cf_drop, "dur": 1.35, "tol": 0.030, "early_advance": False, "arm_kp_s": 14.5, "arm_kd_s": 3.5, "waist_y_kp_s": 6.0, "waist_y_kd_s": 2.8, "adapt_faucet": True, "adapt_faucet_cx": cx, "wr_r_pref": -0.55},
        {"label": "retract1",  "side": "left", "target": (1.588, -0.340, 1.150), "height": 0.785, "wp": 0.30, "wy": -0.25, "com_fwd": 0.035,   "dur": 0.65, "tol": 0.060, "arm_kp_s": 3.5},
        {"label": "retract2",  "side": "left", "target": (1.508, -0.540, 1.180), "height": 0.765, "wp": 0.14, "wy": 0.00,  "com_fwd": 0.015,   "dur": 0.65, "tol": 0.060, "arm_kp_s": 3.5},
    ]


class FaucetTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        w_best = _faucet_wrr55(1.59, -0.040, 0.083)
        w_y036 = _faucet_wrr55(1.59, -0.036, 0.083)
        super().__init__(robot, nav_bus, {
            "TurnOnSinkFaucet": [
                {"id": "faucet_bar_c90",   "stance": (1.590, -0.905, HALF_PI), "pos_tol": 0.014, "yaw_tol": 0.045, "want": 0.990, "wps": w_best},
                {"id": "faucet_bar_c89",   "stance": (1.590, -0.892, HALF_PI), "pos_tol": 0.014, "yaw_tol": 0.045, "want": 0.985, "wps": w_best},
                {"id": "faucet_bar_y036",  "stance": (1.590, -0.905, HALF_PI), "pos_tol": 0.014, "yaw_tol": 0.045, "want": 0.980, "wps": w_y036},
                {"id": "faucet_bar_shift", "stance": (1.582, -0.900, HALF_PI), "pos_tol": 0.014, "yaw_tol": 0.045, "want": 0.975, "wps": w_best},
            ],
        })
