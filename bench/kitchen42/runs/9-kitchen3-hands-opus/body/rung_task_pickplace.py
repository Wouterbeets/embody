"""Layer 2 eye-guided PickPlaceCounterToSink in any kitchen: look for the sink and what lies beside it -> stand -> sweep it in.

All numbers are relative to what is perceived: x, y from the sink centre in the frame of the sink front (+y into the counter), z from the object.
A vertical palm with curled fingertips (10 cm cage) is lowered beyond the object, or into it when it is a bowl, and dragged to the sink centre.
"""
import math

from prim_arm_fk import lift_wps
from prim_frame import Frame
from prim_target import beside_sink, choose
from rung_task_base import TaskStrategyRung, task_note
from rung_task_fixture import LOOKS

TOL = (0.035, 0.10)            # wider (.05, .14) was worse on the bench: 16/20 with a fall vs 20/20
ROUND = 3                      # passes at one thing before the next one is tried
MOVED = 0.02                   # m, a percept this far from the planned one plans anew
# two strokes of the same primitive, tried in turn: big light bowls ride up on a quick high palm, small things slip under a slow pitched one.
# beside / near: stand this far to the sink side of the object, at most this near to the sink centre; twist: waist turn that carries the arm
STROKES = {"wide": dict(beside=0.28, near=0.30, twist=0.65, gap=0.07, z=-0.02, t_sw=2.8, pitch=0.35, kp=10.0),
           "quick": dict(beside=0.20, near=0.40, twist=0.45, gap=0.058, z=0.026, t_sw=1.8, pitch=0.10, kp=8.0)}
REACH = 0.045                  # fingertip beyond the object centre (it sits against the finger pads)
YIN = -0.09                    # the sweep ends at least this deep: the thumb pushes things off the front strip into the basin
END = -0.02                    # sweep end, at the sink centre: whatever hangs over the rim by its middle falls in
# posture over the counter from which the blade IK stays in its elbow-out branch (from the lift pose it runs into a local minimum)
READY = (-1.218, 0.358, 0.315, -0.226, -0.186, 1.529, 0.056)
CURL = {"left": {29: 0.0, 32: -0.25, 33: -0.55, 34: -0.25, 35: -0.55}, "right": {36: 0.0, 39: 0.25, 40: 0.55, 41: 0.25, 42: 0.55}}


def side_of(c):
    return ("left", 1.0) if c[0] < 0.0 else ("right", -1.0)


def stance_for(c, beside, near, **_):
    _, s = side_of(c)
    return (s * min(-near, max(-0.77, s * c[0] + beside)), c[1] - 0.52, 0.0)


def sweep_wps(c, beside, near, twist, gap, z, t_sw, pitch, kp, ki=5.0, lean=0.05, rwp=0.0, h=0.768, hold=-0.02, end=END):
    side, s = side_of(c)                         # s: sweep direction (+x from the left)
    end = s * min(end, s * stance_for(c, beside, near)[0] + 0.30)
    roll = 0.35 if c[1] < -0.23 else 0.20        # thumb down: a thing on the front rim is pushed in by the thumb
    body = {"side": side, "height": h, "com_fwd": 0.0, "com_model": "mass", "fwd_hold": hold, "lat_wr": 0.0, "grip_q": CURL[side], "grip_kp": 2.5,
            "freeze_ok_ticks": 10 ** 6, "arm_kp_s": kp, "arm_kd_s": 2.4}

    def w(label, aim, dur, wy, **kw):
        return {**body, "label": label, "type": "blade", "aim": aim, "dur": dur, "wy": wy, "wp": lean, "ki": ki, "pitch": pitch, "roll": s * roll, **kw}

    def joint(label, q, dur, **kw):
        q = [v * (s if k in (1, 2, 4, 6) else 1.0) for k, v in enumerate(q)]
        return {"label": label, "type": "joint", "interp": True, "side": side, "q_arm": q, "dur": dur, "wy": 0.0, "com_fwd": 0.0, "freeze_ok_ticks": 10 ** 6, **kw}

    ready = {**body, "wy": -s * 0.05}
    return lift_wps(side, height=0.768, wp_end=0.10, wy_end=0.0) + [
        joint("see_pre", READY, 0.9, **{**ready, "wp": rwp - 0.12}),
        w("see_over", lambda o: (o[0] - s * (gap + 0.012), o[1] + REACH, z + 0.10), 1.0, -s * 0.05, tol=0.03, track=True),
        w("see_down", lambda o: (o[0] - s * gap, o[1] + REACH, z), 0.7, -s * 0.05, tol=0.02),
        w("see_sweep", lambda o: (end, max(o[1] + REACH, YIN), z), t_sw, -s * twist, tol=0.04),
        w("see_lift", lambda o: (end, max(o[1], YIN) - 0.02, z + 0.14), 0.6, -s * (twist - 0.10)),
        joint("see_back", READY, 0.8, **{**ready, "wp": rwp}),
        joint("see_ret", (-1.20, 0.35, 1.45, -0.50, 0.0, 0.0, 0.0), 0.8, height=0.76, wp=0.04),
        joint("see_hold", (0.18, 0.35, 1.45, 0.55, 0.0, 0.0, 0.0), 1.2, height=0.755, wp=0.03),
    ]


