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


# --- Single left-hinged wall cabinet cab_1 (OpenCabinet seed 642 target!): door x .25-.75, hinge (0.265,-0.40),
# handle bar (0.705,-0.437, z 1.46-1.70), joint range [-1.57,0], damping 2, no friction; success = norm >= 0.90.
# Geometry equals the double cabinet's LEFT door shifted by dx=-1.5 (handle 2.205 -> 0.705).
def _cab1_crack(sx=1.00, sy=-0.858, dx=-1.5):
    wps = hook_and_pull_wps(
        "left", sx, sy, 2.31 + dx, 2.13 + dx, -0.420, 1.70,
        (2.14 + dx, -0.68, 1.66), (1.96 + dx, -0.84, 1.62), (2.35 + dx, -0.80, 1.24),
        wy_in=-0.05, wy_hook=0.14, wy_p1=0.25, wy_p2=0.68,
    )
    # Probe notes: with z 1.70 the fingers (tops z~1.55) touch bar + lower standoff and the door moves ~0.14 rad mid-pull,
    # then is lost (final 0/4). With IK z 1.54 the fingers never get behind the bar (0/4). Needs a reach-aware redesign.
    for w in wps:
        if w["label"] in ("in", "pre_hi"):
            w["arm_kp_s"] = 8.5
    return wps


