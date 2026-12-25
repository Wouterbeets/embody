"""Eyes: head-camera keypoints -> persistent 3D world tracks. Pure stdlib + libeye_net.so (own thread, never blocks).

Frames are paired with poses by the retina sequence number: the wire state that first carries a new
`retina.seq` was sampled on the very tick that frame was rendered, so its pose IS the capture pose.
No clock estimate, no latency calibration, and pipeline delay of any length is harmless.

    eye = Eye(ctx); eye.observe(state)      -> state["derived"]["tracks"]
    eye.find("drawer", near=(x, y, z))      -> tracks, nearest (or most trusted) first
    eye.front.fit(fx, fy, near=(x, y))      -> (offset along (fx, fy), sigma) | None
"""
import itertools
import ctypes
import math
import os
import random
import threading
from collections import deque

from panel import Panel
from robot_core import Kin, mat_mul, mat_vec as rot, quat_mat

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ("drawer", "door", "appliance", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")
CAM_POS = (0.0576235, 0.01753, 0.42987)                       # head camera in the torso frame
CAM_QUAT = (0.65925249, 0.25570717, -0.25570717, -0.65925249)
FOCAL, CX, CY, W, H = 120.0 / math.tan(math.radians(89.2411275) / 2), 160.0, 120.0, 320, 240
MAXK, REC = 48, 9


CAM_ROT = quat_mat(CAM_QUAT)


class Camera:
    """Head-camera pose in the world for one body state (MuJoCo convention: looks along -z, +y up)."""
    __slots__ = ("R", "C")

    def __init__(self, kin):
        self.C = tuple(kin.point("torso", CAM_POS))
        self.R = mat_mul(kin.rot("torso"), CAM_ROT)

    def project(self, p):
        """-> (u, v, depth along the optical axis) or None behind the lens"""
        d = (p[0] - self.C[0], p[1] - self.C[1], p[2] - self.C[2])
        R = self.R
        x, y, z = (R[0][j] * d[0] + R[1][j] * d[1] + R[2][j] * d[2] for j in range(3))
        return None if z > -0.05 else (CX - FOCAL * x / z, CY + FOCAL * y / z, -z)

    def ray(self, u, v):
        """-> unit world ray through a pixel, and ray length per metre of optical depth"""
        d = ((u - CX) / FOCAL, (CY - v) / FOCAL, -1.0)
        n = math.sqrt(d[0] * d[0] + d[1] * d[1] + 1.0)
        r = rot(self.R, d)
        return (r[0] / n, r[1] / n, r[2] / n), n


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


def noise_along(depth):
    return 0.03 + 0.10 * depth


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


class Net:
    """ctypes handle on the detector thread; loads off the control thread so the first tick is never late."""

    def __init__(self, path, weights=os.path.join(HERE, "eye_net.bin")):
        self.h, self.error = None, ""
        self.n, self.ms = ctypes.c_int(0), ctypes.c_float(0)
        self.rec, self.own = (ctypes.c_float * (MAXK * REC))(), (ctypes.c_uint8 * 4800)()
        threading.Thread(target=self._open, args=(path, weights), name="eye-open", daemon=True).start()

    def _open(self, path, weights):
        try:
            L = ctypes.CDLL(os.path.join(HERE, "libeye_net.so"))
            L.eye_create.restype, L.eye_create.argtypes = ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_char_p]
            L.eye_get.restype = ctypes.c_uint64
            L.eye_get.argtypes = [ctypes.c_void_p, ctypes.c_uint64] + [ctypes.c_void_p] * 4
            L.eye_destroy.argtypes = [ctypes.c_void_p]
            h = L.eye_create(weights.encode(), path.encode())
            if h:
                self.L, self.h = L, h
            else:
                self.error = "eye_create failed"
        except (OSError, AttributeError) as err:
            self.error = str(err)

    def get(self, after):
        """-> (seq, [(cls, score, u, v, depth, n_cam, on_body)], own) or None"""
        if not self.h:
            return None
        s = self.L.eye_get(self.h, after, ctypes.byref(self.n), self.rec, self.own, ctypes.byref(self.ms))
        if not s:
            return None
        r = self.rec[:self.n.value * REC]
        return s, [(int(r[i]), r[i + 1], r[i + 2], r[i + 3], r[i + 4], (r[i + 5], r[i + 6], r[i + 7]), r[i + 8] > 0) for i in range(0, len(r), REC)], bytes(self.own)

    def close(self):
        h, self.h = self.h, None
        if h:
            self.L.eye_destroy(h)


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


