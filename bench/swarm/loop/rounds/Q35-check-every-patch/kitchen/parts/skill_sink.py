"""Kitchen skill PickPlaceCounterToSink, the part that is tied to the task rung.

Purpose    Bring the object beside the sink into the basin by sweeping it along the worktop with the open hand.
Inputs     ctx.eye through `pickplace_find.py`: loose objects, sink, spout, faucet. Results of the strokes before: self.tried, home, last, dips, top, blocked.
           Motions: skills.json, "PickPlaceCounterToSink" (sweep_blade, sweep_wide, rim_sweep, each mirrored), sized by `pickplace_stroke.fit`.
Outputs    `_seen_object(eye, state)`: (Frame at the object facing the counter, doubt in m) or None; the scene (gap, edge, seen, dip, drag) in `self.sight`.
           `_dip_side(got)`: which rim of the basin to sweep now, +1 right, -1 left, 0 none; at most two dips between sweeps.
Motion     The hand comes down on the far side of the object until it feels the worktop, sweeps toward the sink, rises and comes back.
           rim_sweep (key `dip`) does so over the rim of the basin.
Start      When the feet stand at the fitted `stance` (`task_act.py`); the skill is fitted anew on every tick of the approach (`task_approach.py`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`. After a miss the map of loose objects is emptied (`task_verdict.py`) and the next target is looked for.
Relied on  `task_sight.py` calls `_seen_object`; other task_*.py compare the task's name with SWEEP.
Numbers    ANCHOR prior (m); SWEEP and DIP are names, not numbers. Sizes of the stroke: `pickplace_stroke.py`; what counts as a target: `pickplace_find.py`.
"""
from __future__ import annotations

import pickplace

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "PickPlaceCounterToSink": ("object", (("sink", 1.1),), (0.0, 0.20, 0.95)),
}

SWEEP = "PickPlaceCounterToSink"
DIP = "rim_sweep"           # the stroke that tips what leans on the basin wall after a sweep


class SinkSweep:
    """Share of TaskRung that only the sweep into the sink uses."""

    def _seen_object(self, eye, state):
        """_seen for the sink sweep -> (Frame at the object, doubt) or None; its scene goes to self.sight."""
        yaw = self.spawn[2] + self.turns[self.turn]
        got = pickplace.seen(eye, self.spawn, yaw, self.tried)
        side = self._dip_side(got)
        left = self.tried and self.home and pickplace.again(eye, self.spawn, yaw, self.tried, self.home, state["task"].get("lang", ""))
        if left:                                        # sightings start afresh after every stroke: it is where it stands now
            got = left
        elif side:
            got = pickplace.dip(eye, self.spawn, yaw, side, self.top) or got
        self.sight = got and got[2]
        return got and got[:2]

    def _dip_side(self, got):
        """Which rim of the basin to sweep again now (+1 right, -1 left, 0 none): first where the last sweep went over the rim, then the other
        one, unless the eye sees a target on the worktop. Two dips at most between sweeps."""
        if not self.last or self.dips > 1 or self.blocked.get(DIP, 0) + self.blocked.get(DIP + "_m", 0) > 1 or got and got[2]["seen"] and self.tried % 2:
            return 0
        side = -1 if self.last.endswith("_m") else 1
        return -side if self.last.startswith(DIP) else side
