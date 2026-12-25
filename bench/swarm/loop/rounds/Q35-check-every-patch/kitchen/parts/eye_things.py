"""Loose objects on the worktop, by crossing lines of sight.

Contract
  Inputs   add(C, rays, tick): camera place and the (unit ray, range in m, score) of every "object" detection of one frame, from `eye_sightings.py`.
  Outputs  dump(tick): list of dicts like a track's, class "object", ids from 100001 on, doubt in m.
  When     Solved afresh after a frame, one slice per think(), called by `vision.py` on ticks without a new frame.
  Failure  A thing needs at least 3 sightings; fewer leave `found` without it. forget() drops one thing or everything.
  Used by  `eye_answers.py` (view, things_moved, forget); through it `pickplace_find.py`.
  Numbers  as noted at the class head: CELL (m), TOL (rad), SHORT, ALONG (shares), DEPTH (ln), PER, KEEP, TRIES, MOST (counts).
"""
import math
import random

from eye_track import solve_sym


class Things:
    """Loose objects, by crossing lines of sight. The net reads far ones 10-25 % too near, so fusing its depth leaves phantoms hanging in
    front of the real thing. Here every sighting must be explained by some point: the point that explains most of them wins, takes its
    sightings away, and the rest look for the next one. Solved afresh after every frame, a slice per tick, so nothing old lingers."""
    CELL, PER, KEEP = 0.05, 8, 60       # m: views closer than this are one place; frames kept per place, and in all
    TOL, SHORT, DEPTH = 0.022, 0.90, 0.45       # rad a sighting may miss its point by; the net's usual depth / true depth, and how far (ln) it strays
    TRIES, MOST = 24, 6                 # guesses per thing, things
    ALONG = 0.45                        # share of the distance the net's depth is good for, 1 sigma

    def __init__(self):
        self.shots, self.found, self.job, self.dice, self.ids = [], [], None, random.Random(1), 0

    def add(self, C, rays, tick):
        """rays: [(unit ray, net range, score)] of one frame"""
        if not rays:
            return
        cell = tuple(round(c / self.CELL) for c in C)
        same = [s for s in self.shots if s[0] == cell]
        if len(same) >= self.PER:
            self.shots.remove(same[0])
        elif len(self.shots) >= self.KEEP:          # full: the most crowded view gives up its oldest frame, or a walk along the counter wipes out what was seen at the other end
            view = [s[3] for s in self.shots]
            self.shots.pop(view.index(max(view, key=view.count)))
        x, y = (sum(r[0][k] for r in rays) for k in (0, 1))
        view = round(C[0] / 0.2), round(C[1] / 0.2), round(math.atan2(y, x) / (math.pi / 4)) % 8      # roughly from where, and which way
        self.shots.append((cell, tick, [(C, *r) for r in rays], view))
        if self.job is None:
            self.job = self._solve()

    def think(self):
        if self.job is not None and next(self.job, True):
            self.job = None

    def _fits(self, p, o):
        """-> (0..1 how well this sighting is explained by a thing at p, distance)"""
        C, (rx, ry, rz), r, _ = o
        x, y, z = p[0] - C[0], p[1] - C[1], p[2] - C[2]
        a = x * rx + y * ry + z * rz
        if a < 0.15:
            return 0.0, a
        e = (x * x + y * y + z * z - a * a) / (a * a * self.TOL * self.TOL)
        if e >= 1.0:
            return 0.0, a
        k = math.log(r / (self.SHORT * a)) / self.DEPTH
        return (1.0 - e) * max(0.0, 1.0 - k * k), a

    def _guess(self, L):
        o = self.dice.choice(L)
        q = self.dice.choice(L)
        (A, u, r, *_), (B, v, *_) = o[0], q[0]
        w = [a - b for a, b in zip(A, B)]
        uv, uw, vw = (sum(a * b for a, b in zip(*e)) for e in ((u, v), (u, w), (v, w)))
        den = 1.0 - uv * uv
        if den > 0.01:
            s, t = (uv * vw - uw) / den, (vw - uv * uw) / den
            if s > 0.2 and t > 0.2:
                return [(a + s * b + c + t * d) / 2 for a, b, c, d in zip(A, u, B, v)]
        return [a + b * r / self.SHORT for a, b in zip(A, u)]

    def _cross(self, p, L):
        """One step of the robust fit -> (point, information): sightings that miss it count less, repeats from one place count once."""
        m, v = [1e-6, 0, 0, 1e-6, 0, 1e-6], [0.0, 0.0, 0.0]
        for o, share in L:
            f, a = self._fits(p, o)
            if f > 0.0:
                C, (x, y, z), r, _ = o
                c = f * share / (0.012 * a + 0.004) ** 2
                g = f * share / (self.ALONG * a) ** 2
                k, s = g - c, r / self.SHORT
                q = [C[0] + s * x, C[1] + s * y, C[2] + s * z]
                h = (c + k * x * x, k * x * y, k * x * z, c + k * y * y, k * y * z, c + k * z * z)
                m = [i + j for i, j in zip(m, h)]
                v[0] += h[0] * q[0] + h[1] * q[1] + h[2] * q[2]
                v[1] += h[1] * q[0] + h[3] * q[1] + h[4] * q[2]
                v[2] += h[2] * q[0] + h[4] * q[1] + h[5] * q[2]
        return list(solve_sym(m, v)), m

    def _solve(self):
        many = {}
        for cell, *_ in self.shots:
            many[cell] = many.get(cell, 0) + 1
        left, out = [(o, o[3] / many[cell]) for cell, _, rays, _ in self.shots for o in rays], []      # each place has one vote, however long we stood there
        old = [t["p"] for t in self.found]
        while len(left) >= 3 and len(out) < self.MOST:
            best, top = None, 0.0
            for i in range(len(old) + self.TRIES):
                p = old[i] if i < len(old) else self._guess(left)
                n = sum(self._fits(p, o)[0] * share for o, share in left)
                if n > top:
                    best, top = p, n
                yield False
            if best is None:
                break
            for _ in range(4):
                best, info = self._cross(best, left)
                yield False
            mine = [self._fits(best, o)[0] > 0.0 for o, _ in left]
            if sum(mine) < 3:
                break
            out.append({"p": best, "info": info, "votes": sum(o[3] for (o, _), k in zip(left, mine) if k)})
            # what passes close by belongs to it too: a thing is wider than its middle
            left = [e for e in left if self._near(best, e[0]) > 2.0 * self.TOL]
            yield False
        for t in out:                               # a thing keeps its number while it stays put
            t["id"] = next((o["id"] for o in self.found if math.dist(o["p"], t["p"]) < 0.08 and all(o["id"] != k.get("id") for k in out)), None)
            if t["id"] is None:
                self.ids += 1
                t["id"] = 100000 + self.ids
        self.found = out
        yield True

    @staticmethod
    def _near(p, o):
        """angle (rad) between a sighting and a point"""
        d = [a - b for a, b in zip(p, o[0])]
        a = sum(x * y for x, y in zip(d, o[1]))
        return math.sqrt(max(0.0, sum(x * x for x in d) - a * a)) / a if a > 0.15 else 9.0

    def dump(self, tick):
        out = []
        for t in self.found:
            a, b, c = solve_sym(t["info"], (1, 0, 0)), solve_sym(t["info"], (0, 1, 0)), t["p"]
            half, diff = (a[0] + b[1]) / 2, (a[0] - b[1]) / 2       # the worst horizontal direction: we may face any way
            doubt = math.hypot(0.010, math.sqrt(max(0.0, half + math.hypot(diff, a[1]))))
            out.append({"id": t["id"], "cls": "object", "x": round(c[0], 4), "y": round(c[1], 4), "z": round(c[2], 4), "nx": 0.0, "ny": 0.0,
                        "votes": round(t["votes"], 2), "doubt": round(doubt, 4), "score": 1.0, "age": tick - self.shots[-1][1] if self.shots else 0})
        return out

    def forget(self, id=None):
        """a point the hand has disproved, or (no id) everything: a hand has been among them"""
        p = next((t["p"] for t in self.found if t["id"] == id), None)
        if id is None or p is not None:
            self.shots = [] if id is None else [(c, t, k, v) for c, t, rays, v in self.shots if (k := [o for o in rays if self._near(p, o) > 2.0 * self.TOL])]
            self.found, self.job = [t for t in self.found if id is not None and t["id"] != id], None
