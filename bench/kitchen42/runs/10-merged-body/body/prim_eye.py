"""Layer 0 visual cortex front end: fixture keypoints seen by the head camera -> tracks in WORLD coordinates (any kitchen).

libcortex_eye.so runs a small conv net on every 10 Hz head frame in its own thread; here each peak is placed in the world with the
torso FK at the frame's own time (pose ring, so it works while walking) and fused into a static 3-D point per thing: precise across the
line of sight, vague along it, so views from different places triangulate. No object or fixture state is read.
prim_bodyview says on every frame where the own hands must be: what is my hand is no thing, what my hand covers is remembered, and the eye
stays open through the whole reach.
derived.tracks = {class: [(x, y, z, nx, ny, votes, last tick, doubt), ...]}, n = outward horizontal normal of the front it sits on, doubt = how
unsure its place is along n (1 sigma, m): a thing walked straight at from eye height stays vague however often it is seen.
"""
import ctypes
import math
import os
from collections import deque
from pathlib import Path

from prim_bodyview import CX, CY, FOCAL, BodyView, camera_pose, in_view, pixel

RETINA = os.environ.get("RETINA_PATH", "/live/retina/retina.bin")
CLASSES = ("drawer", "door", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object", "hand_l", "hand_r")
PALMS = {"hand_l": "left", "hand_r": "right"}
NF, MAXK, NCOVER = 9, 64, 60 * 80
FADE = 0.996           # information kept per new sighting: old, far views slowly give way to near ones (at .97 the first of two views was gone before the second)
SL, SD = (0.004, 0.006), (0.30, 0.30)   # sighting noise across and along the ray (m, m per m). The net depth errs the same way in every view (overhead -14 cm of 1.2 m, close up -14 of 47): only a guess to begin with, the views from different places decide
STILL, ECHO = 0.04, 0.04   # m the camera must move to make a new view; weight of one more look from the same place (its error is the same error again)
GATE_ACROSS, GATE_ALONG = 0.05, 0.35      # same thing: the ray says it well, the depth hardly
STEP = 0.03            # s ahead, to see how fast a point slides through the picture
DELAY = 0.15           # s, largest correction of the picture's clock believed
GONE = 40              # frames (4 s) in plain sight without being seen: it is not there any more


def solve_sym(a, b):
    """x with A x = b, A = (xx, xy, xz, yy, yz, zz) symmetric positive."""
    xx, xy, xz, yy, yz, zz = a
    c0, c1, c2 = yy * zz - yz * yz, xz * yz - xy * zz, xy * yz - xz * yy
    d = 1.0 / max(xx * c0 + xy * c1 + xz * c2, 1e-12)      # a landmark seen from nowhere useful carries no information
    c3, c4, c5 = xx * zz - xz * xz, xy * xz - xx * yz, xx * yy - xy * xy
    return (d * (c0 * b[0] + c1 * b[1] + c2 * b[2]), d * (c1 * b[0] + c3 * b[1] + c4 * b[2]), d * (c2 * b[0] + c4 * b[1] + c5 * b[2]))


def _look(p, cam, axes):
    """World point -> (u, v, depth) in the picture."""
    v = [p[k] - cam[k] for k in range(3)]
    return pixel([a[0] * v[0] + a[1] * v[1] + a[2] * v[2] for a in axes])


class Track:
    __slots__ = ("info", "eta", "p", "n", "votes", "last", "gone", "seen_from")

    def __init__(self, p, n, tick):
        self.info, self.eta, self.p, self.n, self.votes, self.last = [0.0] * 6, [0.0] * 3, p, n, 0.0, tick
        self.seen_from = (1e9, 0.0, 0.0)
        self.gone = 0            # frames in a row in which it should have been seen and was not

    def add(self, m, ray, dist, n, tick, score=1.0, cam=(0.0, 0.0, 0.0)):
        w = ECHO
        if math.dist(cam, self.seen_from) > STILL:
            w, self.seen_from = 1.0, cam
        fade = 1.0 - w * (1.0 - FADE)
        wl, wd = 1.0 / (SL[0] + SL[1] * dist) ** 2, 1.0 / (SD[0] + SD[1] * dist) ** 2
        k, (x, y, z) = wd - wl, ray
        s = (wl + k * x * x, k * x * y, k * x * z, wl + k * y * y, k * y * z, wl + k * z * z)
        e = (s[0] * m[0] + s[1] * m[1] + s[2] * m[2], s[1] * m[0] + s[3] * m[1] + s[4] * m[2], s[2] * m[0] + s[4] * m[1] + s[5] * m[2])
        self.info = [fade * a + w * b for a, b in zip(self.info, s)]
        self.eta = [fade * a + w * b for a, b in zip(self.eta, e)]
        self.p = solve_sym(self.info, self.eta)
        a = max(0.06, 1.0 / (self.votes + 1.0))
        self.n = (self.n[0] + a * (n[0] - self.n[0]), self.n[1] + a * (n[1] - self.n[1]))
        self.votes, self.last, self.gone = min(99.0, self.votes + score), tick, 0

    def doubt(self):
        h = math.hypot(*self.n)
        if h < 0.3:
            return 0.0
        n = (self.n[0] / h, self.n[1] / h, 0.0)
        c = solve_sym(self.info, n)
        return math.sqrt(max(0.0, n[0] * c[0] + n[1] * c[1]))


class EyePrim:
    def __init__(self):
        self.lib, self.ring = None, deque(maxlen=160)     # (t, waist q, pelvis) every 2nd tick = 640 ms
        self.seq, self.tick, self.offs, self.ms, self.frames = ctypes.c_uint64(0), 0, deque(maxlen=61), 0.0, 0
        self.lag, self.late, self.sure, self.drawn = None, 0.0, 6400.0, 0.0      # clock difference camera - body (s), what motion teaches on top of it, how firmly it is known, its value when the map was drawn
        self.t_ms, self.c_ms, self.out = ctypes.c_double(), ctypes.c_double(), (ctypes.c_float * (NF * MAXK))()
        self.cover = (ctypes.c_uint8 * NCOVER)()
        self.live, self.tracks, self.peek = {}, {}, 0
        self.body = BodyView()
        here = Path(__file__).resolve().parent
        try:
            lib = ctypes.CDLL(str(here / "libcortex_eye.so"))
            if lib.cortex_open(RETINA.encode(), str(here / "cortex_net.bin").encode(), 1):
                lib.cortex_peek.restype = ctypes.c_uint64
                self.lib = lib
        except OSError:
            pass

    def forget(self):
        self.live, self.tracks = {}, {}

    def update(self, state, d):
        self.tick += 1
        if self.lib is None or self.tick % 2:
            return
        b, q = state["body"], state["motors"]["q"]
        self.ring.append((float(state["t"]), tuple(q), tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"]), d["upright"] > 0.85 and d["z"] > 0.6))
        if self.tick % 10 == 0:
            s = self.lib.cortex_peek(ctypes.byref(self.t_ms))
            if s and s != self.peek:        # a frame just appeared: the usual clock difference (the largest one was a stall of the world, 60 ms off)
                self.peek, off = s, self.t_ms.value * 1e-3 - self.ring[-1][0]
                if self.lag is not None and abs(off - self.lag) > 0.4:
                    self.offs.clear()
                self.offs.append(off)
                self.lag = sorted(self.offs)[len(self.offs) // 2]
            n = self.lib.cortex_get(self.seq, self.out, self.cover, ctypes.byref(self.seq), ctypes.byref(self.t_ms), ctypes.byref(self.c_ms))
            if n >= 0 and self.lag is not None:
                self._frame(n)

    def _frame(self, n):
        t = self.t_ms.value * 1e-3 - self.lag + self.late
        _, q, pp, pq, ok = self._then(t)
        self.ms = self.c_ms.value
        if not ok:
            return
        self.frames += 1
        if abs(self.late - self.drawn) > 0.015:       # the map was drawn with a wrong clock: every place in it is off
            self.drawn = self.late
            self.forget()
        cam, (X, Y, Z) = camera_pose(q, pp, pq)
        peaks, palms, body = sorted((self.out[NF * i: NF * i + NF] for i in range(n)), key=lambda e: -e[1]), {}, self.body
        for e in peaks:
            if CLASSES[int(e[0])] in PALMS:
                palms.setdefault(PALMS[CLASSES[int(e[0])]], (e[2], e[3], e[4], e[1]))
        q2, pp2, pq2 = self._then(t + STEP)[1:4]
        cam2, axes2 = camera_pose(q2, pp2, pq2)
        body.predict(q2)
        soon = {side: body.pts[side]["palm"] for side in palms}
        body.predict(q)
        body.compare(palms, self.cover)
        for side, h in body.hands.items():
            if side in palms and h["err"] and h["state"] == "seen":
                self._clock(h["err"], body.pts[side]["palm"], soon[side])
        used = set()
        for e in peaks:
            cls, dep = CLASSES[int(e[0])], e[4]
            if cls in PALMS or body.mine(e[2], e[3], e[8]):
                continue
            a, c = (e[2] - body.shift[0] - CX) / FOCAL, -(e[3] - body.shift[1] - CY) / FOCAL
            r = [a * X[k] + c * Y[k] - Z[k] for k in range(3)]
            s = math.sqrt(1.0 + a * a + c * c)
            ray, dist = [v / s for v in r], dep * s
            m = [cam[k] + ray[k] * dist for k in range(3)]
            nx, ny = (e[5] * X[k] + e[6] * Y[k] + e[7] * Z[k] for k in (0, 1))
            h = math.hypot(nx, ny)
            nrm = (nx / h, ny / h) if h > 0.3 else (0.0, 0.0)
            best, bc = None, 1.0
            for tr in self.live.setdefault(cls, []):
                if id(tr) in used:
                    continue
                v = [tr.p[k] - cam[k] for k in range(3)]
                al = v[0] * ray[0] + v[1] * ray[1] + v[2] * ray[2]
                ac = math.sqrt(max(0.0, v[0] * v[0] + v[1] * v[1] + v[2] * v[2] - al * al))
                g = max(ac / (GATE_ACROSS * max(0.6, min(1.6, dist))), abs(al - dist) / (0.06 + GATE_ALONG * dist))
                if g < bc:
                    best, bc = tr, g
            if best is None:
                best = Track(m, nrm, self.tick)
                self.live[cls].append(best)
            elif best.votes > 4.0:
                was = _look(best.p, cam, (X, Y, Z))
                self._clock((e[2] - body.shift[0] - was[0], e[3] - body.shift[1] - was[1]), was, _look(best.p, cam2, axes2))
            best.add(m, ray, dist, nrm, self.tick, e[1], cam)
            used.add(id(best))
        for cls, L in self.live.items():
            for o in L:
                if id(o) not in used:
                    o.gone += self._missing(o.p, cam, X, Y, Z)
            self.live[cls] = [o for o in L if o.gone < GONE and self.tick - o.last < (1500 if o.votes < 4 else 60000)][-24:]
        self.tracks = {cls: [(*o.p, *o.n, o.votes, o.last, o.doubt()) for o in L] for cls, L in self.live.items() if L}

    def _then(self, t):
        return min(self.ring, key=lambda e: abs(e[0] - t))

    def _clock(self, err, now, soon):
        """A known point seen where it will be only later: the picture is newer than I think. Only motion tells, a still body learns nothing."""
        jx, jy = (soon[0] - now[0]) / STEP, (soon[1] - now[1]) / STEP
        if now[2] < 0.05 or soon[2] < 0.05 or math.hypot(jx, jy) < 25.0 or math.hypot(*err) > 40.0:
            return
        self.sure = 0.998 * self.sure + jx * jx + jy * jy
        self.late = max(-DELAY, min(DELAY, self.late + (err[0] * jx + err[1] * jy) / self.sure))

    def _missing(self, p, cam, X, Y, Z):
        """1 when a known thing ought to be in plain sight in this frame: well inside the picture, near, and not behind my own hand or arm."""
        u, w, d = _look(p, cam, (X, Y, Z))
        return 1 if 0.25 < d < 1.3 and in_view((u, w, d), 20.0) and not self.body.hides(u, w) else 0
