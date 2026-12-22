"""Layer 2 eye-guided PickPlaceCounterToSink (500 Hz): look -> walk to the cube -> act, from any place the cube can be.

prim_eye gives the cube in world xy (worktop or floor); stance, side and every hand target follow from it.
Worktop: a vertical palm with curled fingertips (10 cm cage) is lowered beyond the cube and dragged towards and into the basin.
Floor: too close to the furniture -> one finger drags it out; else both hands clamp it, stand up, and put it on the worktop next to the sink.
"""
import math

from prim_arm_fk import lift_wps
from prim_clamp import CLAMP, DRAG, DRAG_DX, NUDGE, NUDGE_DX, SHOVE, WALL, WALL_YAW, FloorClamp
from prim_eye import BASIN
from prim_spec import HALF_PI
from rung_task_base import TaskStrategyRung

TOL = (0.035, 0.10)            # wider (.05, .14) was worse on the bench: 16/20 with a fall vs 20/20
# look-outs: the first sees both counter sides, the crossed ones see the sink rim obliquely (square-on the cube melts into the steel edge)
# then the floor: the left wall, behind to the left, behind to the right, along the counter to the right
LOOKS = ((1.27, -1.10, HALF_PI), (0.90, -1.10, 1.87), (0.70, -1.50, 2.6), (1.10, -1.50, -2.5), (1.70, -1.50, -0.8), (1.60, -1.10, 1.27))
FRESH, LOST, DWELL = 250, 1500, 1100  # ticks: a sighting this recent may aim; unseen this long is lost; stare per look-out
FELL = 0.62                    # the floor squat leans to upright .76 on purpose
SCANS, REST = 1, 3000  # after this many empty rounds stand still for a minute (the cube may be off the counter) before looking again
DRAG_Y = -0.785                # a floor cube beyond this (under the drawer fronts) is dragged out first
WALL_X = 0.30                  # left of this both arms do not fit between the wall and the cube
FRONT_Y, HIDE_X = -0.62, 0.53  # drawer fronts; where a floor cube can hide when none was seen yet (an open bottom drawer covers it)
HANDLE = (0.40, 0.595, -0.72)  # x range and depth of a cube under the bar of the low drawer: a hand coming down there hooks the bar
GAP_X, PUSH_YAW, FAR_Y, DEEP_Y = 0.085, 2.2, -1.00, -1.20
SHOVES = (0.70, 0.57)         # stance distances that push a hooked drawer first to ~9 cm, then shut
REACH = 0.045                  # fingertip beyond the cube centre (cube sits against the finger pads)
YIN = -0.39                    # the sweep ends at least this deep: the thumb pushes a cube off the front strip into the basin
# posture over the counter from which the blade IK stays in its elbow-out branch (from the lift pose it runs into a local minimum)
READY = (-1.218, 0.358, 0.315, -0.226, -0.186, 1.529, 0.056)
CURL = {"left": {29: 0.0, 32: -0.25, 33: -0.55, 34: -0.25, 35: -0.55}, "right": {36: 0.0, 39: 0.25, 40: 0.55, 41: 0.25, 42: 0.55}}


def cube_side(x):
    return "left" if x < 0.5 * (BASIN[0] + BASIN[1]) else "right"


def stance_for(c):
    if cube_side(c[0]) == "left":
        return (min(0.79, max(0.48, c[0] + 0.20)), min(-0.92, max(-1.00, c[1] - 0.51)), HALF_PI)
    return (max(1.68, min(2.05, c[0] - 0.20)), min(-0.90, max(-1.00, c[1] - 0.57)), HALF_PI)


