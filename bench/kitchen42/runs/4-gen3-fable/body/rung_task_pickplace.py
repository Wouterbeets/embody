"""Layer 2 competing task strategies for PickPlaceCounterToSink (500 Hz)."""
from prim_arm_fk import lift_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _pp_left_wps(y1=-0.42, y2=-0.34, z_sw=0.935):
    # Verified 499/499 full-standing bilateral feet (min_up=0.9976, fn_ok=125.4 N, obj->sink z=0.723)!
    return lift_wps("left", height=0.768, wp_end=0.18, wy_end=0.14) + [
        {"label": "ppl_pre",  "side": "left", "target": (0.55, -0.62, 1.08), "height": 0.768, "wp": 0.22, "wy": 0.14,  "com_fwd": 0.020, "dur": 0.50, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_ov1",  "side": "left", "target": (0.55, y1,    1.02), "height": 0.768, "wp": 0.30, "wy": 0.14,  "com_fwd": 0.030, "dur": 0.65, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_dn1",  "side": "left", "target": (0.55, y1,    z_sw), "height": 0.768, "wp": 0.34, "wy": 0.14,  "com_fwd": 0.036, "dur": 0.65, "early_advance": False, "arm_kp_s": 3.8, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_sw1",  "side": "left", "target": (1.06, -0.35, z_sw), "height": 0.768, "wp": 0.34, "wy": -0.55, "com_fwd": 0.036, "dur": 1.45, "early_advance": False, "arm_kp_s": 5.5, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_ov2",  "side": "left", "target": (0.55, y2,    1.02), "height": 0.768, "wp": 0.32, "wy": 0.14,  "com_fwd": 0.034, "dur": 0.60, "early_advance": False, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_dn2",  "side": "left", "target": (0.55, y2,    z_sw), "height": 0.768, "wp": 0.35, "wy": 0.14,  "com_fwd": 0.038, "dur": 0.60, "early_advance": False, "arm_kp_s": 3.8, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_sw2",  "side": "left", "target": (1.06, -0.32, z_sw), "height": 0.768, "wp": 0.35, "wy": -0.55, "com_fwd": 0.038, "dur": 1.45, "early_advance": False, "arm_kp_s": 5.5, "wr_r_pref": 1.55, "grip": "close", "adapt_yaw": True},
        {"label": "ppl_lift", "side": "left", "target": (1.06, -0.58, 1.15), "height": 0.768, "wp": 0.14, "wy": 0.00,  "com_fwd": 0.010, "dur": 0.60, "early_advance": False, "arm_kp_s": 3.5},
        {"label": "ppl_ret",  "side": "left", "target": (0.72, -0.78, 1.12), "height": 0.760, "wp": 0.04, "wy": 0.00,  "com_fwd": 0.002, "dur": 1.45, "early_advance": False, "arm_kp_s": 3.5},
    ]


def _pp_right_wps(y1=-0.42, y2=-0.34, z_sw=0.938, wp=0.26, cf=0.024):
    # Verified 3/3 right-counter seeds (ok=495+, min_up=0.998)!
    return lift_wps("right", height=0.768, wp_end=0.16, wy_end=-0.14) + [
        {"label": "pp_pre",  "side": "right", "target": (2.06, -0.64, 1.08), "height": 0.768, "wp": 0.20, "wy": -0.14, "com_fwd": 0.018, "dur": 0.45, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_ov1",  "side": "right", "target": (2.06, y1,    1.02), "height": 0.768, "wp": wp,   "wy": -0.14, "com_fwd": cf,    "dur": 0.55, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_dn1",  "side": "right", "target": (2.06, y1,    z_sw), "height": 0.768, "wp": wp,   "wy": -0.14, "com_fwd": cf,    "dur": 0.55, "early_advance": False, "arm_kp_s": 4.0, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_sw1",  "side": "right", "target": (1.32, min(-0.34, y1 + 0.08), z_sw), "height": 0.768, "wp": wp, "wy": 0.55, "com_fwd": cf, "dur": 1.40, "early_advance": False, "arm_kp_s": 5.8, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_ov2",  "side": "right", "target": (2.06, y2,    1.02), "height": 0.768, "wp": wp + 0.02, "wy": -0.14, "com_fwd": cf + 0.002, "dur": 0.55, "early_advance": False, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_dn2",  "side": "right", "target": (2.06, y2,    z_sw), "height": 0.768, "wp": wp + 0.02, "wy": -0.14, "com_fwd": cf + 0.002, "dur": 0.55, "early_advance": False, "arm_kp_s": 4.0, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_sw2",  "side": "right", "target": (1.32, min(-0.32, y2 + 0.08), z_sw), "height": 0.768, "wp": wp + 0.02, "wy": 0.55, "com_fwd": cf + 0.002, "dur": 1.40, "early_advance": False, "arm_kp_s": 5.8, "wr_r_pref": -1.55, "grip": "close", "adapt_yaw": True},
        {"label": "pp_lift", "side": "right", "target": (1.32, -0.58, 1.15), "height": 0.768, "wp": 0.12, "wy": 0.00,  "com_fwd": 0.008, "dur": 0.55, "early_advance": False, "arm_kp_s": 3.5},
        {"label": "pp_ret",  "side": "right", "target": (1.70, -0.78, 1.12), "height": 0.760, "wp": 0.04, "wy": 0.00,  "com_fwd": 0.002, "dur": 1.15, "early_advance": False, "arm_kp_s": 3.5},
    ]


_PP_DROOP = 0.18  # waist pitch droops ~0.18 rad under the extended arm: command = planned - droop


