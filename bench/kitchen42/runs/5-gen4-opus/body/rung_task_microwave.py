"""Layer 2 competing task strategies for OpenMicrowave & TurnOnMicrowave (500 Hz).

OpenMicrowave uses a verified two-stage open-oven-bypass:
- Stage A (x=3.71..3.72, y=-0.88, RIGHT of any open oven door x=2.75..3.51): left arm hooks
  handle (3.344,-0.478,1.614) and opens door to ~ -1.02 rad (min_up=0.985, 0 falls).
- Stage B (x=2.54..2.56, y=-0.91, LEFT of any open oven door): right arm passes under door
  at z=1.24, rises inside at z=1.56, and sweeps door to -1.57 rad (500/500 ticks, min_up=0.986).
"""
from prim_arm_fk import lift_wps
from prim_manip import press_button_wps
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung


def _mw_hook_wps(x_in=3.44, x_hook=3.26, y_in=-0.454, fwd_abort=None, soft=None, slow=1.0, back=False):
    # 5/5 verified side-hook into vertical handle slot (x=3.344, y=-0.478) + under-door follow-up + clean retract
    wps = _mw_hook_wps_raw(x_in, x_hook, y_in)
    wps[-1]["abort_to"] = True
    if back:
        # rock back off the toes before handing over to the walker: torso back, hooking arm swung back, CoM target behind.
        wps += [
            {"label": "back1", "type": "joint", "side": "left", "q_arm": (0.95, 0.30, 0.0, 0.70, 0.0, 0.0, 0.0), "height": 0.765, "wp": -0.20, "wy": 0.0, "com_fwd": -0.030, "dur": 1.30},
            {"label": "back2", "type": "joint", "side": "left", "q_arm": (0.25, 0.22, 0.0, 0.60, 0.0, 0.0, 0.0), "height": 0.752, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.90},
        ]
    if fwd_abort is not None:
        # drag guard: a pinned hand pulls the BODY onto the counter (pelvis +0.17 m fwd, heels up) -> slump + fall after
        # the hook (live 2/2 at ticks 1284k/1374k). Past fwd_abort metres of forward pelvis travel: release and retract.
        for w in wps[5:12]:
            w["fwd_abort"] = float(fwd_abort)
    if soft is not None:
        # gentle pull: the door needs ~2 N at the handle (frictionloss 1 N.m, damping 1); stiff pulls (kp_s 9-10.5) put
        # 160-190 N finger force on the door and tip the body forward over its toes (sim contact trace, visit 2).
        for w in wps:
            if w["label"] in ("hook_l", "pinch", "pull1", "pull2", "sw1"):
                w["arm_kp_s"] = float(soft)
            if w["label"] in ("pull1", "pull2"):
                w["dur"] = w["dur"] * float(slow)
    return wps


def _mw_hook_wps_raw(x_in, x_hook, y_in):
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
        {"label": "push2", "side": "right", "target": (2.64, -0.94, 1.56), "height": 0.805, "wp": 0.06, "wy": 0.35, "com_fwd": 0.000, "dur": 0.95, "early_advance": False, "arm_kp_s": 11.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40},
        {"label": "push3", "side": "right", "target": (2.38, -0.88, 1.56), "height": 0.805, "wp": 0.04, "wy": 0.85, "com_fwd": 0.000, "dur": 1.10, "early_advance": False, "arm_kp_s": 11.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40},
        {"label": "ret1",  "side": "right", "target": (2.65, -0.80, 1.22), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.70, "arm_kp_s": 3.5},
    ]


