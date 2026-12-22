"""Layer 2 4-stage competing strategies for double-door OpenCabinet composing prim_door (500 Hz).

Double doors (cab_main_main_group, center x=2.25, handles at x=2.205 / 2.295, y=-0.437, z=1.579):
1. cab_crack_r: left arm hooks right handle via gap-center y=-0.420 (6/7 basin, qR=+0.80..+0.93).
2. cab_sweep_r: left arm under-door sweep clear of microwave (7/7 basin, qR=+1.57, up=0.97..0.99).
3. cab_crack_l: left arm hooks left handle with right door open (qL=-0.81..-1.10, up=0.98+).
4. cab_sweep_l: right arm under-door sweep + 1.30s hold (7/7 basin, 500/500 ticks, up=0.97..0.98).
"""
from prim_door import hook_and_pull_wps, under_door_sweep_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _cab_crack_r(sx=2.58, sy=-0.870):
    wps = hook_and_pull_wps(
        "left", sx, sy, 2.40, 2.23, -0.420, 1.70,
        (2.35, -0.68, 1.66), (2.64, -0.86, 1.62), (2.48, -0.78, 1.24),
        wy_in=-0.05, wy_hook=0.12, wy_p1=-0.25, wy_p2=-0.82,
    )
    for w in wps:
        if w["label"] in ("in", "pre_hi"):
            w["arm_kp_s"] = 8.5
    return wps


def _cab_sweep_r(sx=2.58, sy=-0.900):
    wps = under_door_sweep_wps("left", -1, 2.25, sx, sy, hold_s=0.35)
    for w in wps:
        if w["label"] == "push2":
            w["target"] = (2.78, -0.90, 1.58)
            w["wy"] = -0.45
        elif w["label"] in ("push3", "hold"):
            w["target"] = (2.86, -0.94, 1.58)
            w["wy"] = -0.65
            w["arm_kp_s"] = 8.5
    return wps


def _cab_crack_l(sx=2.50, sy=-0.858):
    wps = hook_and_pull_wps(
        "left", sx, sy, 2.31, 2.13, -0.420, 1.70,
        (2.14, -0.68, 1.66), (1.96, -0.84, 1.62), (2.35, -0.80, 1.24),
        wy_in=-0.05, wy_hook=0.14, wy_p1=0.25, wy_p2=0.68,
    )
    for w in wps:
        if w["label"] in ("in", "pre_hi"):
            w["arm_kp_s"] = 8.5
    return wps


def _cab_sweep_l(sx=1.56, sy=-0.900):
    return under_door_sweep_wps("right", +1, 2.25, sx, sy, hold_s=1.30)


class CabinetTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        super().__init__(robot, nav_bus, {
            "OpenCabinet": [
                {"id": "cab_crack_r",  "stance": (2.580, -0.870, HALF_PI),        "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.990, "wps": _cab_crack_r(2.58, -0.870)},
                {"id": "cab_sweep_r",  "stance": (2.580, -0.900, HALF_PI),        "pos_tol": 0.020, "yaw_tol": 0.040, "want": 0.985, "wps": _cab_sweep_r(2.58, -0.900)},
                {"id": "cab_crack_l",  "stance": (2.500, -0.858, HALF_PI),        "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.980, "wps": _cab_crack_l(2.50, -0.858)},
                {"id": "cab_crack_l2", "stance": (2.490, -0.858, HALF_PI + 0.02), "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.978, "wps": _cab_crack_l(2.49, -0.858)},
                {"id": "cab_sweep_l",  "stance": (1.560, -0.900, HALF_PI),        "pos_tol": 0.020, "yaw_tol": 0.040, "want": 0.975, "wps": _cab_sweep_l(1.56, -0.900)},
            ],
        })
