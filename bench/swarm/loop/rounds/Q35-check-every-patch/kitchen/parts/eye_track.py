"""One persistent 3D point: how sightings from many places are fused.

Contract
  Inputs   add(p, ray, depth, cam, n, score, tick): a sighting in world coordinates (m), with the camera's place and the front normal.
  Outputs  pos (m), votes (does it exist), doubt() (m, 1 sigma along its front normal), normal(), dump(tick): the dict that is published.
  When     Made and fed by `eye_sightings.py`, one add per frame that shows it.
  Failure  doubt() is 1.0 while there is no normal.
  Used by  `eye_sightings.py` (matching, merging), `eye_answers.py` (publishing).
  Numbers  FADE (share), STILL, CELL (m); noise_along: depth error (m) at a distance (m); 0.012 + 0.016 * depth: error across the ray (m).
"""
import math


def noise_along(depth):
    return 0.03 + 0.10 * depth


def solve_sym(m, v):
    """x = M^-1 v for symmetric M = (xx, xy, xz, yy, yz, zz)"""
    a, b, c, d, e, f = m
    A, B, C = d * f - e * e, c * e - b * f, b * e - c * d
    det = a * A + b * B + c * C
    D, E, F = a * f - c * c, b * c - a * e, a * d - b * b
    return ((A * v[0] + B * v[1] + C * v[2]) / det, (B * v[0] + D * v[1] + E * v[2]) / det, (C * v[0] + E * v[1] + F * v[2]) / det)


class Track:
    """Static 3D point in information form: tight across each viewing ray, loose along it, so parallax fixes the depth."""
    FADE = 0.004           # forgetting per unit of new evidence bounds overconfidence
    STILL = 0.04           # views closer together than this share their errors
    CELL = 0.06            # viewpoints this close repeat the same depth error: the n-th visit is worth 1/n
    __slots__ = ("id", "cls", "info", "eta", "pos", "n", "votes", "gone", "born", "seen", "score", "views", "last", "mates", "side")

    def __init__(self, id, cls, tick):
        self.id, self.cls, self.born, self.seen = id, cls, tick, tick
        self.side = 0.0        # evidence of being the left (-) or right (+) handle of a pair: from in front that never changes
        self.mates = set()     # ids of the same class seen beside this one in a single frame: certainly other things
        self.info, self.eta, self.pos = [1e-6, 0, 0, 1e-6, 0, 1e-6], [0.0, 0.0, 0.0], (0.0, 0.0, 0.0)
        self.n, self.votes, self.gone, self.score, self.views, self.last = (0.0, 0.0), 0.0, 0, 0.0, [], None      # views: [place, visits]

    def add(self, p, ray, depth, cam, n, score, tick):
        fresh = self.last is None or math.dist(cam, self.last) > self.STILL
        w = (1.0 if fresh else 0.04) * min(1.0, score + 0.2)
        if fresh:
            self.last = cam
            cell = min(self.views, key=lambda v: math.dist(cam, v[0]), default=None)
            if cell is None or math.dist(cam, cell[0]) > self.CELL:
                cell = [cam, 0]
                self.views = (self.views + [cell])[-24:]
            cell[1] += 1
            place = w / cell[1]             # marching on the spot must not outvote the views that had parallax
        else:
            place = w / max(1, min(self.views, key=lambda v: math.dist(cam, v[0]))[1])
        across, along = place / (0.012 + 0.016 * depth) ** 2, place / (3.0 * noise_along(depth)) ** 2     # depth errors repeat from view to view: no averaging them away
        k = along - across
        x, y, z = ray
        add = (across + k * x * x, k * x * y, k * x * z, across + k * y * y, k * y * z, across + k * z * z)
        f = 1.0 - self.FADE * place
        self.info = [f * a + b for a, b in zip(self.info, add)]
        a, b, c, d, e, g = add
        q = (a * p[0] + b * p[1] + c * p[2], b * p[0] + d * p[1] + e * p[2], c * p[0] + e * p[1] + g * p[2])
        self.eta = [f * s + t for s, t in zip(self.eta, q)]
        self.pos = solve_sym(self.info, self.eta)
        self.n = (self.n[0] * 0.98 + n[0] * w, self.n[1] * 0.98 + n[1] * w)
        self.votes += w if fresh else 0.25 * score      # votes: does it exist. doubt(): how well is it placed
        self.score += 0.2 * (score - self.score)
        self.gone, self.seen = 0, tick

    def differs(self, other):
        """squared Mahalanobis distance between two tracks, each with its own uncertainty along the line joining them"""
        d = [p - q for p, q in zip(self.pos, other.pos)]
        # d' (A^-1 + B^-1)^-1 d = d' A (A + B)^-1 B d
        def mul(m, v):
            return (m[0] * v[0] + m[1] * v[1] + m[2] * v[2], m[1] * v[0] + m[3] * v[1] + m[4] * v[2], m[2] * v[0] + m[4] * v[1] + m[5] * v[2])
        u = solve_sym([p + q for p, q in zip(self.info, other.info)], mul(other.info, d))
        return sum(p * q for p, q in zip(mul(self.info, d), u))

    def absorb(self, other):
        self.info = [p + q for p, q in zip(self.info, other.info)]
        self.eta = [p + q for p, q in zip(self.eta, other.eta)]
        self.pos = solve_sym(self.info, self.eta)
        self.n = (self.n[0] + other.n[0], self.n[1] + other.n[1])
        self.votes += other.votes
        self.mates |= other.mates
        self.side += other.side
        self.views = (self.views + other.views)[-24:]
        self.gone, self.seen, self.born = min(self.gone, other.gone), max(self.seen, other.seen), min(self.born, other.born)

    def normal(self):
        """unit horizontal direction the front faces (out of the fixture)"""
        s = math.hypot(*self.n)
        return (self.n[0] / s, self.n[1] / s) if s > 1e-6 else (0.0, 0.0)

    def sigma(self, d):
        x = solve_sym(self.info, d)
        return math.sqrt(max(0.0, d[0] * x[0] + d[1] * x[1] + d[2] * x[2]))

    def doubt(self):
        """1-sigma depth uncertainty (m) along the front normal, with a floor for what the detector gets wrong every time"""
        n = self.normal()
        return math.hypot(0.010, self.sigma((n[0], n[1], 0.0))) if n != (0.0, 0.0) else 1.0

    def dump(self, tick):
        n, p = self.normal(), self.pos
        return {"id": self.id, "cls": self.cls, "x": round(p[0], 4), "y": round(p[1], 4), "z": round(p[2], 4), "nx": round(n[0], 3),
                "ny": round(n[1], 3), "votes": round(self.votes, 2), "doubt": round(self.doubt(), 4), "score": round(self.score, 2), "age": tick - self.seen}