def sweep_wps(c, gap=0.058, z=0.960, over=0.12, t_sw=1.5, ki=5.0, kp=8.0, pitch=0.1, dl=0.0, rwp=0.0, h=0.768, hold=-0.02, roll=None, yin=YIN):
    side = cube_side(c[0])
    s = 1.0 if side == "left" else -1.0          # sweep direction (+x for the left counter)
    lip = BASIN[0] if side == "left" else BASIN[1]
    end = lip + s * over
    if side == "left":                           # a cube far from the sink comes closer pass by pass
        end = min(end, stance_for(c)[0] + 0.15)
    if roll is None:                             # thumb down: a cube on the front rim is pushed in by the thumb
        roll = 0.35 if c[1] < -0.53 else 0.20
    lean = (0.05 if side == "left" else 0.15) + dl

    def w(label, aim, dur, wy, wp=lean, **kw):
        return {"label": label, "type": "blade", "side": side, "aim": aim, "dur": dur, "wy": wy, "wp": wp, "height": h, "com_fwd": 0.0, "com_model": "mass",
                "fwd_hold": hold, "lat_wr": 0.0, "grip_q": CURL[side], "grip_kp": 2.5, "freeze_ok_ticks": 10**6, "arm_kp_s": kp, "arm_kd_s": 2.4, "ki": ki, "pitch": pitch, "roll": s * roll, **kw}

    def ready(label, dur, lean=0.0):
        q = tuple(v * (s if k in (1, 2, 4, 6) else 1.0) for k, v in enumerate(READY))
        return {"label": label, "type": "joint", "interp": True, "side": side, "q_arm": q, "dur": dur, "wy": -s * 0.05, "wp": rwp + lean, "height": h, "com_fwd": 0.0, "com_model": "mass",
                "fwd_hold": hold, "lat_wr": 0.0, "grip_q": CURL[side], "grip_kp": 2.5, "freeze_ok_ticks": 10**6, "arm_kp_s": kp, "arm_kd_s": 2.4}

    return lift_wps(side, height=0.768, wp_end=0.10, wy_end=0.0) + [
        ready("see_pre", 0.9, -0.12),
        w("see_over", lambda c: (c[0] - s * (gap + 0.012), c[1] + REACH, 1.06), 1.0, -s * 0.05, track=True, tol=0.03),
        w("see_down", lambda c: (c[0] - s * gap, c[1] + REACH, z), 0.7, -s * 0.05, tol=0.02),
        w("see_sweep", lambda c: (end, max(c[1] + REACH, yin), z), t_sw, -s * 0.45, tol=0.04),
        w("see_lift", lambda c: (end, max(c[1], yin) - 0.02, 1.10), 0.6, -s * 0.35),
        ready("see_back", 0.8),
        {"label": "see_ret", "type": "joint", "interp": True, "side": side, "q_arm": (-1.20, s * 0.35, s * 1.45, -0.50, 0.0, 0.0, 0.0), "height": 0.76, "wp": 0.04, "wy": 0.0, "com_fwd": 0.0, "dur": 0.8, "freeze_ok_ticks": 10**6},
        {"label": "see_hold", "type": "joint", "interp": True, "side": side, "q_arm": (0.18, s * 0.35, s * 1.45, 0.55, 0.0, 0.0, 0.0), "height": 0.755, "wp": 0.03, "wy": 0.0, "com_fwd": 0.0, "dur": 1.2, "freeze_ok_ticks": 10**6},
    ]


def turned(f, reach, right, yaw):
    """Stance `reach` behind and `right` beside a point for a heading: with NUDGE the heading picks the push direction (sin yaw, -cos yaw)."""
    return (f[0] - reach * math.cos(yaw) + right * math.sin(yaw), f[1] - reach * math.sin(yaw) - right * math.cos(yaw), yaw)


def floor_pose(f):
    """What to do with a cube on the floor at f: (pose, stance)."""
    if f[1] < DEEP_Y:                    # far from the counter: face the left wall and push it back along +y (works right against the wall too)
        return dict(NUDGE), turned(f, NUDGE["reach"], NUDGE_DX, math.pi)
    if f[0] < GAP_X:                     # against the left wall no finger fits beside it: hook it out from the far side
        return dict(WALL), turned(f, WALL["reach"], DRAG_DX, WALL_YAW)
    if f[0] < WALL_X:                    # both arms do not fit yet: push it right and towards the counter
        return dict(NUDGE), turned(f, NUDGE["reach"], NUDGE_DX, PUSH_YAW)
    if f[1] < FAR_Y:                     # too far out to be lifted over the counter: push it back in
        return dict(NUDGE), turned(f, NUDGE["reach"], NUDGE_DX, 2.6)
    if HANDLE[0] < f[0] < HANDLE[1] and f[1] > HANDLE[2]:
        return dict(NUDGE), (f[0] + NUDGE_DX, f[1] - NUDGE["reach"], HALF_PI)
    if f[1] > DRAG_Y:
        return dict(DRAG), (f[0] + DRAG_DX, f[1] - DRAG["reach"], HALF_PI)
    px = min(0.20, max(-0.20, min(BASIN[1] - 0.12, max(BASIN[0] + 0.12, f[0])) - f[0]))      # carried towards the basin by a waist turn
    near = dict(b0=-0.2, b1=0.4, pb=-0.84, rise=3.2) if f[1] > -0.82 else {}      # hands come back at once or the drawer handles catch them
    return dict(CLAMP, place=1, px=px, yw=2.0 * px, py=-0.50 if BASIN[0] < f[0] + px < BASIN[1] else -0.55, **near), (f[0], f[1] - CLAMP["reach"], HALF_PI)