class PickPlaceTaskRung(TaskStrategyRung):
    TASK = "PickPlaceCounterToSink"

    def __init__(self, robot, nav_bus):
        super().__init__(robot, nav_bus, {self.TASK: []})
        self.obj, self.look_k = None, 0
        self.last = None               # where the thing being worked on was when the last pass began (world x, y)
        self.passes = 0
        self.scanned = False           # one whole look around first: the nearest thing is known only when all are seen

    def on_new_task(self, tname, d):
        note = task_note()
        self.last, self.passes = note.get("obj"), int(note.get("passes", 0))
        self._search(0)

    def _search(self, k):
        """Nothing known (any more): look around from where the task began."""
        self.obj, self.look_k, self.frame, self.scanned = None, k, self.spawn, k > 0
        self.strategies_by_task[self.TASK] = [LOOKS[k % len(LOOKS)]]
        self.bus["goal_key"] = None

    def aim(self, state, d):
        hit = choose(self.TASK, "", self.spawn, d["tracks"])
        o = beside_sink(hit[1], d["tracks"], self.last, self.passes >= ROUND) if hit else None
        d["target_seen"] = o is not None and self.scanned
        if o is None or not self.scanned:
            return
        f = Frame(hit[1].x, hit[1].y, o[2], hit[1].yaw)
        new = f.out(o[0], o[1])
        if self.obj is None or math.dist(new, self.frame.out(*self.obj)) > MOVED:
            self.frame, self.obj = f, (o[0], o[1])
            self.strategies_by_task[self.TASK] = [{"id": f"pp_{n}_{side_of(o)[0]}", "stance": stance_for(o, **k), "pos_tol": TOL[0], "yaw_tol": TOL[1], "want": 0.99 - 0.01 * i,
                                                   "wps": sweep_wps(o, **k)} for i, (n, k) in enumerate(STROKES.items())]
            self.bus["goal_key"] = None

    def attach_derived(self, state, d, loop=None):
        super().attach_derived(state, d, loop)
        if self.cur_task != self.TASK or (state.get("task") or {}).get("name") != self.TASK:
            return
        looking = (self.active_strat or {}).get("look")
        if looking:
            d["target_seen"] = self.servo.done
        elif self.active_id is not None and self.obj is not None and self.servo.wp_idx < len(self.servo.waypoints) and self.servo.waypoints[self.servo.wp_idx].get("track"):
            o = beside_sink(self.frame, d["tracks"], self.frame.out(*self.obj))      # the hand is still above: aim at where the thing lies now
            if o is not None and MOVED < math.dist(o[:2], self.obj) < 0.12:
                self.obj = (o[0], o[1])
        if self.obj is not None:
            d["cube"], d["cube_age"], d["cube_n"] = self.obj, 0, 9               # in self.frame, like everything the servo reads

    def on_result(self, res, q_cmd):
        rid = res.get("id")
        mine = rid and rid == self.active_id
        super().on_result(res, q_cmd)
        if mine and rid != "look" and self.obj is not None:
            here = list(self.frame.out(*self.obj))
            same = self.last is not None and math.dist(here, self.last) < 0.36
            self.last, self.passes = here, (self.passes if same else 0) + 1
            task_note(obj=self.last, passes=self.passes)
        if rid == "look" and self.obj is None:
            self._search(self.look_k + 1)
        elif mine and rid != "look" and not res.get("kept"):
            self.bus["eye_forget"] = True      # it has moved, or was missed: look again
            self._search(0)
