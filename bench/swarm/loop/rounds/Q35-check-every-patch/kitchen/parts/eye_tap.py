"""One sink's lever or one coffee machine's start button, by vote.

Contract
  Inputs   add(C, ray, r, score, n): camera place, unit ray, range (m), score and front normal of one sighting, from `eye_sightings.py`.
  Outputs  answer(): (x, y, z) in m, or None while the rays do not agree; sure(): enough rays that agree well enough.
  When     think() weighs one guess per call, called by `vision.py` on ticks without a new frame.
  Failure  answer() is None with fewer than ENOUGH rays or a mean vote of AGREE or less.
  Used by  `eye_answers.view` puts the answer in place of the track's position and raises the doubt of an unsure coffee button to VAGUE.
  Numbers  as noted at the class head: GAP, NEAR (m), TOL (rad), PILLAR, LOWER, AGREE, SURE (votes), KEEP, ENOUGH (rays), VAGUE (m).
"""
import math
import random


class Tap:
    """One sink's lever or one coffee machine's start button, by vote instead of by average. The detector takes the pillar a few cm beside a thin lever for the lever about
    every third frame, and rays to two different things cross 10 cm off in depth. So: which point, with a pillar beside it at the same
    depth and height, explains the most rays? One guess is weighed per call, so the vote costs a fraction of a tick."""
    GAP, PILLAR, TOL, DEEP, KEEP, NEAR = (0.035, 0.10), 0.8, 0.02, 6.0, 96, 0.6    # pillar left of the lever (m), its vote, rad, how much a ray's own depth counts, rays kept, m to the same sink
    LOWER = 0.85                                                       # of two buttons one above the other the upper one starts the machine: the vote of a ray to the lower one
    ENOUGH, AGREE = 10, 0.12                                           # rays before it speaks, mean vote per ray
    SURE, VAGUE = (20, 0.15), 0.06                                     # the same before it is trusted, and the doubt (m) until then

    def __init__(self, at, cls="faucet"):
        self.at, self.cls, self.rays, self.best, self.dice, self.right = at, cls, [], None, random.Random(1), None
        self.stacked = 0            # frames that showed two buttons one above the other, less those that showed two side by side
        if cls == "coffee":
            self.DEEP = 2.0         # the detector reads these 10 % near in one kitchen and 40 % far in another

    def add(self, C, ray, r, score, n):
        """n: outward front normal of the sighting"""
        if math.hypot(*n) > 0.5:
            a = round(math.atan2(n[1], n[0]) / (math.pi / 2)) * (math.pi / 2)
            right = (-round(math.sin(a)), round(math.cos(a)))
            if right != self.right:
                self.right, self.best = right, None
        self.rays.append((C, ray, r, score))
        if len(self.rays) > self.KEEP:              # the most crowded viewpoint gives up its oldest ray
            cell = [tuple(int(c // 0.05) for c in o[0]) for o in self.rays]
            full = max(set(cell), key=cell.count)
            self.rays.pop(cell.index(full))
        if self.best:
            self.best = (self.vote(*self.best[1:]), *self.best[1:])

    def _fits(self, x, y, z, o):
        C, (rx, ry, rz), r, _ = o
        x, y, z = x - C[0], y - C[1], z - C[2]
        a = x * rx + y * ry + z * rz
        if a < 0.1:
            return 0.0
        e = (x * x + y * y + z * z - a * a) / (a * a * self.TOL * self.TOL)
        return (1.0 - e) * max(0.0, 1.0 - self.DEEP * (r / a - 1.0) ** 2) if e < 1.0 else 0.0

    def vote(self, p, gap):
        (x, y, z), (rx, ry), s, stacked = p, self.right, 0.0, self.cls == "coffee" and self.stacked >= 0
        for o in self.rays:
            f = max(self._fits(x, y, z, o) * o[3], 0.5 * self.PILLAR * self._fits(x - gap * rx, y - gap * ry, z, o))
            s += max(f, self.LOWER * self._fits(x, y, z - gap, o) * o[3]) if stacked else f
        return s

    def think(self):
        if self.right is None or len(self.rays) < self.ENOUGH:
            return
        R = self.dice
        if self.best and R.random() < 0.5:          # polish the best guess, or cross two rays for a new one
            p, w = [v + R.gauss(0, 0.012) for v in self.best[1]], R.choice((0.3, 1.0))
            p = [a + w * (b - a) for a, b in zip(self.best[1], p)]
            gap = max(self.GAP[0], min(self.GAP[1], self.best[2] + R.gauss(0, 0.005)))
        else:
            (A, u, *_), (B, v, *_) = R.choice(self.rays), R.choice(self.rays)
            w = [a - b for a, b in zip(A, B)]
            uv, uw, vw = (sum(a * b for a, b in zip(*e)) for e in ((u, v), (u, w), (v, w)))
            den = 1.0 - uv * uv
            if den < 0.003:
                return
            s, t = (uv * vw - uw) / den, (vw - uv * uw) / den
            if s < 0.2 or t < 0.2:
                return
            p, gap = [(a + s * b + c + t * d) / 2 for a, b, c, d in zip(A, u, B, v)], 0.065
        s = self.vote(p, gap)
        if self.best is None or s > self.best[0]:
            self.best = (s, p, gap)

    def answer(self):
        """-> (x, y, z), or None while the rays do not agree on anything"""
        b = self.best
        return b[1] if b and len(self.rays) >= self.ENOUGH and b[0] > self.AGREE * len(self.rays) else None

    def sure(self):
        return self.best is not None and len(self.rays) >= self.SURE[0] and self.best[0] > self.SURE[1] * len(self.rays)
