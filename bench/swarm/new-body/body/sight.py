"""The grown eye (retina.py, eye.npz) behind the questions this body asks of an eye: find, facing, forget, scene.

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
        self.table, self.faces, self.done = None, {}, -1

    def forget(self, *classes):
        self.eye.forget(*(KIND.get(c, c) for c in classes))

    def observe(self, ctx):
        self.eye.tick(ctx.state)
        t = self.eye.tick_seen
        if t != self.done:
            self.done, then = t, self.eye.past[t & 255]
            if then and then[0] == t:
                R = retina.quat_mat(np.asarray(then[2], float))
                for f in list(self.eye.seen.get("head", ())):
                    self.faces[f.kind] = self.faces.get(f.kind, 0.0) + f.score * np.append(R @ f.normal, 1.0)

    def facing(self, cls, votes=2.5):
        """Heading (rad, world) in which this kind faces its user, or None while the sightings are few or disagree."""
        n = self.faces.get(KIND.get(cls, cls))
        if n is None or n[3] < votes or math.hypot(n[0], n[1]) < 0.7 * n[3]:
            return None
        return math.atan2(n[1], n[0])

    def find(self, cls, votes=1.5):
        """-> [(point, doubt in metres on the floor plan, votes, last seen)], best first. A sink is one, however many marks it got."""
        up, tight = (0.05, 0.035) if cls == "object" else (0.0, 0.01)
        out, table = [], self.table if cls in ("object", "sink") else None
        with self.eye.lock:
            for t in self.eye.tracks:
                if t.kind != KIND.get(cls, cls) or t.votes < votes:
                    continue
                L, b = t.L + 1e-3 * np.eye(3), t.b
                if table is not None:
                    if cls == "object" and np.linalg.solve(L, b)[2] < table - 0.03:
                        continue                                      # the bottom of the basin, or what already lies in it
                    L, b = L + np.diag((0, 0, tight ** -2)), b + np.array((0, 0, (table + up) * tight ** -2))
                C = np.linalg.inv(L)
                out.append((C @ b, math.sqrt(np.linalg.eigvalsh(C[:2, :2])[-1]) + 0.01, t.votes, t.last))
        out.sort(key=lambda f: -f[2])
        if cls == "sink" and len(out) > 1:
            one = [f for f in out if np.linalg.norm(f[0][:2] - out[0][0][:2]) < 0.45]
            n = sum(f[2] for f in one)
            out = [(sum(f[2] * f[0] for f in one) / n, min(f[1] for f in one), n, max(f[3] for f in one))] + [f for f in out if not any(f is o for o in one)]
        return out
