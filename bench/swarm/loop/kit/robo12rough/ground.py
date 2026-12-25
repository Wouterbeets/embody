"""The floor of robo12, version 5: hills, bumps, and on some routes one edge. The same seed gives the same floor."""
import math
import random
import re

import mujoco
import numpy as np

CELL = .08              # m between two points of the height field, so an edge rises within 8 cm. At 5 cm a foot reaches the engine's limit of 50 contacts
SLOPE = 8.              # degrees, the steepest place of the steepest hills. Gentle ground is drawn more often than rough: half of the draws stay below a quarter
BUMP = .03              # m, the highest bump or deepest dip, drawn the same way
EDGE = .05              # m, up or down
EDGE_SHARE = .5         # of the routes
LEVEL = 2., 6.          # m from the start: level up to the first, all of the relief from the second
MARGIN = 10.            # m of floor on every side of the route
REACH = 150.            # m of route that has floor


class Ground:
    def __init__(self, seed, route, slope=None, bump=None, edge=None):
        """Strengths are drawn unless they are given: degrees, m, and m (0 for no edge)."""
        r = random.Random(f"ground:{seed}")
        drawn = SLOPE * r.random() ** 2, BUMP * r.random() ** 2, r.choice((-EDGE, EDGE)) if r.random() < EDGE_SHARE else 0.
        self.slope, self.bump, self.edge = (d if g is None else g for d, g in zip(drawn, (slope, bump, edge)))
        self.edge_x = r.uniform(12, 50)
        pts, far = [route[0]], 0.
        for a, b in zip(route, route[1:]):
            pts.append(b)
            far += math.dist(a, b)
            if far > REACH:
                break
        low, high = np.min(pts, 0) - MARGIN, np.max(pts, 0) + MARGIN
        self.n = [int(math.ceil((b - a) / CELL)) + 1 for a, b in zip(low, high)]
        self.low = low
        x, y = (a + CELL * np.arange(n) for a, n in zip(low, self.n))
        self.z = self._waves(r, x, y, 3, (14, 30), slope=math.tan(math.radians(self.slope))) + self._waves(r, x, y, 12, (.6, 2.), height=self.bump)
        self.z = (self.z + self.edge * (x >= self.edge_x)) * np.clip((x - LEVEL[0]) / (LEVEL[1] - LEVEL[0]), 0, 1)
        self.bottom, self.top = float(self.z.min()), float(self.z.max())

    @staticmethod
    def _waves(r, x, y, n, length, slope=None, height=None):
        """A sum of plane waves in random directions, scaled to its steepest or its highest place. One row per y."""
        z = np.zeros((len(y), len(x)))
        for _ in range(n):
            k, way, phase = 2 * math.pi / r.uniform(*length), r.uniform(0, math.pi), r.uniform(0, 2 * math.pi)
            a, b = k * math.cos(way) * x + phase, k * math.sin(way) * y
            z += (np.outer(np.cos(b), np.sin(a)) + np.outer(np.sin(b), np.cos(a))) / (k if slope is not None else 1)
        if slope is None:
            return z * (height / np.abs(z).max())
        up, along = np.gradient(z, CELL)
        return z * (slope / np.hypot(up, along).max())

    def at(self, x, y):
        """Height under a point, m."""
        i, j = (min(max((p - a) / CELL, 0.), n - 1.001) for p, a, n in zip((x, y), self.low, self.n))
        a, b = int(i), int(j)
        i, j, z = i - a, j - b, self.z
        return float((z[b, a] * (1 - i) + z[b, a + 1] * i) * (1 - j) + (z[b + 1, a] * (1 - i) + z[b + 1, a + 1] * i) * j)

    def xml(self, model):
        """The robot's world with this floor instead of the plane, under the same name."""
        nx, ny = self.n
        size = f"{(nx - 1) * CELL / 2} {(ny - 1) * CELL / 2} {max(self.top - self.bottom, 1e-3)} 1"
        cx, cy = (a + (n - 1) * CELL / 2 for a, n in zip(self.low, self.n))
        floor = f'<geom name="floor" type="hfield" hfield="ground" pos="{cx} {cy} {self.bottom}" conaffinity="1" condim="3" material="MatPlane"/>'
        out, hits = re.subn(r'<geom [^>]*name="floor"[^>]*type="plane"[^>]*/>', floor, model)
        if hits != 1:
            raise ValueError("the robot's model has changed: no plane called floor")
        return out.replace("<asset>", f'<asset><hfield name="ground" nrow="{ny}" ncol="{nx}" size="{size}"/>', 1)

    def fill(self, model):
        model.opt.disableflags |= mujoco.mjtDisableBit.mjDSBL_NATIVECCD        # the default solver loses a heel as soon as the sole tilts by a third of a degree
        model.hfield_data[:] = ((self.z - self.bottom) / max(self.top - self.bottom, 1e-3)).ravel()
