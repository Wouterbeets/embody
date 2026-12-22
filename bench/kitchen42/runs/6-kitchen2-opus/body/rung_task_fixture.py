"""Layer 2 the ONE rung for every fixture task (drawers, faucet, coffee machine, microwave, cabinets) in any kitchen.

skills.json holds competing strategies per kind of fixture in fixture-relative coordinates; prim_target picks fixture and kind from the
cortex tracks. Until a target is known the strategy list is a search: stand where the task began, look up / down / sideways, turn, repeat.
"""
import json
import math
from pathlib import Path

from prim_frame import Frame, mirror_strategy, shifted
from prim_target import FrontRange, choose
from rung_task_base import TaskStrategyRung, task_note

TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet")
RELOOK = {"OpenMicrowave": 8, "OpenCabinet": 40}      # a pass may move the handle itself (or a hand mimic it): keep the frame of the first pass, look afresh after so many misses (else 3)
KEEP, NEAR, SETTLE = 0.015, 0.30, 0.04    # the walk goal follows the percept in steps of KEEP, within NEAR of the stance only when off by SETTLE


def gaze_wps(hold=0.75):
    """Waist scan: up and down, centre, left, right. The head camera looks down, so overhead fixtures need the torso leaned back."""
    out = []
    for k, (wp, wy) in enumerate(((-0.42, 0.0), (-0.40, 0.55), (-0.40, -0.55), (0.10, -0.45), (0.10, 0.45), (0.10, 0.0))):
        out.append({"label": "gaze", "type": "joint", "side": "right", "q_arm": [0.35, -0.22, 0.0, 0.9, 0.0, 0.0, 0.0], "height": 0.755, "wp": wp, "wy": wy, "com_fwd": 0.0, "dur": 2.4 * hold if k == 0 else hold})      # an overhead front is in view only while fully leaned back: ~7 frames a second
    return out


# stances in the frame of the place where the task began (+y towards the fixture)
LOOKS = [{"id": "look", "look": True, "stance": s, "pos_tol": 0.14, "yaw_tol": 0.16, "want": 0.90, "wps": gaze_wps()}
         for s in ((0.0, 0.0, 0.0), (0.0, -0.15, 0.6), (0.0, -0.15, -0.6), (0.35, 0.0, 0.0), (-0.35, 0.0, 0.0))]


# The head camera points 48 deg down: an overhead handle is seen only from ~1 m with the torso leaned back, never at the stance. Two views from
# the left and the right triangulate its depth (the net alone errs ~5 cm); after every pass one centred view tells which leaves are still shut.
def _view(i, x, y, yaw):
    return {"id": "look_" + i, "look": True, "stance": (x, y, yaw), "pos_tol": 0.10, "yaw_tol": 0.12, "want": 0.95,
            "wps": [dict(gaze_wps()[0], wp=-0.45, wy=wy, dur=t) for wy, t in ((0.0, 2.4), (0.12, 0.6), (-0.12, 0.7))]}


SIDES = (_view("from_left", -0.30, -0.98, -0.29), _view("from_right", 0.30, -0.98, 0.29))
JUDGE = (_view("judge", 0.0, -1.04, 0.0),)
HALF_GAP = 0.045       # m, handle from the middle of a two-leaf door
OVERHEAD = 1.25        # m, fixtures above this need it


def shut_leaves(kind, frame, tracks, px, py, votes=0.7):
    """Leaves whose handle is seen where the closed door had it: subset of "lr" (a single leaf goes by its own side). Judged along the line of
    sight from the pelvis at (px, py), because one view knows the direction well and the depth badly. One clear sighting is enough: a wrong
    "open" sweeps at a shut door, a wrong "shut" only looks twice."""
    out, (cx, cy), cz = set(), frame.into(px, py), 1.15 - frame.z
    cy -= 0.12                                   # the head of a body leaning back
    for t in tracks.get("door", ()):
        x, y = frame.into(t[0], t[1])
        if t[5] < votes or y - cy < 0.3:
            continue
        k = -cy / (y - cy)                       # onto the plane of the closed front
        x, z = cx + k * (x - cx), cz + k * (t[2] - frame.z - cz)
        if abs(z) > 0.12:
            continue
        if kind != "door_pair" and abs(x) < 0.06:
            out.add(kind[5])
        elif kind == "door_pair" and 0.005 < abs(x) < 0.085:
            out.add("r" if x > 0 else "l")
    return out