def _cab1_rhook(sx=0.62, sy=-0.858, x_c=0.670, y_in=-0.400, z_t=1.62, tw=2.1, gq=None, gkp=5.5, sk=0.03, skp=8.5, wys=-0.14, rel_y=0.012, ckp=6.5):
    """cab_1 crack with the RIGHT hand from under the handle (fingertips reach z 1.60 there, ABOVE the lower standoff at 1.494):
    wrist rolled so the palm faces +x with the index finger deepest, index slides along the door face just LEFT of the 2.4 cm bar,
    its distal joint curls round BEHIND the bar between the standoffs (a real hook), then pull along the handle arc past the detent."""
    ad = {"adapt_door": True, "adapt_door_cx": float(sx), "adapt_door_cy": float(sy)}
    gq = gq or {42: 1.5, 41: 0.4}
    c = {"side": "right", "height": 0.805, "early_advance": False, "wr_r_pref": tw, **ad}
    return [
        {"label": "lift1", "type": "joint", "side": "right", "q_arm": (0.28, -0.55, -1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2", "type": "joint", "side": "right", "q_arm": (-1.85, -0.55, -1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.60},
        {"label": "pre_hi", "target": (x_c - 0.035, -0.60, z_t), "wp": 0.14, "wy": 0.0, "com_fwd": 0.015, "dur": 0.90, "arm_kp_s": 8.5, **c},
        {"label": "in",     "target": (x_c - 0.035, y_in, z_t), "wp": 0.30, "wy": 0.0, "com_fwd": 0.056, "dur": 0.80, "arm_kp_s": 8.5, **c},
        # guarded seek: slide the index along the door face toward +x, softly, until the bar itself stops it (registers x despite stance scatter)
        {"label": "seek",   "target": (x_c + sk, y_in, z_t),       "wp": 0.30, "wy": wys, "com_fwd": 0.056, "dur": 0.70, "arm_kp_s": skp, **c},
        {"label": "curl",   "target": (x_c + sk, y_in - rel_y, z_t),  "wp": 0.30, "wy": wys, "com_fwd": 0.056, "dur": 0.45, "arm_kp_s": ckp, "grip_q": gq, "grip_kp": gkp, **c},
        # hand tracks the handle arc (hinge (0.265,-0.40), r 0.44): straight back first so the hooked finger is not dragged out sideways
        {"label": "pull1",  "rel": (0.0, -0.10, 0.0),    "wp": 0.22, "wy": wys, "com_fwd": 0.030, "dur": 0.55, "arm_kp_s": 8.0, "grip_q": gq, "grip_kp": gkp, **c},
        {"label": "pull2",  "rel": (-0.04, -0.11, 0.0),  "wp": 0.14, "wy": wys, "com_fwd": 0.010, "dur": 0.55, "arm_kp_s": 8.0, "grip_q": gq, "grip_kp": gkp, **c},
        {"label": "pull3",  "rel": (-0.05, -0.06, 0.0),  "wp": 0.10, "wy": wys, "com_fwd": 0.004, "dur": 0.50, "arm_kp_s": 8.0, "grip_q": gq, "grip_kp": gkp, **c},
        # release: un-curl, then slide the finger out from behind the bar the way it went in (along the opened door, toward its hinge)
        # BEFORE the arm drops - a finger left between the standoffs wedges and the contact solver flings the door (seen in sim).
        {"label": "open",   "rel": (0.0, 0.0, 0.0),      "wp": 0.10, "wy": wys, "com_fwd": 0.004, "dur": 0.35, "arm_kp_s": 4.0, **c},
        {"label": "slip",   "rel": (-0.045, 0.035, 0.0), "wp": 0.10, "wy": wys, "com_fwd": 0.004, "dur": 0.45, "arm_kp_s": 4.0, **c},
        {"label": "ret1",   "side": "right", "target": (0.75, -0.80, 1.24), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.65, "arm_kp_s": 3.5},
    ]

def _cab1_sweep(sx=0.67, sy=-0.880):
    """Left arm rises inside the cracked door near its free edge and sweeps the inner face toward -x (stance under the door)."""
    ad = {"adapt_door": True, "adapt_door_cx": float(sx), "adapt_door_cy": float(sy)}
    return [
        {"label": "lift1", "type": "joint", "side": "left", "q_arm": (0.28, 0.55, 1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2", "type": "joint", "side": "left", "q_arm": (-1.50, 0.55, 1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.55},
        # side entry through the opening at the free edge (the coffee machine top z=1.28 leaves no room to pass under the door)
        {"label": "s_pre", "side": "left", "target": (0.90, -0.64, 1.52), "height": 0.805, "wp": 0.12, "wy": -0.35, "com_fwd": 0.012, "dur": 0.65, "wr_r_pref": 0.0, **ad},
        {"label": "s_in",  "side": "left", "target": (0.86, -0.455, 1.52), "height": 0.805, "wp": 0.26, "wy": -0.40, "com_fwd": 0.034, "dur": 0.70, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, **ad},
        {"label": "s_sl",  "side": "left", "target": (0.66, -0.455, 1.52), "height": 0.805, "wp": 0.26, "wy": -0.25, "com_fwd": 0.034, "dur": 0.70, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, **ad},
        {"label": "push1", "side": "left", "target": (0.50, -0.66, 1.52), "height": 0.805, "wp": 0.16, "wy": 0.05, "com_fwd": 0.012, "dur": 0.85, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40, **ad},
        {"label": "push2", "side": "left", "target": (0.33, -0.78, 1.52), "height": 0.805, "wp": 0.10, "wy": 0.40, "com_fwd": 0.004, "dur": 0.95, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40, **ad},
        {"label": "push3", "side": "left", "target": (0.22, -0.74, 1.52), "height": 0.805, "wp": 0.08, "wy": 0.62, "com_fwd": 0.000, "dur": 1.00, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40, **ad},
        {"label": "hold",  "side": "left", "target": (0.22, -0.74, 1.52), "height": 0.805, "wp": 0.08, "wy": 0.62, "com_fwd": 0.000, "dur": 1.30, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40},
        {"label": "ret1",  "side": "left", "target": (0.45, -0.80, 1.24), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.65, "arm_kp_s": 3.5},
    ]


def _cab1_drag(sx=0.66, sy=-0.880):
    """UNLISTED (sim_stance 0/4, no door motion, 2 falls). One-stance opener: fingertip presses UP on the door's bottom edge at the free corner (x>=0.70 is clear of the coffee
    machine), friction-drags it open (hinge has damping only), then the same hand goes behind the door and sweeps it."""
    ad = {"adapt_door": True, "adapt_door_cx": float(sx), "adapt_door_cy": float(sy)}
    sweep = [w for w in _cab1_sweep(sx, sy) if w["label"] not in ("lift1", "lift2", "s_pre")]
    return [
        {"label": "lift1", "type": "joint", "side": "left", "q_arm": (0.28, 0.55, 1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2", "type": "joint", "side": "left", "q_arm": (-1.50, 0.55, 1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.55},
        {"label": "d_pre",   "side": "left", "target": (0.73, -0.60, 1.30),  "height": 0.805, "wp": 0.12, "wy": -0.10, "com_fwd": 0.012, "dur": 0.60, "wr_r_pref": 0.0, **ad},
        {"label": "d_under", "side": "left", "target": (0.73, -0.388, 1.30), "height": 0.805, "wp": 0.28, "wy": -0.10, "com_fwd": 0.040, "dur": 0.70, "early_advance": False, "wr_r_pref": 0.0, **ad},
        {"label": "d_up",    "side": "left", "target": (0.73, -0.388, 1.44), "height": 0.805, "wp": 0.28, "wy": -0.10, "com_fwd": 0.040, "dur": 0.60, "early_advance": False, "arm_kp_s": 6.0, "wr_r_pref": 0.0, **ad},
        {"label": "d_drag",  "side": "left", "target": (0.70, -0.66, 1.44),  "height": 0.805, "wp": 0.14, "wy": -0.05, "com_fwd": 0.012, "dur": 1.20, "early_advance": False, "arm_kp_s": 6.0, "wr_r_pref": 0.0, **ad},
        {"label": "d_out",   "side": "left", "target": (0.86, -0.60, 1.50),  "height": 0.805, "wp": 0.14, "wy": -0.30, "com_fwd": 0.012, "dur": 0.55, "wr_r_pref": 0.0, **ad},
    ] + sweep


def _cab1_hookpull(sx=0.78, sy=-0.865, z_h=1.54):
    """UNLISTED (sim_stance 0/4: body topples toward +x during pinch/pull1). Stand UNDER the handle (door swings overhead): hook behind the bar at a REACHABLE height (finger tops reach z~1.55;
    the legacy z=1.70 target saturated the IK so the pull dragged the body in instead of the door), pull along the door arc,
    then go round the free edge and push the inner face open."""
    wps = hook_and_pull_wps(
        "left", sx, sy, 0.81, 0.63, -0.420, z_h,
        (0.66, -0.60, z_h), (0.55, -0.74, z_h - 0.02), (0.80, -0.78, 1.30),
        wy_in=-0.05, wy_hook=0.14, wy_p1=0.20, wy_p2=0.45,
    )
    for w in wps:
        if w["label"] in ("in", "pre_hi"):
            w["arm_kp_s"] = 8.5
    ad = {"adapt_door": True, "adapt_door_cx": float(sx), "adapt_door_cy": float(sy)}
    fr = {"freeze_relax": True, "freeze_ok_ticks": 40}
    tail = [
        {"label": "g_out",  "side": "left", "target": (0.80, -0.70, z_h), "height": 0.805, "wp": 0.10, "wy": -0.10, "com_fwd": 0.008, "dur": 0.60, "wr_r_pref": 0.0, **ad},
        {"label": "g_fwd",  "side": "left", "target": (0.76, -0.50, z_h), "height": 0.805, "wp": 0.22, "wy": -0.10, "com_fwd": 0.028, "dur": 0.60, "early_advance": False, "wr_r_pref": 0.0, **ad},
        {"label": "g_in",   "side": "left", "target": (0.58, -0.50, z_h), "height": 0.805, "wp": 0.22, "wy": 0.05, "com_fwd": 0.028, "dur": 0.65, "early_advance": False, "arm_kp_s": 8.0, "wr_r_pref": 0.0, **ad},
        {"label": "push1",  "side": "left", "target": (0.44, -0.62, z_h), "height": 0.805, "wp": 0.14, "wy": 0.25, "com_fwd": 0.010, "dur": 0.80, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, **fr, **ad},
        {"label": "push2",  "side": "left", "target": (0.32, -0.72, z_h), "height": 0.805, "wp": 0.08, "wy": 0.50, "com_fwd": 0.002, "dur": 0.90, "early_advance": False, "arm_kp_s": 8.5, "wr_r_pref": 0.0, **fr, **ad},
        {"label": "hold",   "side": "left", "target": (0.30, -0.72, z_h), "height": 0.805, "wp": 0.08, "wy": 0.55, "com_fwd": 0.000, "dur": 1.30, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0, **fr},
    ]
    return wps[:-1] + tail + [wps[-1]]


class CabinetTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        super().__init__(robot, nav_bus, {
            # NOTE (sim_stance, seed 642 = live OpenCabinet): the target fixture is the SINGLE cabinet cab_1 at x=0.5, not the
            # double cabinet. cab1_sweep: 3/4 from a 0.8 rad crack, but re-closes the door from 0.4; cab1_crack / cab1_drag do
            # NOT move the door yet (unqualified candidates, low want). The legacy cab_* target the double cabinet at x=2.25.
            # r010: cab1_* now outrank the legacy double-cabinet strategies, which can never advance a cab_1 episode (seed 642).
            # r011 cab1_rhook (sim_stance seed 642, 24 stance offsets within +-2 cm / 0.03 rad, single pass): 4 hooks, each pulled the door
            # to -0.58..-0.60 by pull3 and past the detent (self-opens to -0.845, where cab1_sweep takes over); 0 solver blow-ups with
            # rel_y 0.012 / ckp 6.5 (the stiffer curl flung the door through its joint limit 2/2); 2 of 3 distinct hooked rows FELL
            # after the release; un-hooked passes never fell (min_up >= 0.93). A ~15 %/pass crack, NOT a qualified basin.
            # r012: x_c .660->.670, tw 1.3->2.1 (wrist rolled further so the index distal curls TOWARD the door, not out in front of the
            # bar: contact dumps showed a 5 mm / curl-plane lottery). 12 offsets: 3 clean standing cracks to -0.81 + 2 more past the detent.
            "OpenCabinet": [
                # r015: ids re-armed as *_w (wide yaw: micro_align's settle yaw scatters +-0.15 live, the Cartesian arm servo absorbs it; plus L0
                # step_catch at the handoff) - r012 ids were trust-folded to .125 (0/6 each): .993*.125 < balance_stand .25*.5, body idled.
                {"id": "cab1_rhook_w", "stance": (0.620, -0.858, HALF_PI),        "pos_tol": 0.030, "yaw_tol": 0.140, "want": 0.993, "wps": _cab1_rhook()},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab1_crack",   "stance": (1.000, -0.858, HALF_PI),        "pos_tol": 0.030, "yaw_tol": 0.050, "want": 0.9905, "wps": _cab1_crack()},
                {"id": "cab1_sweep_w", "stance": (0.670, -0.880, HALF_PI),        "pos_tol": 0.030, "yaw_tol": 0.100, "want": 0.991, "wps": _cab1_sweep()},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab_crack_r",  "stance": (2.580, -0.870, HALF_PI),        "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.990, "wps": _cab_crack_r(2.58, -0.870)},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab_sweep_r",  "stance": (2.580, -0.900, HALF_PI),        "pos_tol": 0.020, "yaw_tol": 0.040, "want": 0.985, "wps": _cab_sweep_r(2.58, -0.900)},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab_crack_l",  "stance": (2.500, -0.858, HALF_PI),        "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.980, "wps": _cab_crack_l(2.50, -0.858)},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab_crack_l2", "stance": (2.490, -0.858, HALF_PI + 0.02), "pos_tol": 0.018, "yaw_tol": 0.035, "want": 0.978, "wps": _cab_crack_l(2.49, -0.858)},
                # (unlisted while the episode fixture is cab_1, seed 642: cannot advance it, only burns cycles) {"id": "cab_sweep_l",  "stance": (1.560, -0.900, HALF_PI),        "pos_tol": 0.020, "yaw_tol": 0.040, "want": 0.975, "wps": _cab_sweep_l(1.56, -0.900)},
            ],
        })
