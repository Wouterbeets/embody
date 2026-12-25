"""Where the counter or fixture front stands, from the ring of eight range rays.

Contract
  Inputs   add(x, y, ring): pelvis place (m) and the eight clearances (m), from `vision.py` when the robot stands upright.
  Outputs  fit(fx, fy, near, width, square): (offset of the front along (fx, fy) in m, sigma in m) or None.
  When     Fed once per new camera frame; asked by `pickplace_find.py`. The last 480 hits are kept, emptied at a new scene.
  Failure  None below 5 agreeing hits.
  Used by  `pickplace_find.counter`.
  Numbers  2.95 m (longer is no hit), 0.025 m band, 5 hits, 480 kept.
"""
import math
from collections import deque


class FrontRange:
    """Where the worktop/fixture face stands, from the waist-high clearance ring (hits in world coordinates)."""

    def __init__(self):
        self.hits = deque(maxlen=480)

    def add(self, x, y, ring):
        for k, r in enumerate(ring):
            if r < 2.95:
                c, s = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
                self.hits.append((x + r * c, y + r * s, c, s))

    def fit(self, fx, fy, near=None, width=0.40, square=0.98):
        """Densest 2.5 cm band of offsets p.(fx, fy): one stray close ray cannot move it. None below 5 agreeing hits."""
        v = sorted(x * fx + y * fy for x, y, c, s in self.hits if c * fx + s * fy > square
                   and (near is None or abs((y - near[1]) * fx - (x - near[0]) * fy) < width))
        best, i = (0, 0), 0
        for j in range(len(v)):
            while v[j] - v[i] > 0.025:
                i += 1
            if j - i + 1 > best[1] - best[0]:
                best = (i, j + 1)
        band = v[best[0]:best[1]]
        if len(band) < 5:
            return None
        m = sum(band) / len(band)
        return m, max(0.004, math.sqrt(sum((a - m) ** 2 for a in band) / len(band)))