class Gaze:
    """Moves the camera with the waist while the feet stay: leaning back lifts the view above 1.2 m, swaying gives parallax.
    A rung that wants to look calls ask() every tick; when it stops asking, the waist returns before anyone walks on."""
    BACK, SWAY, RAMP, PERIOD = -0.34, 0.20, 400, 1200          # rad (gravity adds ~0.08 to the lean), rad, ticks, ticks
    TIER = 2.2                                                 # above navigation, below a reaching hand

    def __init__(self, ctx):
        self.ctx = ctx
        self.reset()

    def reset(self):
        self.level, self.t, self.base, self.pitch, self.want, self.home = 0.0, 0, None, 0.0, False, False

    def ask(self, high):
        """high: look at things above the camera. Returns True once a full sway has been seen."""
        self.want = True
        if self.level == 0.0:
            self.pitch = self.BACK if high else -0.05
        return self.t >= self.RAMP + self.PERIOD

    def propose(self, state):
        want, self.want = self.want, False
        body, d = self.ctx.balance, state["derived"]
        if body is None or d["down"] or not body.free(state):
            self.reset()
            return None
        if not want and self.level == 0.0:
            return None
        if self.base is None:
            self.base = list(state["motors"]["q"][12:29])
        self.level = max(0.0, min(1.0, self.level + (1.0 if want else -1.0) / self.RAMP))
        self.t += 1
        k, up = ease(self.level), list(self.base)
        up[0], up[2] = up[0] * (1 - k), up[2] * (1 - k) + self.pitch * k
        up[1] = up[1] * (1 - k) + k * self.SWAY * math.sin(2 * math.pi * self.t / self.PERIOD)
        act = body.act(state, body.stand(state, up))
        if self.level == 0.0:
            self.reset()
            self.home = True
        return {"gaze": {"act": act, "expect": {"derived.gaze_home": True}, "within": 6000, "want": 0.8,
                         "role": "look", "tier": self.TIER}}


