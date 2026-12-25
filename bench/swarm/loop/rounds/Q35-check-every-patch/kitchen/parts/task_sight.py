"""Which sighting is this task's fixture, and which way does it face.

Contract
  Inputs   ctx.eye.find: tracks with place (m), normal, votes and doubt (m); the companions and prior height in ANCHORS; self.spawn, front, turns, fixed, shut.
  Outputs  _seen(state): (Frame of the anchor, doubt in m) or None. A `fixed` anchor is returned with doubt 0.
           _facing(track, yaw): heading when facing it, snapped to a right angle. _take(seen): adopts it as self.frame, self.doubt. _rival(seen): is it
           another thing than the one we walk to?
  When     Called by `task_approach.py` on every tick of grounding.
  Failure  None: no eye, or no track within reach, width, height and companions.
  Uses     `skill_sink.py` (_seen_object), `skill_drawer.py` (_shut), `skill_microwave_door.py` (_stand_in), `skill_cabinet.py` (_door_edge).
  Used by  `task_approach.py`; `skill_drawer.py` and `skill_microwave_door.py` call _facing.
  Numbers  RIVAL (m, share of doubt), ASKEW (rad). In _seen: 3 votes, up to 1.6 m ahead, 0.9 m aside (OWN for a cabinet), 0.45 m off in height, and the
           weights of the cost `c`.
"""
from __future__ import annotations

import math

from robot_core import Frame, wrap
from skill_cabinet import OWN
from skill_microwave_door import SWUNG
from skill_sink import SWEEP
from task_book import ANCHORS
from task_shared import FARTHEST, NEAREST, VOID

RIVAL = (0.05, 0.8)         # a sighting this far (m) from the one we walk to is another thing, unless its doubt is under this share of ours
ASKEW = 1.15                # rad a front must seem turned from the way we face before it counts as standing on another wall


class Sight:
    """Share of TaskRung: the anchor from the eye's tracks."""

    def _seen(self, state):
        """Best detection of this task's anchor as (Frame, doubt), or None."""
        eye = self.ctx.eye
        if eye is None:
            return None
        if self.name == SWEEP:
            return self._seen_object(eye, state)
        if self.fixed:                                      # doors carry their handles away once a hand has been at them
            return self.fixed, 0.0
        cls, mates, (_, _, height) = ANCHORS[self.name]
        sx, sy, yaw = self.spawn
        yaw += self.turns[self.turn]
        ux, uy = math.cos(yaw), math.sin(yaw)
        reach = 0.25 if self.name == "CloseDrawer" else 0.7     # an open drawer sticks out toward the robot
        wide = OWN if self.name == "OpenCabinet" and self.centred and not self.turn else 0.9
        closing = self.name == "CloseDrawer"
        nearest = -0.2 if closing else 0.1                      # ... in a corner (K7) even past the spawn, beside the feet
        best, cost = None, 1e9
        spun = self.name == "OpenCabinet" and self.centred and not self.turn
        for t in eye.find(cls, votes=3.0):
            dx, dy = t["x"] - sx, t["y"] - sy
            ahead, side = dx * ux + dy * uy, dy * ux - dx * uy
            a = self._facing(t, yaw) if spun else yaw
            if abs(wrap(a - yaw)) > 0.8:                    # on another wall than the one ahead
                if self.front is None:
                    continue                                # not before we know whether there is anything ahead
                if not NEAREST < self.front < FARTHEST:     # open floor: laid down turned away from the cabinet, whose middle is still beside us (K12)
                    ahead, side = dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a)
            dz = abs(t["z"] - height)
            if not nearest < ahead < 1.6 or abs(side) > wide or dz > 0.45:
                continue                                    # e.g. a base-cabinet door is never the wall cabinet
            if any(math.dist((t["x"], t["y"]), p) < VOID / 2 for p in self.shut):
                continue
            if any(eye.find(c) and not any(math.hypot(m["x"] - t["x"], m["y"] - t["y"]) < r for m in eye.find(c)) for c, r in mates):
                continue                                    # companions exist, but not beside this one
            if closing and not self.settle_for and self._shut(t, yaw):
                continue
            c = abs(side) + 0.3 * abs(ahead - reach) + 2.0 * min(t["doubt"], 0.2) + 1.5 * max(0.0, dz - 0.05)
            if c < cost:
                best, cost = t, c
        stand = self._stand_in(ux, uy, yaw)
        if best is None:
            return stand
        a = self._facing(best, yaw)
        if stand and (stand[1] < best["doubt"] or math.hypot(best["x"] - stand[0].x, best["y"] - stand[0].y) > SWUNG
                      or abs(wrap(a - math.pi / 2 - stand[0].yaw)) > 0.8):
            return stand
        f = Frame.facing(best["x"], best["y"], best["z"], math.cos(a), math.sin(a))
        if self.name == "OpenCabinet":
            f = self._door_edge(f)
        return f, best["doubt"]

    @staticmethod
    def _facing(t, yaw):
        """The way we look when facing this sighting: against its outward normal, snapped to the room's axes. A front seen from the
        side looks turned by up to half a right angle, so it takes more than that to believe in another wall than the one we face."""
        if math.hypot(t["nx"], t["ny"]) < 0.5:
            return yaw
        a = math.atan2(-t["ny"], -t["nx"])
        return yaw if abs(wrap(a - yaw)) < ASKEW else round(a / (math.pi / 2)) * (math.pi / 2)

    def _take(self, seen):
        """Adopt a sighting. The sweep's scene belongs to the very sighting its frame came from."""
        self.frame, self.doubt = seen
        if self.name == SWEEP:
            self.scene = self.sight
        return self.doubt

    def _rival(self, seen):
        """The eye now prefers something else nearby (a tap's pillar for its lever). Walk on to what we chose with more certainty."""
        f, doubt = seen
        return math.hypot(f.x - self.frame.x, f.y - self.frame.y) > RIVAL[0] and doubt > RIVAL[1] * self.doubt
