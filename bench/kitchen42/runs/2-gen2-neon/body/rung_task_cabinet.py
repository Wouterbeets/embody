"""Layer 2 competing X-comb task strategies for OpenCabinet (500 Hz)."""
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _open_cab_wps(hx=0.68):
    # Safe side-clear lift + compliant kp=5.0 Stage 1 + extended u_drop Stage 2
    return [
        {"label": "lift1",   "type": "joint", "side": "right", "q_arm": (0.28, -0.55, -1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.50},
        {"label": "lift2",   "type": "joint", "side": "right", "q_arm": (-1.85, -0.55, -1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.70},
        {"label": "pre_hi",  "side": "right", "target": (hx, -0.660, 1.59), "height": 0.805, "wp": 0.14, "wy": 0.0, "com_fwd": 0.015, "dur": 0.70, "early_advance": False, "wr_r_pref": 1.55},
        {"label": "in",      "side": "right", "target": (hx, -0.415, 1.57), "height": 0.805, "wp": 0.32, "wy": 0.0, "com_fwd": 0.065, "dur": 0.85, "early_advance": False, "arm_kp_s": 5.0, "wr_r_pref": 1.55},
        {"label": "pinch",   "side": "right", "target": (hx, -0.415, 1.57), "height": 0.805, "wp": 0.32, "wy": 0.0, "com_fwd": 0.065, "dur": 0.45, "early_advance": False, "arm_kp_s": 5.0, "grip": "close", "wr_r_pref": 1.55},
        {"label": "pull1",   "side": "right", "target": (0.62, -0.640, 1.57), "height": 0.805, "wp": 0.14, "wy": 0.25, "com_fwd": 0.005, "dur": 0.90, "early_advance": False, "arm_kp_s": 9.5, "grip": "close", "wr_r_pref": 1.55},
        {"label": "pull2",   "side": "right", "target": (0.44, -0.780, 1.57), "height": 0.805, "wp": 0.06, "wy": 0.60, "com_fwd": 0.0, "dur": 0.95, "early_advance": False, "arm_kp_s": 9.5, "grip": "close", "wr_r_pref": 1.55},
        {"label": "pull3",   "side": "right", "target": (0.20, -0.760, 1.55), "height": 0.805, "wp": 0.04, "wy": 1.05, "com_fwd": 0.0, "dur": 1.00, "early_advance": False, "arm_kp_s": 9.5, "grip": "close", "wr_r_pref": 1.55},
        {"label": "u_drop",  "side": "right", "target": (0.28, -0.820, 1.24), "height": 0.805, "wp": 0.04, "wy": 0.40, "com_fwd": 0.0, "dur": 0.60, "wr_r_pref": 0.0},
        {"label": "u_right", "side": "right", "target": (0.78, -0.780, 1.24), "height": 0.805, "wp": 0.04, "wy": -0.10, "com_fwd": 0.0, "dur": 0.65, "wr_r_pref": 0.0},
        {"label": "u_up",    "side": "right", "target": (0.76, -0.700, 1.54), "height": 0.805, "wp": 0.08, "wy": -0.10, "com_fwd": 0.0, "dur": 0.65, "wr_r_pref": 0.0},
        {"label": "px_go1",  "side": "right", "target": (0.44, -0.740, 1.54), "height": 0.805, "wp": 0.06, "wy": 0.45, "com_fwd": 0.0, "dur": 0.90, "early_advance": False, "arm_kp_s": 10.0, "wr_r_pref": 0.0},
        {"label": "px_go2",  "side": "right", "target": (0.12, -0.660, 1.54), "height": 0.805, "wp": 0.04, "wy": 1.05, "com_fwd": 0.0, "dur": 1.20, "early_advance": False, "arm_kp_s": 10.0, "wr_r_pref": 0.0},
        {"label": "px_go3",  "side": "right", "target": (0.00, -0.540, 1.52), "height": 0.805, "wp": 0.04, "wy": 1.30, "com_fwd": 0.0, "dur": 1.15, "early_advance": False, "arm_kp_s": 10.0, "wr_r_pref": 0.0},
        {"label": "ret1",    "side": "right", "target": (0.52, -0.780, 1.24), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.0, "dur": 0.70, "arm_kp_s": 3.5},
    ]


class CabinetTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        w68, w67, w69 = _open_cab_wps(0.68), _open_cab_wps(0.67), _open_cab_wps(0.69)
        super().__init__(robot, nav_bus, {
            "OpenCabinet": [
                {"id": "cab_kp5_hx68", "stance": (0.620, -0.900, HALF_PI - 0.03), "pos_tol": 0.016, "yaw_tol": 0.035, "want": 0.990, "wps": w68},
                {"id": "cab_kp5_hx67", "stance": (0.620, -0.900, HALF_PI),        "pos_tol": 0.016, "yaw_tol": 0.035, "want": 0.985, "wps": w67},
                {"id": "cab_kp5_hx69", "stance": (0.635, -0.900, HALF_PI),        "pos_tol": 0.016, "yaw_tol": 0.035, "want": 0.980, "wps": w69},
                {"id": "cab_kp5_close","stance": (0.620, -0.885, HALF_PI),        "pos_tol": 0.016, "yaw_tol": 0.035, "want": 0.975, "wps": w68},
            ],
        })