class PickPlaceTaskRung(TaskStrategyRung):
    TASK = "PickPlaceCounterToSink"

    def __init__(self, robot, nav_bus):
        self.looks = [{"id": "pp_look", "stance": p, "pos_tol": 0.12, "yaw_tol": 0.20, "want": 0.90, "wps": lift_wps("left")} for p in LOOKS]
        super().__init__(robot, nav_bus, {self.TASK: [self.looks[0]]})
        self.views = self.rest = 0
        self.pend = False
        self.fp, self.fp_xy, self.fp_on, self.fp_ok = None, None, False, False
        self.job, self.shoves, self.hide_x, self.swept = None, [], HIDE_X, False
        self._search(0)

    def _search(self, k, first=None):
        self.looks[0]["stance"] = first or LOOKS[0]
        self.seen, self.k, self.dwell, self.pend = None, k % len(LOOKS), 0, False
        self.strategies_by_task[self.TASK] = [self.looks[self.k]]
        self.bus["goal_key"] = None

    def attach_derived(self, state, d, loop=None):
        self.cube_age = d.get("cube_age", 10**9)
        if self.fp_on:                  # down at the floor: the standing checks of the base class do not apply
            self.ticks += 1
            d["prep_ok"], d["task_fell"] = self.fp_ok, d["upright"] < FELL
            return
        if (state.get("task") or {}).get("name") != self.TASK:
            if self.seen is not None or self.k or self.views:
                self.views = self.rest = 0
                self.shoves, self.swept = [], False
                self._search(0)         # next lap: the cube is somewhere else
        elif self.active_strat is None:
            self._aim(d)
        super().attach_derived(state, d, loop)

    def _go_floor(self, xy, job):
        self.fp_xy, self.job, self.seen, self.rest, self.pend = xy, job, None, 0, False
        self.floor = {"id": "pp_floor", "stance": job[1], "pos_tol": 0.025 if job[0].get("place") else 0.035, "yaw_tol": 0.06 if job[0].get("place") else 0.09, "want": 0.99, "wps": lift_wps("left")}
        self.strategies_by_task[self.TASK], self.bus["goal_key"] = [self.floor], None

    def _aim(self, d):
        """The strategy list follows the eye: no cube -> go look, view by view; cube in sight -> stance and sweep built around it."""
        c, f = d.get("cube"), d.get("floor_cube")
        if self.shoves:                 # a drawer was pulled open (or hides the cube): push it shut before anything else down there
            xy = (self.hide_x, FRONT_Y)
            if self.fp_xy != xy or self.strategies_by_task[self.TASK][:1] != [self.floor]:
                self._go_floor(xy, (dict(SHOVE), (xy[0], FRONT_Y - self.shoves[0], HALF_PI)))
            return
        if f is not None and (c is None or d["cube_n"] < 3 or self.cube_age > FRESH):
            if self.fp_xy is None or math.dist(f, self.fp_xy) > 0.012 or self.strategies_by_task[self.TASK][:1] != [self.floor]:
                self.swept = False
                self._go_floor(f, floor_pose(f))
            return
        if c is None or d["cube_n"] < 3 or self.cube_age > FRESH:
            if self.rest > 0:
                self.rest -= 1
                self.bus["goal"] = self.bus["goal_key"] = None
                if self.rest == 0:
                    self._search(0)
                return
            if self.pend:               # rest only from planted feet: dropping the goal mid-stride costs a capture step
                if self.bus.get("aligned"):
                    self.pend, self.rest = False, REST
                    self.strategies_by_task[self.TASK] = []
                return
            lx, ly, _ = self.looks[self.k]["stance"]
            if self.seen is None and math.hypot(d["px"] - lx, d["py"] - ly) < 0.20:
                self.dwell += 1         # near is enough: "aligned" only flickers while nothing takes the stance over
                if self.dwell > DWELL:
                    self.views += 1
                    self._search(self.k + 1)
                    if self.views % (SCANS * len(LOOKS)) == 0:
                        self.pend = self.swept
                        if not self.swept:      # nowhere to be seen: it lies under something that stands open
                            self.swept, self.shoves = True, list(SHOVES)
            return
        if self.seen is None or math.dist(c, self.seen) > 0.015:
            self.seen, self.views, self.rest, self.pend = (c[0], c[1]), 0, 0, False
            sid = f"pp_see_{cube_side(c[0])}"
            self.strategies_by_task[self.TASK] = [{"id": sid, "stance": stance_for(c), "pos_tol": TOL[0], "yaw_tol": TOL[1], "want": 0.99, "wps": sweep_wps(c)}]
            self.bus["goal_key"] = None

    def on_handoff(self, active_id, q_cmd, state):
        if active_id == "pp_floor" or self.fp_on:
            self.fp_on = active_id == "pp_floor" and self.fp_xy is not None
            if not self.fp_on:
                self.bus["goal_key"] = None
            return
        super().on_handoff(active_id, q_cmd, state)

    def on_result(self, res, q_cmd):
        if res.get("id") == "pp_floor":
            x, y = self.fp_xy or LOOKS[1][:2]
            self.fp_on = self.fp_ok = False
            self.fp_xy = None
            if self.job[0].get("shove"):
                self.shoves = self.shoves[1:]
            elif not res.get("kept"):          # fell down there: an open drawer in the way is the usual reason
                self.shoves = list(SHOVES)
            else:
                self.hide_x = x + (DRAG_DX if self.job[0].get("drag") else 0.0)
            self.bus["eye_forget"] = True      # it has moved: step back and look at floor and worktop again
            sx, sy, yaw = self.job[1]
            if abs(yaw - HALF_PI) > 0.2:       # back off the way it came: turning or walking around here kicks the cube
                self._search(0, (sx - 0.30 * math.cos(yaw), sy - 0.30 * math.sin(yaw), yaw))
            else:
                self._search(0, (max(0.45, x + 0.05), y - 0.72 if y > -0.95 else y - 0.65, HALF_PI))
            return
        missed = res.get("id") and res["id"] == self.active_id and not res.get("kept")
        super().on_result(res, q_cmd)
        if missed and self.cube_age > LOST:
            self._search(0)             # swept, not credited and out of sight: look for it again

    def propose(self, state, q_cmd):
        d, L = state["derived"], self.strategies_by_task[self.TASK]
        if self.fp_on or (L and L[0]["id"] == "pp_floor" and self.fp_xy is not None and (state.get("task") or {}).get("name") == self.TASK and self.bus.get("aligned") and d["z"] > 0.70 and d["upright"] > 0.95):
            if not self.fp_on:
                self.fp, self.fp_ok = FloorClamp(self.robot, self.job[0]), False
            q, kp, kd = self.fp.step(state, q_cmd, self.fp_xy)
            self.fp_ok = self.fp.done and d["upright"] > 0.90
            return {"pp_floor": {"act": {"q": q, "kp": kp, "kd": kd}, "expect": {"derived.prep_ok": True}, "within": int(self.fp.t_end * 500) + 150, "maintain": False, "want": 0.99,
                                 "channel": "rung", "owns": ("body",), "skill": self.TASK, "attempt_id": f"pp_floor:{self.pass_seq}", "task_strategy": True, "fail": {"derived.task_fell": True}}}
        out = super().propose(state, q_cmd)
        out.pop("pp_look", None)  # standing at the look-out: keep looking, no arm motion
        return out
