"""What the numbers in walk.h mean, how far each may move in one search step, and which go together."""
import numpy as np

GAIT = ("step_ticks lean_back lean_speed v_target lean_stride knee_lift knee_land knee_switch foot_side side_speed pitch_target "
        "st_pitch st_pitch_rate st_roll st_roll_rate st_knee sw_kp sw_kd stk_kp stk_kd sw_ank_kp ank_kd stand_ticks st_yaw switch_phase - "
        "side_stride react st_yaw_rate ank_speed ank_pitch ank_roll vel_filter - vel_tilt knee_push height_kp height").split()
STEER = "turn ease ease_turn off0 settle brake speedup lean sw_yaw st_yaw_turn lead".split()
NAMES = GAIT + [f"g{i}" for i in range(len(GAIT), 48)] + STEER + [f"{j}{k}" for j in ("st_hip", "st_knee", "st_ank", "sw_hip", "sw_knee", "sw_ank") for k in range(5)]
NAMES += [f"turn*{n}" for n in GAIT] + [f"turn*g{i}" for i in range(len(GAIT), 48)]
DEAD = {25, 33, 22, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47}       # unused, or fixed: standing up is not the search's business
BASE = [i for i in range(38) if i not in DEAD] + [48 + i for i in range(7) if i != 4]
MORE = list(range(55, 59)) + list(range(59, 89))
SLOPES = [89 + i for i in range(38) if i not in DEAD]
assert len(NAMES) == 137
