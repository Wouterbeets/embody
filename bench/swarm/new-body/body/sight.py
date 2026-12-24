"""The grown eye (retina.py, eye.npz) behind the questions this body asks: observe, find, facing, table, forget, scene."""
import math

import numpy as np

from retina import Eye as Retina

KIND = dict(drawer="drawer_handle", door="door_handle", appliance="appliance_handle", mw_handle="mw_handle", mw_start="mw_start", mw_stop="mw_stop",
            coffee="coffee_button", faucet="lever", spout="spout", sink="sink", object="object")
CLASSES = tuple(KIND)


class Sight:
    net = None

    def __init__(self, threaded=True, wrists=0.0):
        self.sight, self.table, self.told = Retina(threaded=threaded, wrists=wrists), None, 0

    def scene(self):
        self.sight.scene()
        self.table = None

    def forget(self, *classes):
        self.sight.forget(*(KIND[c] for c in classes))

    def observe(self, ctx):
        self.sight.tick(ctx.state)
        t = self.sight.tick_seen
        if t - self.told >= 100:
            self.told = t
            ctx.tell("eye.raw", tick_seen=t, cloud=[len(self.sight.cloud), sum(len(c[1]) for c in self.sight.cloud)], fault=repr(getattr(self.sight, "fault", "")), senses=sorted(ctx.state.get("senses") or {}), seen=[(f.kind, np.round(f.room, 3).tolist(), round(f.score, 2)) for f in self.sight.seen.get("head", ()) if f.kind in ("lever", "spout", "coffee_button")],
                     kept=[(f.kind, np.round(f.room, 3).tolist(), round(f.doubt, 3), round(f.votes, 1)) for f in self.sight.things if f.kind in ("lever", "spout", "coffee_button")])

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