def _mw_finish_left_wps(x_up=3.10, y_up=-0.74):
    """Finisher for a door already >= ~0.8 rad open, from a stance well LEFT of an open oven door (x<=2.50): short
    under-door pass, rise just east of the door slab, pull it west to 1.57. No deep reach toward x=3.14 (that reach from
    x<=2.52 fell onto the oven door 3/4)."""
    return [
        {"label": "lift1", "type": "joint", "side": "right", "q_arm": (0.28, -0.55, -1.45, 0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.0, "wy": 0.0, "com_fwd": 0.0, "dur": 0.45},
        {"label": "lift2", "type": "joint", "side": "right", "q_arm": (-1.50, -0.55, -1.20, -0.25, 0.0, 0.0, 0.0), "height": 0.805, "wp": 0.02, "wy": 0.0, "com_fwd": 0.0, "dur": 0.55},
        {"label": "u_pre", "side": "right", "target": (2.94, -0.98, 1.22), "height": 0.805, "wp": 0.06, "wy": -0.30, "com_fwd": 0.005, "dur": 0.60, "wr_r_pref": 0.0},
        {"label": "u_in1", "side": "right", "target": (x_up, y_up - 0.04, 1.22), "height": 0.805, "wp": 0.12, "wy": -0.55, "com_fwd": 0.012, "dur": 0.75, "early_advance": False, "wr_r_pref": 0.0},
        {"label": "u_up1", "side": "right", "target": (x_up, y_up, 1.56), "height": 0.805, "wp": 0.12, "wy": -0.55, "com_fwd": 0.012, "dur": 0.75, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0},
        {"label": "push1", "side": "right", "target": (2.90, -0.90, 1.56), "height": 0.805, "wp": 0.08, "wy": -0.15, "com_fwd": 0.005, "dur": 0.90, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0},
        {"label": "push2", "side": "right", "target": (2.68, -1.02, 1.56), "height": 0.805, "wp": 0.04, "wy": 0.30, "com_fwd": 0.000, "dur": 1.10, "early_advance": False, "arm_kp_s": 7.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40},
        {"label": "hold",  "side": "right", "target": (2.66, -1.02, 1.56), "height": 0.805, "wp": 0.04, "wy": 0.30, "com_fwd": 0.000, "dur": 1.20, "early_advance": False, "arm_kp_s": 5.0, "wr_r_pref": 0.0, "freeze_relax": True, "freeze_ok_ticks": 40},
        {"label": "ret1",  "side": "right", "target": (2.62, -0.80, 1.22), "height": 0.760, "wp": 0.04, "wy": 0.00, "com_fwd": 0.000, "dur": 0.70, "arm_kp_s": 3.5},
    ]


def _turn_on_mw_wps(bx=3.402, by=-0.4462, bz=1.4640):
    # Verified 6/7-7/7 bilateral standing (fn_ok=132-152 N, up=0.994+), clear of stop_button at x=3.473!
    return press_button_wps(
        "right", bx, by, bz, height=0.790, wy=0.14, wp=0.22, com_fwd=0.022,
        kp_press=6.5, z_comp=0.008, wipe_dz=0.032, push_dy=0.022, ret_z=1.32,
    )


class MicrowaveTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        wh1, wh2 = _mw_hook_wps(3.45, 3.22, -0.445), _mw_hook_wps(3.45, 3.22, -0.445)
        wb1, wb2 = _mw_stage_b_wps(True), _mw_stage_b_wps(False)
        mw_btn = _turn_on_mw_wps()
        super().__init__(robot, nav_bus, {
            # sim_stance (seed 442): stage B at x=2.67 opens fully from >=0.5 rad 8/8 clean, from 0.12-0.3 ~50%, and cracks a
            # CLOSED door to 0.14-0.24 itself, so B,B' run first and the reach-limited hook (crack 0.06-0.66) is the fallback.
            # mw_btn: dx=+0.03 fell 2/2, dx<=0 solved 2/2 -> mw_btn_left (3.388) first.
            # LIVE TRAP (r005, ticks 892k-953k): flailing/hook attempts leave the OVEN door (x>=2.75, out to y~-1.2) and the
            # dishwasher door (x<=2.40) open; walking north at x=2.67 then trips on the oven door (3 falls). mw_stageB_mid
            # therefore stands in the 35 cm gap at x=2.56: DRIFTED-kitchen sim_stance (oven 1.57, dishwasher 0.6 preset) at
            # x 2.55-2.57, dy +-0.02, dyaw +-0.03: 8/8 clean from 0.66 and 0.4 rad (up .93-.96); x=2.52 was 0/4 (3 falls);
            # mw_stageB_far keeps the better x=2.67 stance (8/8 from >=0.5 rad) for kitchens whose oven door is closed.
            # Order hook -> B: in the drifted kitchen B needs a >=0.4 rad crack (from 0.2: 1/4, closed: 0/4, >=0.4: 8/8).
            "OpenMicrowave": [
                # Visit 8 (sim_stance v8tolB/v8tolH, oven open): the B basin is ASYMMETRIC: dx +0.03/+0.05, dyaw +-0.10, dy +0.03 all
                # clean 500-tick solves from 0.5 rad; dx -0.02 and dy -0.03 fall. Live micro_align needed 60-130 s per latch at the
                # old (2.560,-0.880) tol .020/.045, so the stance is centred in the measured basin with a tolerance it can hit.
                # Hook from a closed door: 8/8 offsets (+-0.03 m, +-0.08 rad) crack 0.06-1.04 rad without a fall -> tol .030/.070.
                {"id": "mw_hook_r1",    "stance": (3.710, -0.915, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.070, "want": 0.996, "wps": wh1},
                {"id": "mw_stageB_mid", "stance": (2.585, -0.875, HALF_PI), "pos_tol": 0.025, "yaw_tol": 0.080, "want": 0.994, "wps": wb1},
                # mw_finish_left2 (visit 2, drifted-kitchen sim_stance, oven door open): door preset -0.8/-1.0 rad -> 5/6 clean 500-tick
                # solves (up .90-.98) at dx 0..+0.03; dx=-0.03 fell 2/2 (hence stance 2.515); preset -0.6: safe miss, no fall.
                # Lowest want: only tried once hook/B trust has decayed (door then usually >=0.8 from repeated hooks).
                {"id": "mw_finish_left2", "stance": (2.515, -0.880, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.050, "want": 0.970, "wps": _mw_finish_left_wps(3.15, -0.68)},
                {"id": "mw_hook_r2",    "stance": (3.710, -0.915, HALF_PI), "pos_tol": 0.030, "yaw_tol": 0.070, "want": 0.980, "wps": wh2},
                # mw_stageB_far (2.670,-0.880) tol .030/.050 with wb1 is the 8/8 stance for a FRESH kitchen (oven closed) but is
                # unreachable once the oven door is open (3 live falls), so it stays unlisted until door state is perceived.
            ],
            "TurnOnMicrowave": [
                {"id": "mw_btn_center", "stance": (3.400, -0.925, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.042, "want": 0.990, "wps": mw_btn},
                {"id": "mw_btn_left",   "stance": (3.392, -0.935, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.042, "want": 0.993, "wps": mw_btn},
                {"id": "mw_btn_right",  "stance": (3.412, -0.925, HALF_PI), "pos_tol": 0.020, "yaw_tol": 0.042, "want": 0.980, "wps": mw_btn},
            ],
        })