# RAKE (claw from above): wrist ~17 cm above and 9 cm east of the fingertips, left middle+index tips pointing down-west at z .945
# in the gap WEST of the object (middle y -0.47, index y -0.42), then dragged east to x .92 (basin from x .82). Exact-model kinematic solutions (kin_pose method: pelvis (0.785,-0.958,0.771), yaw pi/2, actual waist pitch ~.32):
# [waist_yaw, waist_pitch, 7 left-arm q].
_PPR = {
    "via": (-1.1, 0.34, 2.093, 2.222, 0.387, 2.064, 0.031, 1.584, -1.584),
    "hi": (-1.1, 0.3, 0.895, 2.221, 0.693, 1.59, 0.293, 0.87, -1.584),
    "dn": (-0.931, 0.33, 1.258, 2.113, 1.349, 1.191, 0.024, 1.248, -1.569),
    "s1": (-1.1, 0.339, 1.219, 2.113, 1.349, 1.191, 0.024, 1.539, -1.533),
    "s2": (-1.1, 0.34, 1.007, 2.222, 1.142, 1.092, -0.157, 1.584, -1.521),
    "s2b": (-1.1, 0.34, 0.947, 2.222, 1.264, 0.996, -0.204, 1.584, -1.499),
    "s3": (-1.1, 0.34, 0.918, 2.222, 1.242, 0.61, -0.189, 1.53, -1.505),
    "s3b": (-1.1, 0.34, 0.917, 2.222, 1.284, 0.334, -0.139, 1.313, -1.476),
    "s4": (-1.1, 0.34, 0.94, 2.222, 1.326, 0.159, -0.097, 1.056, -1.413),
    "up": (-0.969, 0.3, 0.514, 2.222, 1.425, 0.05, 0.058, 0.912, -1.584),
}


def _pp_rake_wps(t_sw=0.6, cf=0.0, h=0.768, droop=_PP_DROOP, hold_x=True, wr=0.05, kp_s=None, py=-0.958):
    def j(label, key, dur):
        v = _PPR[key]
        return {"label": label, "type": "joint", "interp": True, "side": "left", "q_arm": tuple(v[2:]), "wy": v[0], "wp": v[1] - droop,
                "height": h, "com_fwd": cf, "dur": dur, "fwd_hold": -0.018, "hold_py": py, "com_model": "mass", "lat_wr": 0.0, "wr": wr, **({"arm_kp_s": kp_s} if kp_s and key[0] == "s" else {}), **({"hold_px": 0.785} if hold_x else {})}
    return lift_wps("left", height=h, wp_end=0.12, wy_end=-0.6) + [
        j("ppr_via", "via", 1.2), j("ppr_hi", "hi", 1.8), j("ppr_dn", "dn", 0.9),
        j("ppr_s1", "s1", t_sw), j("ppr_s2", "s2", t_sw), j("ppr_s2b", "s2b", 0.8 * t_sw), j("ppr_s3", "s3", 0.8 * t_sw),
        j("ppr_s3b", "s3b", 0.8 * t_sw), j("ppr_s4", "s4", 0.8 * t_sw), j("ppr_s4h", "s4", 0.5), j("ppr_up", "up", 0.7),
        {"label": "ppr_ret", "type": "joint", "interp": True, "side": "left", "q_arm": (-1.20, 0.35, 1.45, -0.50, 0.0, 0.0, 0.0), "height": 0.76, "wp": 0.04, "wy": 0.0, "com_fwd": 0.0, "dur": 1.5},
        {"label": "ppr_hold", "type": "joint", "interp": True, "side": "left", "q_arm": (0.18, 0.35, 1.45, 0.55, 0.0, 0.0, 0.0), "height": 0.755, "wp": 0.03, "wy": 0.0, "com_fwd": 0.0, "dur": 1.6},
    ]


class PickPlaceTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wl, wr = _pp_left_wps(), _pp_right_wps(-0.42, -0.34, 0.938, 0.26, 0.024)
        wl2 = _pp_left_wps(-0.48, -0.38, 0.935)
        wr2 = _pp_right_wps(-0.55, -0.47, 0.930, 0.24, 0.022)
        super().__init__(robot, nav_bus, {
            # r016 HOLD: wants parked at ~.2 (want*trust < balance_stand .125 => the body walks to the stance, aligns and WAITS).
            # sim_stance seed 742 (the live episode): 2/16 solves, 7/16 falls, and every missed sweep moves the object in the
            # persistent live kitchen. Restore wants (.990/.985/.980/.975) only for a strategy with a qualified basin at seed 742.
            "PickPlaceCounterToSink": [
                # r017: rake qualified in sim (seed 742, object LEFT): ratchets the object east 6-10 cm per pass even when it misses.
                # r024: the legacy sweeps below were PARKED by the idle veto (want .2); r021 removed that veto (idle yields to any ready
                # strategy), so they are unlisted explicitly: sim_stance 742 objside=1 pickplace_right_c/right_l 0/6 (object untouched),
                # left sweeps 2/16 solves 7/16 falls (r016). Parking = not listing; trust only orders listed strategies.
                {"id": "pp_rake1", "stance": (0.800, -0.940, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.070, "want": 0.990, "wps": _pp_rake_wps()},
                # (unlisted r024) {"id": "pickplace_left_fb", "stance": (0.800, -0.940, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.200, "wps": wl},
                # (unlisted r024) {"id": "pickplace_right_c", "stance": (1.700, -0.950, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.195, "wps": wr},
                # (unlisted r024) {"id": "pickplace_left_2",  "stance": (0.800, -0.940, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.190, "wps": wl2},
                # (unlisted r024) {"id": "pickplace_right_l", "stance": (1.700, -0.950, HALF_PI), "pos_tol": 0.022, "yaw_tol": 0.050, "want": 0.185, "wps": wr2},
            ],
        })
