"""The grown eye (retina.py, eye.npz) behind the questions this body asks of an eye: find, facing, front, forget, scene.

It reads the head camera and the lidar itself. What is added here: loose things stand on the worktop and sinks lie in it, which steadies both.
"""
import math

import numpy as np

import retina

KIND = {"drawer": "drawer_handle", "door": "door_handle", "appliance": "appliance_handle", "coffee": "coffee_button", "faucet": "lever"}


class Sight:
    net = None

    def __init__(self, threaded=True, wrists=0.0):
        self.eye = retina.Eye(threaded=threaded, wrists=wrists)
        self.scene()

    def scene(self):
        self.eye.scene()
        self.table = None

    def forget(self, *classes):
        self.eye.forget(*(KIND.get(c, c) for c in classes))

    def observe(self, ctx):
        self.eye.tick(ctx.state)
        if ctx.s.tick % 500 == 0:                                         # for reading a visit afterwards
            ctx.tell("eye.raw", tick=ctx.s.tick, cloud=len(self.eye.cloud), kept=[(t.kind, np.round(t.room, 3).tolist(), round(t.doubt, 3), round(t.votes, 1))
                                                                                 for t in list(self.eye.things) if t.kind in ("lever", "coffee_button")][:6])

    def _things(self, cls, votes):
        return [t for t in list(self.eye.things) if t.kind == KIND.get(cls, cls) and t.votes >= votes]

    def facing(self, cls, votes=2.5):
        """Heading (rad, world) in which the best thing of this class faces its user, or None while it is not clear."""
        f = next((t.front for t in self._things(cls, votes)), None)
        return None if f is None or math.hypot(f[0], f[1]) < 0.7 else math.atan2(f[1], f[0])

    def front(self, cls, place, votes=1.5):
        """Outward normal in the room of the thing of this class at this place, or None."""
        near = min(self._things(cls, votes), key=lambda t: np.linalg.norm(t.room - place), default=None)
        return None if near is None or np.linalg.norm(near.room - place) > 0.05 else near.front

    def find(self, cls, votes=1.5):
        """-> [(point, doubt in metres on the floor plan, votes, last seen)], best first. A sink is one, however many marks it got."""
        up, tight = (0.05, 0.035) if cls == "object" else (0.0, 0.01)
        out, table = [], self.table if cls in ("object", "sink") else None
        for t in self._things(cls, votes):
            p, C = t.room, t.cov
            if table is not None:
                if cls == "object" and p[2] < table - 0.03:
                    continue                                              # the bottom of the basin, or what already lies in it
                g = C[:, 2] / (C[2, 2] + tight ** 2)                      # the height is known: slide along the ray until it fits
                p, C = p + g * (table + up - p[2]), C - np.outer(g, C[2])
            out.append((p, math.sqrt(np.linalg.eigvalsh(C[:2, :2])[-1]) + 0.005, t.votes, t.last))
        if cls == "sink" and len(out) > 1:
            one = [np.linalg.norm(f[0][:2] - out[0][0][:2]) < 0.45 for f in out]
            mine = [f for f, y in zip(out, one) if y]
            n = sum(f[2] for f in mine)
            out = [(sum(f[2] * f[0] for f in mine) / n, min(f[1] for f in mine), n, max(f[3] for f in mine))] + [f for f, y in zip(out, one) if not y]
        return out
