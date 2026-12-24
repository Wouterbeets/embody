"""Puts the eye into a body of version 3 to 5: same calls as the body's own eye.py (observe, find, facing, table, forget, scene).

In the body's folder: this file as eye.py, the runtime eye.py as sight.py, and eye.npz.
"""
import math

import numpy as np

from sight import Eye as Sight

KIND = dict(drawer="drawer_handle", door="door_handle", appliance="appliance_handle", mw_handle="mw_handle", mw_start="mw_start", mw_stop="mw_stop",
            coffee="coffee_button", faucet="lever", spout="spout", sink="sink", object="object")
CLASSES = tuple(KIND)


class Eye:
    def __init__(self, sight=None):
        self.sight, self.table = sight or Sight(), None

    def scene(self):
        self.sight.scene()
        self.table = None

    def forget(self, *classes):
        self.sight.forget(*(KIND[c] for c in classes))

    def observe(self, ctx):
        self.sight.tick(ctx.state)

    def _height(self, name):
        """Loose things stand on the worktop, sinks lie in it: (height, how sure)."""
        return None if self.table is None else {"object": (self.table + 0.05, 0.035), "sink": (self.table, 0.01)}.get(name)

    def find(self, cls, votes=1.5):
        """-> [(point in the room, doubt in metres on the floor plan, votes, last seen)], best first."""
        out, up = [], self._height(cls)
        for t in self.sight.things:
            if t.kind == KIND[cls] and t.votes >= votes:
                p, C = t.room, t.cov
                if up:                                                     # the height is known: slide along the ray until it fits
                    g = C[:, 2] / (C[2, 2] + up[1] ** 2)
                    p, C = p + g * (up[0] - p[2]), C - np.outer(g, C[2])
                out.append((p, math.sqrt(np.linalg.eigvalsh(C[:2, :2])[-1]) + 0.005, t.votes, t.last))
        return out

    def facing(self, cls, votes=2.5):
        """Heading (rad, world) in which the best thing of this class faces its user, or None while the sightings are few or disagree."""
        t = next((t for t in self.sight.things if t.kind == KIND[cls] and t.votes >= votes), None)
        if t is None or t.front is None or math.hypot(*t.front[:2]) < 0.7:
            return None
        return math.atan2(t.front[1], t.front[0])
