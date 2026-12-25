"""What the task rung remembers: fresh state per episode, and the part that survives a restart.

Contract
  Inputs   reset(reason) from `motor.py`: "episode" (new scene) or "fault" (telemetry recovered); restore(record) after a restart; hear(event) for
           "task.spawn"; the first valid state of a scene, for the spawn.
  Outputs  The attributes listed in reset(), each with its meaning. snapshot(): the record {ep, task, spawn, last, tried, held, home, fixed, door}, with
           "out" while a hand is reaching. self.spawn: (x, y, heading) of the implied standing spawn, heading snapped to a right angle.
  When     reset at every new scene; _latch_spawn on the first tick observed after it.
  Failure  A fault during an attempt keeps the attempt; more than FAULTS of them set servo.jam. The event "task.resume" tells of each.
  Used by  every other task_*.py and skill_*.py reads these attributes; `motor.py` saves the snapshot with the checkpoint.
  Numbers  LIE_BACK (m), FAULTS (count).
"""
from __future__ import annotations

import math

from robot_core import Frame, heading, quat_mat
from task_shared import TURNS

LIE_BACK = 0.45             # the pelvis is laid this far behind the standing spawn
FAULTS = 3                  # telemetry faults (physics rollbacks, a few ticks each) one attempt survives; more is a miss


class Memory:
    """Share of TaskRung: its state, and what outlives a restart."""

    def reset(self, reason="episode"):
        if reason != "episode" and self.acting:     # a rollback puts the body back where it was: carry on from there
            self.faults += 1
            self.servo.jam = self.servo.jam or self.faults > FAULTS     # the motion itself upsets the physics: let another strategy try
            self.events.append({"name": "task.resume", "payload": {"id": self.acting, "seg": self.servo.i, "faults": self.faults}})
            self.tip = self.held = 0
            return
        self.acting = None                  # id of the skill now moving the arms
        self.tip = 0
        self.faults = 0                     # telemetry faults this attempt has lived through
        self.quiet = 0
        self.held = 0
        if reason != "episode":
            return
        self.leaving = None                 # after a miss: 'due', then the withdraw skill now taking the hand back to the body
        self.toppling = False               # that miss was the body tipping over
        self.spawn = None                   # (x, y, heading) of the implied standing spawn
        self.centred = False                # the spawn was latched lying down, so it marks the middle of the fixture
        self.frame, self.doubt = None, 9.0  # grounded anchor, and how unsure the sighting behind it was (9: only a prior)
        self.beside = 0                     # `again` steps the anchor now stands from where it was seen
        self.held_it = False                # an attempt here got hold of something, or needed no grip
        self.fixed, self.door = None, None  # cabinet: the anchor from before the first touch, and which doors it has
        self.phase, self.look, self.look_t = "SEARCH", 0, 0
        self.near = False                   # SEARCH has stepped up to the expected stance
        self.turn, self.turns = 0, TURNS    # which way SEARCH is facing, and the order to try them in
        self.settle_for = False             # looked every way for an open drawer in vain: a nearly shut one will do
        self.front, self.far = None, {}     # metres from the spawn to the furniture ahead of it, and each way it can turn, measured once
        self.wary = False                   # probes never met it: the next anchor needs a look from both sides first
        self.retry = False                  # the last attempt missed: take a fresh sighting even while standing at the stance
        self.tried, self.touch = 0, 0.0     # attempts since the last look, learned depth correction
        self.choice, self.blocked = None, {}
        self.top = None                     # worktop height a sweep has felt (pick and place only)
        self.home = 0                       # side of the sink (+1 right, -1 left) the target was laid down on (pick and place only)
        self.dips = 0                       # strokes into the basin since the last sweep (pick and place only)
        self.last = None                    # the skill that just missed here: some only make sense right after another
        self.shut = []                      # places (x, y) of drawers that did not give way to a push: not the open one
        self.scene = None                   # where the sink is from the object (pick and place only)

    def snapshot(self):
        """While a hand is out, also the way it took: a restart must bring it back that way, not straight down through a door."""
        busy = self.acting or self.leaving not in (None, "due")
        return {**self.born, "out": self.servo.reach()} if self.born and busy else self.born

    def restore(self, born):
        self.born = {k: v for k, v in born.items() if k != "out"}
        self.out = born.get("out")

    def hear(self, event):
        """task.spawn: the Mind restores a spawn that was lost; everything grounded from the wrong one goes."""
        if event["name"] == "task.spawn":
            self.born = event["payload"]
            self.reset("episode")

    def _latch_spawn(self, state):
        key = {"ep": state.get("ep"), "task": self.name}
        if not self.born or any(self.born.get(k) != v for k, v in key.items()):
            self.out = None                 # another scene: that hand is long home
        if self.born and all(self.born.get(k) == v for k, v in key.items()):
            self.spawn, self.centred, self.last = tuple(self.born["spawn"]), True, self.born.get("last")
            self.tried, self.held_it = self.born.get("tried", 0), self.born.get("held", False)
            self.home = self.born.get("home", 0)
            if self.born.get("fixed") and "tried" in self.born:
                self.fixed, self.door = Frame(*self.born["fixed"]), self.born.get("door")
            return
        b = state["body"]
        R = quat_mat(b["pelvis_quat"])
        yaw = heading(R)
        yaw = round(yaw / (math.pi / 2)) * (math.pi / 2)    # kitchens are Manhattan
        lying = self.centred = R[2][2] < 0.6
        k = LIE_BACK if lying else 0.0
        x, y, _ = b["pelvis_pos"]
        self.spawn = (x + k * math.cos(yaw), y + k * math.sin(yaw), yaw)
        if lying:                           # standing somewhere says nothing about where the scene began
            self.born = {**key, "spawn": [round(v, 4) for v in self.spawn]}
