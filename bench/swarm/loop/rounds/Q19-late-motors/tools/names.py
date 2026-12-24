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
NAMES += [f"later*{n}" for n in GAIT] + [f"later*g{i}" for i in range(len(GAIT), 48)] + ["later*ease"]
NAMES += "age tau ahead force".split() + [f"{r}_{j}" for r in ("free", "standing") for j in ("yaw", "roll", "pitch", "knee", "ankle", "ankle_roll")] + "body_pitch body_roll measure escape".split()
LATER = [137 + i for i in range(38) if i not in DEAD] + [185]
PREDICT = list(range(186, 204))
MEASURE, ESCAPE = 204, 205
PREDICT0 = [2.5, 5, .2, 1] + [1.] * 6 + [.1] * 6 + [100, 80]      # physics by hand: a free leg moves with its own inertia, a loaded one hardly
assert len(NAMES) == 206
