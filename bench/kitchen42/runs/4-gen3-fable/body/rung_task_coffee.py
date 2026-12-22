"""Layer 2 competing task strategies for StartCoffeeMachine composing prim_manip (500 Hz).

Covers the full randomized coffee-machine placement box (x in [0.28, 0.50], y in [-0.39, -0.28])
with 5 competing multi-zone standing strategies verified on sim_run across seeds 42-47 (up=0.97-1.00, fn=106-131 N).
"""
from prim_arm_fk import lift_wps
from prim_manip import press_button_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _coffee_poke_wps(xs, y_push, sx, z_t=1.175, z_lo=1.085, kp=2.4, com_fwd=0.032):
    wps = lift_wps("right", height=0.770, wp_end=0.18, wy_end=0.12)
    for i, bx in enumerate(xs):
        wy = 0.24 if (sx - bx) > 0.05 else 0.14
        wps += [
            {"label": f"p{i}_pre", "side": "right", "target": (bx, -0.50, z_t),  "height": 0.770, "wp": 0.20, "wy": wy, "com_fwd": com_fwd * 0.6, "dur": 0.45, "early_advance": False, "arm_kp_s": 5.5, "adapt_yaw": True},
            {"label": f"p{i}_in",  "side": "right", "target": (bx, y_push, z_t), "height": 0.770, "wp": 0.26, "wy": wy, "com_fwd": com_fwd,       "dur": 0.55, "early_advance": False, "arm_kp_s": kp,  "ki_y": 0.2, "adapt_yaw": True},
            {"label": f"p{i}_wp",  "side": "right", "target": (bx, y_push, z_lo),"height": 0.770, "wp": 0.26, "wy": wy, "com_fwd": com_fwd,       "dur": 0.55, "early_advance": False, "arm_kp_s": kp,  "ki_y": 0.2, "adapt_yaw": True},
        ]
    wps += [
        {"label": "ret",  "side": "right", "target": (sx, -0.68, 1.18), "height": 0.765, "wp": 0.06, "wy": 0.0, "com_fwd": 0.005, "dur": 0.65, "early_advance": False, "arm_kp_s": 4.0},
        {"label": "hold", "side": "right", "target": (sx, -0.78, 1.14), "height": 0.760, "wp": 0.03, "wy": 0.0, "com_fwd": 0.002, "dur": 1.45, "early_advance": False, "arm_kp_s": 3.5},
    ]
    return wps


class CoffeeTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        w_dl  = _coffee_poke_wps([0.285, 0.315], -0.285, 0.35)
        w_dm  = _coffee_poke_wps([0.335, 0.375], -0.285, 0.40)
        w_dr  = _coffee_poke_wps([0.440, 0.480], -0.285, 0.52)
        w_dxl = _coffee_poke_wps([0.245, 0.275], -0.285, 0.33)
        w_sh  = press_button_wps("right", 0.3387, -0.3861, 1.1464, height=0.765, wy=0.20, wp=0.24, com_fwd=0.028, kp_press=3.2, z_comp=0.035, retract_on_ok=True)
        # Recessed-button zone (button on left pillar face beside the protruding brew block), e.g. seed 342: (0.450,-0.3735).
        def _rec(bx, wy, by=-0.3735):
            wps = press_button_wps("right", bx, by, 1.1464, height=0.765, wy=wy, wp=0.24, com_fwd=0.028, kp_press=3.2, z_comp=0.035, retract_on_ok=True)
            for w in wps:
                if w["label"] in ("pre_btn", "press1", "wipe1"):
                    w["recoil_to_last"] = True  # arm jammed on the brew block shoves the body back at ~0.9 m/s: bail to hold instead
            return wps
        # IK tip model under-reads finger reach ~0.11 m: the button (y=-0.3735) is touched when the IK tip is at y~-0.49; aim there, not 12 cm through it.
        w_ra, w_rb, w_rc = _rec(0.440, 0.20, -0.455), _rec(0.440, 0.20, -0.435), _rec(0.440, 0.20)
        super().__init__(robot, nav_bus, {
            "StartCoffeeMachine": [
                {"id": "coffee_deep_l",  "stance": (0.350, -0.925, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.040, "want": 0.992, "wps": w_dl},
                {"id": "coffee_deep_m",  "stance": (0.400, -0.925, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.040, "want": 0.988, "wps": w_dm},
                {"id": "coffee_deep_r",  "stance": (0.520, -0.925, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.040, "want": 0.984, "wps": w_dr},
                {"id": "coffee_deep_xl", "stance": (0.330, -0.925, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.040, "want": 0.980, "wps": w_dxl},
                {"id": "coffee_rec_a",   "stance": (0.473, -0.935, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.060, "want": 0.960, "wps": w_ra},
                {"id": "coffee_rec_b",   "stance": (0.473, -0.935, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.060, "want": 0.994, "wps": w_rb},
                {"id": "coffee_rec_c",   "stance": (0.473, -0.935, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.060, "want": 0.996, "wps": w_rc},
                {"id": "coffee_shal_c",  "stance": (0.372, -0.930, HALF_PI), "pos_tol": 0.018, "yaw_tol": 0.040, "want": 0.976, "wps": w_sh},
            ],
        })
