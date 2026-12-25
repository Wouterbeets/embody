"""What a missed attempt changes: the anchor, the counters, and where the next try begins.

Contract
  Inputs   on_result(r) from `motor.py` for every settled bet; only role "attempt" with an id of this task counts. The servo's log ("touch", "missed"),
           offset, empty and meas as the attempt left them.
  Outputs  Kept: nothing but `acting` = None. Missed: leaving = "due" (the hand is brought back, `task_act.py`), tried, last, touch, held_it, wary, shut,
           beside, fixed; tracks forgotten in the eye; the event "task.miss".
           Next phase: SEARCH on every third miss, on an empty grip, on probes that found nothing, on a drawer that did not give way, on a held
           cabinet that was a pair or had its second step, and for the sink sweep; else APPROACH.
  When     On the tick the bet is settled, after observe and propose of that tick.
  Failure  none of its own.
  Used by  `task_choice.py` (last, blocked), `task_sight.py` (fixed, shut, tried), `task_act.py` (touch, leaving, toppling).
  Numbers  BESIDE (count); limits of touch +-0.08 m; every third miss; BUDGED in `skill_drawer.py`, VOID in `task_shared.py` (m).
"""
from __future__ import annotations

import math

from robot_core import Frame
from skill_drawer import BUDGED
from skill_sink import SWEEP
from task_book import ANCHORS
from task_shared import TIPPING, VOID

BESIDE = 2                  # empty grips answered by a step sideways before looking again; a grip forgives 2.5 cm, the eye was up to 5.3 off


class Verdict:
    """Share of TaskRung: what a finished attempt changes."""

    def on_result(self, r):
        if r.get("role") != "attempt" or not self._is_mine(r["id"]):
            return
        off = self.servo.offset
        self.acting = None
        if r["kept"]:
            return
        dipped = "dip" in self.skill
        self.dips = self.dips + 1 if dipped else 0
        self.tried += not dipped            # a dip says nothing about where things stand on the worktop
        if self.scene and self.scene["seen"] and not self.home:
            self.home = 1 if self.scene["gap"] > 0 else -1     # what stood nearest the front, where the target is laid down
        self.leaving, self.toppling = "due", self.tip >= TIPPING[1]
        self.choice, self.last = None, r["id"]
        if "after" in self.skill:
            self.blocked = {}                   # the second step did not do it either: the first ones get another walk
        self.held_it = self.held_it or not self.servo.empty
        dry = self.servo.empty and not self.held_it     # no hand has had this handle yet, so it is not where we think: look again
        if self.born:
            self.born.update(last=r["id"], tried=self.tried, held=self.held_it, home=self.home)     # an install must not send us back to the first step
        felt = [e[0] for e in self.servo.log if e and e[0] in ("touch", "missed")]
        void = bool(felt) and ("touch" not in felt or len(felt) >= 3)      # only air, or pressed all around it in vain: it is not where we aimed
        if void and self.ctx.eye and self.frame:
            self.wary = True
            here = (self.frame.x, self.frame.y, self.frame.z)
            for t in self.ctx.eye.find(ANCHORS[self.name][0], near=here):
                if math.dist((t["x"], t["y"], t["z"]), here) < VOID:
                    self.ctx.eye.forget(t["id"])
        firm = self.name == "CloseDrawer" and self.toppling and self.frame and self.servo.meas[1] < BUDGED     # leaned on it and only pushed ourselves over
        if firm:
            self.shut.append((self.frame.x, self.frame.y))
        if self.name == SWEEP and not dipped:
            self.top = next((self.frame.z + e[2][2] for e in self.servo.log if e[0] == "touch"), self.top)
        if self.name == SWEEP and hasattr(self.ctx.eye, "things_moved"):
            self.ctx.eye.things_moved()
        if self.name == "OpenCabinet" and self.held_it and hasattr(self.ctx.eye, "doors_moved") and self.frame:
            self.ctx.eye.doors_moved((self.frame.x, self.frame.y, self.frame.z))
            void = void or "after" in self.skill or self.door == "both"     # a finish only fits a door left open: see how they stand first
        again = next((x["again"] for x in self.skill["steps"] if "again" in x), None) if dry and self.fixed else None
        self.beside = (self.beside + 1) % (BESIDE + 1) if again else 0
        if self.beside:                         # the eye takes a bright door edge for the bar beside it, on every look: feel toward the bar
            f = self.frame
            dx, dy = f.turn_out(again[0], again[1])
            self.fixed = Frame(f.x + dx, f.y + dy, f.z + again[2], f.yaw)
            dry = void = False
            self.last = None                    # nothing was opened, so there is nothing for a second step to finish
            if self.born:
                self.born.update(fixed=[f.x + dx, f.y + dy, f.z + again[2], f.yaw], last=None)
        if self.tried % 3 == 0 and not self._ours() or dry:     # three misses speak against the anchor itself: forget it here and in the record
            self.fixed = None
            (self.born or {}).pop("fixed", None)
        self.events.append({"name": "task.miss", "payload": {
            "id": r["id"], "failed": r.get("failed", False), "tipping": self.tip >= TIPPING[1], "seg": self.servo.i, "log": self.servo.log[-6:],
            "offset": [round(c, 4) for c in off], "frame": self._frame_list()}})
        if "touch" in felt:
            self.touch = max(-0.08, min(0.08, off[1]))      # what the hand learned outlives the attempt
        self.settle_for = False
        self.retry = not self.touch         # nothing felt: aim the next try at what the eye has learned since
        self._to("SEARCH" if self.tried % 3 == 0 or dry or void or firm or self.scene else "APPROACH")      # every third miss: look again first
