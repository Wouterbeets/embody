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
VAIN = 3              # passes at a door that is still wholly shut before its place is doubted
MOVES = ("drawer", "drawer_open", "mw_handle")      # a vain pass may have carried these away with it; buttons and levers stay where they are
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
VAGUE = 0.045          # m, 1 sigma in depth: a lower thing still this unsure when the body arrives gets the two side views too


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
        self.missed, self.vain, self.handled = 0, 0, False       # vain: passes at this task without success; handled: the hand has been at it since the frame was chosen
        self.again = False           # enough vain passes: step back and look at the whole thing before the next one
        self.shut, self.tried, self.looked, self.judge = None, {}, False, False      # leaves seen shut, passes made, anchor triangulated, looking back at a pass
        self.tracks, self.at, self.views = {}, (0.0, 0.0), []        # views still to be taken
        self.sided = False           # both side views were asked for since the thing was found
        self.half_open = False       # looking again at a door of which one leaf still stands shut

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
            return
        self.tracks, self.at = d["tracks"], (d["px"], d["py"])
        looking = bool((self.active_strat or {}).get("look"))
        if looking:
            d["target_seen"] = self.servo.done
            hit = None if self.judge else self._leaf_depth(d["tracks"]) if self.half_open else self._percept(state, d)
            if hit is not None and hit[0] == self.kind:
                self.fresh = hit[1]              # what this view teaches: the second one gives the depth
        elif self.active_id is not None and self.kind is not None and self.fresh is not None and not self.looked:
            self.steer(self._in_sight(state, d), d)
            self.handled = self.handled or self.touched

    def on_new_task(self, tname, d):
        self.kind, self.look_k, self.fresh, self.front = None, 0, None, FrontRange()
        self.missed, self.vain, self.frame, self.handled, self.again = 0, 0, None, False, False
        self.shut, self.tried, self.looked, self.judge, self.views, self.sided, self.half_open = None, {}, False, False, [], False, False
        self.strategies_by_task[tname] = [LOOKS[0]]
        a = task_note().get("anchor")
        if a and (tname, a[0]) in self.skills:          # restarted in the middle: the door may stand open by now, the eye alone would not know it again
            self.kind, self.frame, self.missed, self.judge = a[0], Frame(*a[1:]), 1, True
            self.fresh = self.frame
            self._look(JUDGE)

    def _percept(self, state, d, ring=None):
        """(kind, frame) of the thing this task is about, from what the eye knows; None while it knows nothing."""
        task = state["task"]
        hit = choose(task["name"], task.get("lang", "").lower(), self.spawn, d["tracks"], passes=self.vain)
        if hit is not None and hit[0] == "drawer" and (ring or self.front.ring):
            hit = hit[0], self.front.apply(hit[1], d, ring or self.front.ring)
        return hit

    def _in_sight(self, state, d):
        """Where the thing being worked on is now, if the eye has it at this moment: neither remembered nor behind the own hand."""
        hit = self._percept(state, d)
        if hit is None or hit[0] != self.kind:
            return None
        return hit[1] if any(d["eye_tick"] - t[6] < 150 for t in self._sightings(hit[1], d)) else None

    @staticmethod
    def _sightings(f, d):
        return [t for L in d["tracks"].values() for t in L if abs(t[2] - f.z) < 0.02 and math.hypot(t[0] - f.x, t[1] - f.y) < 0.08]

    def aim(self, state, d):
        """Percept -> (skill group, frame). Never while a pass is running: a pass keeps the frame it started with."""
        hit = self._percept(state, d, state["spatial"]["clearance_8"])
        d["target_seen"] = (hit is not None or self.kind is not None) and not self.views      # a pending view is an unkept promise, else the loop never offers it
        if (self.looked or self.judge or self.handled) and self.fresh is not None:      # triangulated: a later single view knows less; handled: the hand may have moved it
            return
        if hit is None:
            if self.kind is None:
                self.frame = self.spawn
                self.strategies_by_task[self.cur_task] = [LOOKS[self.look_k % len(LOOKS)]]
            return
        kind, frame = hit
        self.fresh = frame
        g = self.bus.get("goal")
        near = g is not None and math.hypot(d["px"] - g[0], d["py"] - g[1]) < NEAR
        if near and frame.z <= OVERHEAD and not self.sided and not self.views and min((t[7] for t in self._sightings(frame, d)), default=0.0) > VAGUE:
            self.kind, self.frame, self.sided = kind, frame, True
            self.bus["goal_key"], self.bus["eye_forget"] = None, True      # what was guessed from one side only would outvote the better views
            self._look(SIDES)
            return
        if kind != self.kind or self.frame is None or self.frame.gap(frame) > (SETTLE if near else KEEP):
            self.kind, self.frame = kind, frame
            self.bus["goal_key"] = None
            if self.views or self.again or frame.z > OVERHEAD and not self.looked:
                self._look(self.views or (SIDES if frame.z > OVERHEAD else JUDGE))
            else:
                self.strategies_by_task[self.cur_task] = self.skills[(self.cur_task, kind)]

    def on_handoff(self, active_id, q_cmd, state):
        idle = self.active_id is None
        super().on_handoff(active_id, q_cmd, state)
        if idle and self.active_id is not None and self.kind is not None and self.fresh is not None:
            self.frame = self.fresh          # a pass starts from the newest percept and keeps it

    def _look(self, views):
        self.views = list(views)
        self.strategies_by_task[self.cur_task] = self.views[:1]

    def _afresh(self):
        """The place I believe in did not work: forget it and look at the whole thing again."""
        self.missed, self.vain, self.kind, self.fresh, self.front, self.handled, self.again = 0, 0, None, None, FrontRange(), False, True
        self.shut, self.tried, self.looked, self.judge, self.views, self.sided, self.half_open = None, {}, False, False, [], False, False
        task_note(anchor=None)
        self.bus["eye_forget"] = True

    def _leaf_depth(self, tracks):
        """A half-open door can not be known again as a whole: its place along the front stays, depth and height come from the handle of the shut leaf."""
        c = []
        for t in tracks.get("door", ()):
            x, y = self.frame.into(t[0], t[1])
            if t[5] >= 3.0 and abs(y) < 0.10 and abs(t[2] - self.frame.z) < 0.06 and any(0.005 < x * (1 if k == "r" else -1) < 0.085 for k in self.shut):
                c.append((t[5], y, t[2]))
        if not c:
            return None
        _, y, z = max(c)
        return self.kind, Frame(*self.frame.out(0.0, y), z, self.frame.yaw)

    def _seen_close(self, tracks):
        """The last view is taken: which leaves are shut, and what is worth trying now."""
        self.looked, self.again = self.frame is None or self.frame.z > OVERHEAD, False      # what stays in view at the stance needs no fixed anchor
        if self.frame is None or self.kind is None:
            return
        if self.fresh is not None and not self.judge:
            self.frame = self.fresh
        self.shut = shut_leaves(self.kind, self.frame, tracks, *self.at)
        if self.judge and self.missed >= VAIN and len(self.shut) == (2 if self.kind == "door_pair" else 1):
            self._afresh()               # every leaf still shut: nothing has moved, so nothing is lost by looking again, and the place may be wrong
            self.frame, self.strategies_by_task[self.cur_task] = self.spawn, [LOOKS[0]]
            return
        if self.judge and self.missed >= VAIN and self.shut:
            self.judge, self.half_open, self.missed = False, True, 0      # the place may be wrong all the same, the shut leaf shows it; this centred view links the two from the sides
            self._look(SIDES)
            return
        if self.judge and self.kind == "door_pair" and "r" in self.shut:
            self.tried = {}
        self.judge = self.half_open = False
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
            self.missed, self.vain = self.missed + 1, self.vain + 1
            self.handled = self.handled and self.kind in MOVES
            if self.servo.feel > 0.01 and self.frame is not None:      # the hand felt the front deeper than the eye saw it: stand and reach by touch from now on
                f = self.frame
                self.frame = self.fresh = Frame(*f.out(0.0, self.servo.feel), f.z, f.yaw)
            if self.missed >= RELOOK.get(self.cur_task, 3):
                self._afresh()
        super().on_result(res, q_cmd)