class FixtureTaskRung(TaskStrategyRung):
    def __init__(self, robot, nav_bus):
        data = json.loads(Path(__file__).with_name("skills.json").read_text(encoding="utf-8"))
        self.skills = {(t, g["anchor"]): g["strategies"] for t, gs in data.items() for g in gs}
        # a single leaf is one half of a pair: the same hook and sweep, moved by the distance from the middle of the pair to the handle
        self.skills[("OpenCabinet", "door_right")] = [shifted(s, -HALF_GAP) for s in self.skills[("OpenCabinet", "door_pair")] if set(s["needs"]) == {"r"}]
        self.skills[("OpenCabinet", "door_left")] = [mirror_strategy(s) for s in self.skills[("OpenCabinet", "door_right")]]
        super().__init__(robot, nav_bus, {t: [] for t in TASKS})
        self.kind, self.look_k, self.fresh, self.front = None, 0, None, FrontRange()
        self.missed = 0
        self.shut, self.tried, self.looked, self.judge = None, {}, False, False      # leaves seen shut, passes made, anchor triangulated, looking back at a pass
        self.tracks, self.at, self.views = {}, (0.0, 0.0), []        # views still to be taken

    def _staged(self):
        """A door is opened by a chain of passes: each says which leaves it needs shut / open; a pass already made waits behind the others."""
        L = self.skills[(self.cur_task, self.kind)]
        ok = [s for s in L if all((k in self.shut) == (v == "shut") for k, v in s.get("needs", {}).items())]
        return ok or L

    def _pick_strategy(self, tname, loop):
        L = self.strategies_by_task.get(tname) or []
        if self.shut is None or not any("needs" in s for s in L):
            return super()._pick_strategy(tname, loop)
        return max(L, key=lambda s: s["want"] * 0.5 ** (self.tried.get(s["id"], 0) + self.blocked.get(s["id"], 0)))

    def attach_derived(self, state, d, loop=None):
        super().attach_derived(state, d, loop)
        if self.cur_task != (state.get("task") or {}).get("name"):
            self.bus["eye_hold"] = False
            return
        self.tracks, self.at = d["tracks"], (d["px"], d["py"])
        looking = bool((self.active_strat or {}).get("look"))
        if looking:
            d["target_seen"] = self.servo.done
        self.bus["eye_hold"] = self.kind is not None and not looking and (self.active_id is not None or self.missed > 0 or self.looked)

    def on_new_task(self, tname, d):
        self.kind, self.look_k, self.fresh, self.front = None, 0, None, FrontRange()
        self.missed, self.frame = 0, None
        self.shut, self.tried, self.looked, self.judge, self.views = None, {}, False, False, []
        self.strategies_by_task[tname] = [LOOKS[0]]
        a = task_note().get("anchor")
        if a and (tname, a[0]) in self.skills:          # restarted in the middle: the door may stand open by now, the eye alone would not know it again
            self.kind, self.frame, self.missed, self.judge = a[0], Frame(*a[1:]), 1, True
            self.fresh = self.frame
            self._look(JUDGE)

    def aim(self, state, d):
        """Percept -> (skill group, frame). Never while a pass is running: a pass keeps the frame it started with."""
        task = state["task"]
        hit = choose(task["name"], task.get("lang", "").lower(), self.spawn, d["tracks"])
        d["target_seen"] = (hit is not None or self.kind is not None) and not self.views      # a pending view is an unkept promise, else the loop never offers it
        if (self.looked or self.judge or self.bus.get("eye_hold")) and self.fresh is not None:      # triangulated: a later single view knows less
            return
        if hit is None:
            if self.kind is None:
                self.frame = self.spawn
                self.strategies_by_task[self.cur_task] = [LOOKS[self.look_k % len(LOOKS)]]
            return
        kind, frame = hit
        if kind == "drawer":
            frame = self.front.apply(frame, d, state["spatial"]["clearance_8"])
        self.fresh = frame
        g = self.bus.get("goal")
        near = g is not None and math.hypot(d["px"] - g[0], d["py"] - g[1]) < NEAR
        if kind != self.kind or self.frame is None or self.frame.gap(frame) > (SETTLE if near else KEEP):
            self.kind, self.frame = kind, frame
            self.bus["goal_key"] = None
            if frame.z > OVERHEAD and not self.looked:
                self._look(self.views or SIDES)
            else:
                self.strategies_by_task[self.cur_task] = self.skills[(task["name"], kind)]

    def on_handoff(self, active_id, q_cmd, state):
        idle = self.active_id is None
        super().on_handoff(active_id, q_cmd, state)
        if idle and self.active_id is not None and self.kind is not None and self.fresh is not None:
            self.frame = self.fresh          # a pass starts from the newest percept and keeps it

    def _look(self, views):
        self.views = list(views)
        self.strategies_by_task[self.cur_task] = self.views[:1]

    def _seen_close(self, tracks):
        """The last view is taken: which leaves are shut, and what is worth trying now."""
        self.looked = True
        if self.frame is None or self.kind is None:
            return
        if self.fresh is not None and not self.judge:
            self.frame = self.fresh
        self.shut = shut_leaves(self.kind, self.frame, tracks, *self.at)
        if self.judge and self.kind == "door_pair" and "r" in self.shut:
            self.tried = {}
        self.judge = False
        task_note(anchor=[self.kind, self.frame.x, self.frame.y, self.frame.z, self.frame.yaw], shut=sorted(self.shut))
        self.strategies_by_task[self.cur_task] = self._staged()

    def on_result(self, res, q_cmd):
        rid = res.get("id")
        if self.views and rid and (rid == self.views[0]["id"] and rid == self.active_id or rid == "nav_walk" and not res.get("kept") and self.blocked.get(self.views[0]["id"], 0) >= 1):
            self.views = self.views[1:]         # taken, or twice not reachable (a wall): the other one has to do
            if self.views:
                self._look(self.views)
            else:
                self._seen_close(self.tracks)
            self.active_id = self.active_strat = None
            self.cooldown_ticks = 50
            self.servo.reset(q_cmd)
            self.bus["goal_key"] = None
            return
        if res.get("id") and res.get("id") == self.active_id and self.looked and any("needs" in s for s in self.skills.get((self.cur_task, self.kind), ())):
            self.tried[res["id"]] = self.tried.get(res["id"], 0) + 1      # the pass is over: go and see what it did
            self.judge, self.bus["eye_forget"] = True, True
            self._look(JUDGE)
        if res.get("id") == "look" or (res.get("id") == "nav_walk" and not res.get("kept") and self.kind is None):
            self.look_k += 1
        elif res.get("id") and res.get("id") == self.active_id and not res.get("kept"):
            self.missed += 1
            if self.servo.feel > 0.01 and self.frame is not None:      # the hand felt the front deeper than the eye saw it: stand and reach by touch from now on
                f = self.frame
                self.frame = self.fresh = Frame(*f.out(0.0, self.servo.feel), f.z, f.yaw)
            if self.missed >= RELOOK.get(self.cur_task, 3):
                self.missed, self.kind, self.fresh, self.front = 0, None, None, FrontRange()
                self.shut, self.tried, self.looked, self.judge, self.views = None, {}, False, False, []
                task_note(anchor=None)
                self.bus["eye_forget"] = True
        super().on_result(res, q_cmd)