class Eye:
    SOLO = {"faucet", "spout"}
    VOTED = {"faucet", "coffee"}                                # small parts with a look-alike a few cm beside them: see Tap
    TWINS = {"door": (0.04, 0.16), "coffee": (0.04, 0.10)}      # classes whose parts come side by side and look alike: how far apart (m)
    VIEWS, BARE, ON_IT = 8, 5, 10.0     # latest views of a closed handle's place that count, how many in a row without it mean its door is open, px a sighting may be off
    RIM = 20               # px from the edge of the picture within which a microwave's button counts for little (K16: 7 pictures in a row named the stop button start)
    PLACED = 0.06          # m of doubt below which a handle's place tells which half of a pair it is
    GATE = 9.0             # squared Mahalanobis distance (2 across + 1 along)

    def __init__(self, ctx=None, retina=None):
        self.gaze = Gaze(ctx) if ctx else None
        self.path = retina or os.environ.get("RETINA_PATH")
        self.net = Net(self.path) if self.path else None
        self.front, self.ring = FrontRange(), deque(maxlen=32)    # (seq, tick, Camera | None)
        self.seq = self.done = 0
        self.tick, self.wait = None, 0
        self.frames = self.lost = 0
        self.own = bytes(4800)
        self.reset()

    def reset(self, reason="episode"):
        """a new scene empties the map; a telemetry fault does not (frames without a sure pose are dropped anyway)"""
        if reason == "episode":
            self.tracks, self.next_id, self.out, self.taps, self.things = [], 1, [], [], Things()
            self.sights, self.panels = deque(maxlen=400), {}        # every sighting of a microwave's parts, and what they say together: see panel.py
            self.front.hits.clear()
            self.ring.clear()
            self.glimpses = deque(maxlen=64)                    # (camera, pixels of cabinet handles, own body) of the latest frames
        if self.gaze:
            self.gaze.reset()

    def propose(self, state):
        return self.gaze.propose(state) if self.gaze else None

    def look(self, high=False):
        """Ask for a waist gaze this tick; True once it has shown everything it can from here."""
        return self.gaze.ask(high) if self.gaze else True

    # -- per tick ---------------------------------------------------------------------------------
    def observe(self, state):
        tick, ret = state.get("tick", 0), state.get("retina") or {}
        if self.net is None or (self.net.error and tick >= self.wait):
            self.wait = tick + 1000
            if self.path or ret.get("path"):
                self.net = Net(self.path or ret["path"])
        seq = ret.get("seq", 0)
        if seq != self.seq:
            self._capture(state, tick, seq)
        self.tick = tick
        got = self.net.get(self.done) if self.net else None
        if got:
            self.done = got[0]
            shot = next((c for s, _, c in self.ring if s == got[0]), None)
            if shot is None:
                self.lost += 1
            else:
                self.frames += 1
                self.own = got[2]
                self.see(got[1], shot, tick)
            self.out = self.view(tick)
        elif self.taps:
            self.taps[tick % len(self.taps)].think()
        if not got:
            self.things.think()
        for p in self.panels.values():
            p.think()
        d = state.setdefault("derived", {})
        d["tracks"] = self.out
        if self.gaze:
            d["gaze_home"], self.gaze.home = self.gaze.home, False      # true for the one tick after the waist is back

    def _capture(self, state, tick, seq):
        whole = self.tick is not None and tick == self.tick + 1 and seq == self.seq + 1
        self.seq = seq
        b, m, sp = state["body"], state["motors"], state.get("spatial") or {}
        p, q = b["pelvis_pos"], b["pelvis_quat"]
        steady = b.get("upright", 0) > 0.80 and p[2] > 0.50 and b.get("valid", True)
        # a skipped state line means the pose may be a few ticks newer than the frame: do not use it
        self.ring.append((seq, tick, Camera(Kin(m["q"], q, p)) if whole and steady else None))
        if whole and steady and b.get("upright", 0) > 0.95 and sp.get("clearance_8"):
            self.front.add(p[0], p[1], sp["clearance_8"])

    # -- per frame --------------------------------------------------------------------------------
    def see(self, dets, cam, tick):
        C, obs = cam.C, []
        self.glimpses.append((cam, [(d[2], d[3]) for d in dets if CLASSES[d[0]] == "door"], self.own))
        for c, score, u, v, depth, nc, on_body in dets:
            if on_body or not (0 <= u < W and 0 <= v < H) or not 0.1 < depth < 3.5:
                continue
            ray, k = cam.ray(u, v)
            r = depth * k
            n = rot(cam.R, nc)
            obs.append((CLASSES[c], score, tuple(C[i] + r * ray[i] for i in range(3)), ray, r, (n[0], n[1]), u, v))
        for o in obs:
            if o[0].startswith("mw_") and o[1] > 0.25:
                rim = min(o[6], W - o[6], o[7], H - o[7]) < self.RIM        # half out of the picture, start and stop look alike
                self.sights.append((o[0], C, o[3], o[4], o[1] * (0.15 if rim else 1.0)))
                for p in self.panels.values():
                    p.add(*self.sights[-1])
            if o[0] in self.VOTED:
                self._tap(o[2], o[0]).add(C, o[3], o[4], o[1], o[5])
        for a, b in itertools.combinations([o for o in obs if o[0] == "coffee"], 2):
            du, dv, (near, far) = abs(a[6] - b[6]), abs(a[7] - b[7]), self.TWINS["coffee"]
            if near < math.hypot(du, dv) * 0.5 * (a[4] + b[4]) / FOCAL < far:
                self._tap(a[2], a[0]).stacked += (dv > 2 * du) - (du > 2 * dv)
        self.things.add(C, [(o[3], o[4], o[1]) for o in obs if o[0] == "object" and o[1] > 0.3], tick)
        obs = self._one_each([o for o in obs if o[0] != "object"])
        sides, unclear, spared = self._sides(obs), set(), set()
        pairs = []
        for i, (cls, score, p, ray, r, n, u, v) in enumerate(obs):
            for t in self.tracks:
                if t.cls != cls or sides[i] * t.side < 0:       # the left handle of a pair is never its right one
                    continue
                d = (p[0] - t.pos[0], p[1] - t.pos[1], p[2] - t.pos[2])
                a = d[0] * ray[0] + d[1] * ray[1] + d[2] * ray[2]
                x2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2] - a * a
                if x2 > 0.0225 or abs(a) > 0.6:
                    continue
                across, along = 0.012 + 0.012 * r, noise_along(r) + 0.02
                spread = t.sigma(ray)
                m = x2 / (across * across + 1e-4 * min(9.0, 9.0 / max(t.votes, 0.1)) + (0.15 * spread) ** 2) + a * a / (along * along + spread * spread)
                if m < self.GATE:
                    pairs.append((m, i, t))
            # one handle alone that fits both halves of a pair must not place either while their depth is still open
            both = [t for _, j, t in pairs if j == i and abs(t.side) > 0.5] if not sides[i] else ()
            if len({t.side > 0 for t in both}) == 2 and any(t.doubt() > self.PLACED for t in both):
                unclear.add(i)
                spared |= {t.id for t in both}
        pairs.sort(key=lambda e: e[0])
        used, hit = set(), set()
        for m, i, t in pairs:
            if i in used or i in unclear or t.id in hit:
                continue
            used.add(i)
            hit.add(t.id)
            _, score, p, ray, r, n, _, _ = obs[i]
            t.add(p, ray, r, C, n, score, tick)
            t.side += sides[i] * score
        for i, (cls, score, p, ray, r, n, _, _) in enumerate(obs):
            if i not in used and i not in unclear and score > 0.4:
                t = Track(self.next_id, cls, tick)
                self.next_id += 1
                t.add(p, ray, r, C, n, score, tick)
                t.side = sides[i] * score
                hit.add(t.id)
                self.tracks.append(t)
        for t in self.tracks:
            if t.id in hit:
                t.mates |= {o.id for o in self.tracks if o.cls == t.cls and o.id in hit and o is not t}
        for t in self.tracks:
            if t.id not in hit and t.id not in spared and self.expected(t, cam):
                t.gone += 1
        self.tracks = [t for t in self.tracks if t.gone < min(40, 5 + 3 * t.votes)]
        self._merge()

    @staticmethod
    def _sides(obs):
        """-1 / +1 for the left / right one of two twins side by side (a cabinet's handles, a coffee machine's start buttons), else 0.
        Seen from two places, the left one and the right one cross in a point in front of both that nothing else disproves."""
        out = [0] * len(obs)
        for i, a in enumerate(obs):
            near, far = Eye.TWINS.get(a[0], (0, 0))
            for b in obs[i + 1:] if far else ():
                k = 0.5 * (a[4] + b[4]) / FOCAL
                if b[0] == a[0] and near < abs(a[6] - b[6]) * k < far and abs(a[7] - b[7]) < 0.5 * abs(a[6] - b[6]):
                    j = obs.index(b, i + 1)
                    out[i], out[j] = (-1, 1) if a[6] < b[6] else (1, -1)
        return out

    def _tap(self, p, cls):
        tap = min((t for t in self.taps if t.cls == cls), key=lambda t: math.dist(t.at[:2], p[:2]), default=None)
        if tap is None or math.dist(tap.at[:2], p[:2]) > Tap.NEAR:
            tap = Tap(p, cls)
            self.taps = sorted(self.taps, key=lambda t: -len(t.rays))[:3] + [tap]       # a stray sighting makes way, not the real thing
        return tap

    @staticmethod
    def _one_each(obs):
        """A control panel has one start, one stop and one handle, and a pixel shows one of them: the best score wins.
        A sink has one faucet; two peaks on it in one frame would live on as two rival tracks."""
        out = []
        for o in sorted(obs, key=lambda o: -o[1]):
            if o[0] in Eye.SOLO and any(k[0] == o[0] and math.dist(k[2], o[2]) < 0.35 for k in out):
                continue
            if o[0].startswith("mw_") and any(
                    k[0] == o[0] and math.dist(k[2], o[2]) < 0.35 or k[0].startswith("mw_") and math.hypot(k[6] - o[6], k[7] - o[7]) < 4.0 for k in out):
                continue
            out.append(o)
        return out

    def expected(self, t, cam):
        """Should this frame have shown the track? Only if it was once seen from about here and no limb is in the way."""
        if not any(math.dist(cam.C, c) < 0.15 for c, _ in t.views):
            return False
        s = cam.project(t.pos)
        return s is not None and 20 < s[0] < W - 20 and 20 < s[1] < H - 20 and s[2] < 1.8 and not self.hides(s[0], s[1])

    def hides(self, u, v, own=None):
        """is the robot's own body drawn within one cell of this pixel (latest frame, or the one `own` came with)?"""
        x, y, own = int(u) >> 2, int(v) >> 2, own or self.own
        return any(own[j * 80 + i] for j in range(max(0, y - 1), min(60, y + 2)) for i in range(max(0, x - 1), min(80, x + 2)))

    def _merge(self):
        """Tracks of a class that agree within their own uncertainty are one thing: pool their evidence.
        A pair split along the viewing ray (one too near, one too far) joins; neighbours across the ray do not."""
        L, dead = sorted(self.tracks, key=lambda t: -t.votes), set()
        for i, a in enumerate(L):
            if a.id in dead:
                continue
            for b in L[i + 1:]:
                if b.cls != a.cls or b.id in dead or a.side * b.side < 0:
                    continue
                far = math.dist(a.pos, b.pos)
                # a young track is too vague to tell from its neighbour
                if far < 0.045 or far < 0.20 and b.id not in a.mates and a.id not in b.mates and b.votes >= 3.0 and a.differs(b) < 4.0:
                    a.absorb(b)
                    dead.add(b.id)
        if dead:
            self.tracks = [t for t in self.tracks if t.id not in dead]

    PROUD = {"mw_handle": 0.027, "mw_start": 0.0, "mw_stop": 0.0}      # how far each stands out of a microwave's front (m)

    def view(self, tick):
        """Published tracks. Handle and buttons of one microwave share a flat front, so they pool what they know of its depth;
        their depth errors have different signs. The doubt stays each track's own: pooling must not end the looking early."""
        out = [t.dump(tick) for t in self.tracks if t.votes >= 1.0]
        seen = [(t, t["x"], t["y"], t["z"], self.PROUD[t["cls"]]) for t in out if t["cls"] in self.PROUD and t["votes"] >= 3.0]
        for a, x, y, z, proud in seen:
            nx, ny, sw, s = a["nx"], a["ny"], 0.0, 0.0
            for b, bx, by, bz, other in seen:
                side = (by - y) * nx - (bx - x) * ny
                off = (bx - x) * nx + (by - y) * ny + proud - other      # where b says a should be, along a's normal
                if abs(side) < 0.30 and abs(bz - z) < 0.30 and abs(off) < 0.15:
                    w = 1.0 / b["doubt"] ** 2
                    sw, s = sw + w, s + w * off
            a["x"], a["y"] = round(x + nx * s / sw, 4), round(y + ny * s / sw, 4)
        told = []                   # one badly ranged sighting founds a second vote on the same thing: the one with more rays speaks for both
        for tap in sorted(self.taps, key=lambda t: -len(t.rays)):
            if any(cls == tap.cls and math.dist(tap.at[:2], q[:2]) < Tap.NEAR for cls, q in told):
                continue
            p = tap.answer()
            if tap.cls == "coffee" and not tap.sure():      # its track may be a point between two buttons, however sure it looks
                for t in out:
                    if t["cls"] == tap.cls and math.dist((t["x"], t["y"]), tap.at[:2]) < Tap.NEAR:
                        t["doubt"] = max(t["doubt"], Tap.VAGUE)
            if p is None:
                continue
            told.append((tap.cls, p))
            rivals = [t for t in out if t["cls"] == tap.cls and math.dist((t["x"], t["y"]), p[:2]) < 0.35]
            if rivals:                              # the tracks say how sure the looking was, the vote says where
                t = max(rivals, key=lambda t: t["votes"])
                t["x"], t["y"], t["z"] = (round(v, 4) for v in p)
                out = [o for o in out if o is t or o not in rivals]
        return out + self.things.dump(tick)

    # -- questions ----------------------------------------------------------------------------------
    def panel(self, ux, uy):
        """The microwave whose front is entered along (ux, uy): one Panel per direction, fed with everything seen so far"""
        key = round(ux), round(uy)
        if key not in self.panels:
            self.panels[key] = Panel(*key)
            for s in self.sights:
                self.panels[key].add(*s)
        return self.panels[key]

    def find(self, cls, near=None, votes=1.0, doubt=None):
        """Tracks (the plain dicts of derived["tracks"]) of one class or several, nearest or else most trusted first."""
        kinds = (cls,) if isinstance(cls, str) else cls
        L = [t for t in self.out if t["cls"] in kinds and t["votes"] >= votes and (doubt is None or t["doubt"] <= doubt)]
        return sorted(L, key=(lambda t: math.dist((t["x"], t["y"], t["z"])[:len(near)], near)) if near else (lambda t: -t["votes"]))

    def leaves(self, frame, half):
        """Which doors of a pair stand open: ('l', 'r') -> 'shut' | 'open' | None (not enough seen). `frame` sits between the two closed handles,
        each `half` m from it. The net shows a closed handle in nearly every picture that has its place in view (longest gap 3 frames in 8
        recordings), so a place that stayed bare through the last few views has lost its handle to an opening door."""
        spots, seen = {k: frame.out((x, 0.0, 0.0)) for k, x in (("l", -half), ("r", half))}, {"l": [], "r": []}
        for cam, dots, own in reversed(self.glimpses):
            at = {k: cam.project(p) for k, p in spots.items()}
            for k, s in at.items():
                if len(seen[k]) < self.VIEWS and s and 20 < s[0] < W - 20 and 4 < s[1] < H - 20 and s[2] < 1.8 and not self.hides(s[0], s[1], own):
                    o = at["r" if k == "l" else "l"]            # a dot belongs to the nearer of the two places
                    seen[k].append(any(math.dist(d, s[:2]) < self.ON_IT and not (o and math.dist(d, o[:2]) < math.dist(d, s[:2])) for d in dots))
        return {k: "shut" if sum(v) >= 2 else "open" if len(v) >= self.BARE and not any(v[:self.BARE]) else None for k, v in seen.items()}

    def things_moved(self):
        """A hand has swept the worktop: where loose objects stood before says nothing now."""
        self.things.forget()
        self.out = [t for t in self.out if t["cls"] != "object"]

    def doors_moved(self, near, reach=0.3):
        """A hand has been at the doors within `reach` m of `near`: what was seen of their handles is out of date."""
        self.glimpses.clear()
        self.tracks = [t for t in self.tracks if t.cls != "door" or math.dist(t.pos, near) > reach]
        self.out = [t for t in self.out if t["cls"] != "door" or math.dist((t["x"], t["y"], t["z"]), near) > reach]

    def drawer_moved(self, near, reach=0.2):
        """A hand has pulled at the drawer whose handle was at `near`: every old sighting of a handle there, nearer or further out, is out of date."""
        gone = lambda p: abs(p[2] - near[2]) < 0.12 and math.dist(p[:2], near[:2]) < reach + 0.25
        self.tracks = [t for t in self.tracks if t.cls != "drawer" or not gone(t.pos)]
        self.out = [t for t in self.out if t["cls"] != "drawer" or not gone((t["x"], t["y"], t["z"]))]

    def forget(self, id):
        """a sighting the hand has disproved: the track goes, and so do the votes that placed it"""
        for t in (t for t in self.out if t["id"] == id):
            self.taps = [p for p in self.taps if p.cls != t["cls"] or math.dist(p.at[:2], (t["x"], t["y"])) > Tap.NEAR]
        self.things.forget(id)
        self.tracks = [t for t in self.tracks if t.id != id]
        self.out = [t for t in self.out if t["id"] != id]
