"""What came of an attempt, in words the next choice can use. Read from the hand; it never moves anything.

A miss used to be only a miss. Here it is one of:
  tipped   the body had to save itself
  early    the hand met something well before the thing should start: an edge, a bar's end, another front
  air      it met nothing where the thing should be
  loose    it met something, and nothing ever weighed on it during the pull: no grip
  slipped  it had a grip and lost it before anything moved
  part     it brought the thing along and lost it on the way, or the pull was not long enough
How far it came is felt as well: a handle weighs on the finger that drags it, and the moment it slips off the weight is gone.
"""
from __future__ import annotations

import math

PULL = -0.15        # m toward us a step must ask for to be a pull
GRIP = 4.5          # N on the hand, along the pull or down on the finger: it has hold of something (an empty hand shows up to 3)
SMOOTH = 0.02       # per tick: the load is judged over about 0.1 s
MOVED = 0.03        # m the thing must come along to count
LAG = 60            # ticks the smoothed load takes to drop after a slip: the hand let go that much earlier
GONE = 200          # ticks without a load after a grip: it has slipped off


class Ledger:
    def __init__(self):
        self.past, self.now, self.trace = [], None, []

    def reset(self):
        self.past, self.now = [], None

    def begin(self, skill, frame, tick):
        self.now = {"id": skill["id"], "at": [round(v, 3) for v in (frame.x, frame.y, frame.z)], "tick": tick}
        self.load, self.top, self.start, self.grip, self.lost, self.ticks, self.trace, self.way = 0.0, 0.0, None, None, 0, 0, [], []

    def tick(self, servo):
        """Once per tick of the reach: how the hand fares while it is meant to take something along."""
        s = getattr(servo, "seg", None)
        if self.now is None or not s or servo.done:
            return
        if self.ticks % 25 == 0:
            self.trace.append([servo.i, *[round(v, 3) for v in servo.meas], *[round(v, 1) for v in servo.force]])
        self.ticks += 1
        d = s.get("by") or (0, 0, 0)
        if self.start is None and d[1] > PULL and s.get("hand") != "clamp":
            self.load = 0.0
        self.load += SMOOTH * (max(servo.force[1], servo.force[2]) - self.load)
        if d[1] > PULL:
            return
        y = servo.meas[1]
        if self.start is None:
            self.start = y
        self.way = [*self.way[-LAG:], y]
        self.top = max(self.top, self.load)
        if self.load > max(GRIP, 0.6 * self.top):
            self.grip, self.lost = self.way[0], 0
        else:
            self.lost += 1

    @property
    def slipped(self):
        """The thing this pull had hold of is no longer there: the rest of the motion is for nothing."""
        return self.now is not None and self.start is not None and self.lost > GONE

    def judge(self, result, servo, toppled, tick):
        """The attempt is over and was a miss: what the hand knows about it."""
        n, self.now = self.now, None
        if n is None:
            return None
        log = [e for e in servo.log if e]
        words = [e[0] for e in log]
        came = max(0.0, self.start - self.grip) if self.grip is not None else 0.0
        n.update(end=tick, load=round(self.top, 1), came=round(came, 3), touch=next((e[2] for e in log if e[0] == "touch"), None), empty=bool(servo.empty))
        n["word"] = "part" if came >= MOVED else "tipped" if toppled else "early" if "lip" in words else "air" if "missed" in words and "touch" not in words \
            else "met" if self.start is None else "slipped" if self.grip is not None else "loose"
        self.past.append(n)
        return n
