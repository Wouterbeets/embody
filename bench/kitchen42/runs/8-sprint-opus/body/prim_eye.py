"""Layer 0 visual cortex front end: fixture keypoints seen by the head camera -> tracks in WORLD coordinates (any kitchen).

libcortex_eye.so runs a small conv net on every 10 Hz head frame in its own thread; here each peak is placed in the world with the
torso FK at the frame's own time (pose ring, so it works while walking) and fused into a static 3-D point per thing: precise across the
line of sight, vague along it, so views from different places triangulate. No object or fixture state is read.
derived.tracks = {class: [(x, y, z, nx, ny, votes, last tick), ...]}, n = outward horizontal normal of the front it sits on.
"""
import ctypes
import math
import os
from collections import deque
from pathlib import Path

from prim_arm_fk import WAIST_CHAIN, quat_axis_mul, quat_mul, quat_rot
from prim_spec import quat_to_axes

RETINA = os.environ.get("RETINA_PATH", "/live/retina/retina.bin")
CAM_POS, CAM_QUAT = (0.0576, 0.0175, 0.4299), (0.6593, 0.2557, -0.2557, -0.6593)   # head camera in the torso link
FOCAL = 120.0 / math.tan(math.radians(89.24112750655473) / 2.0)
CLASSES = ("drawer", "door", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")
NF, MAXK = 9, 64
FADE = 0.996           # information kept per new sighting: old, far views slowly give way to near ones (at .97 the first of two views was gone before the second)
SL, SD = (0.004, 0.006), (0.05, 0.10)   # sighting noise across and along the ray (m, m per m): one view leans on the net depth (~5 cm off), two views 30 deg apart outweigh it 60:1
GATE_ACROSS, GATE_ALONG = 0.05, 0.16


def camera_pose(q, p_pos, p_quat):
    p, r = p_pos, p_quat
    for jidx, bpos, bquat, ac in WAIST_CHAIN:
        dp = quat_rot(r, bpos)
        p = (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2])
        r = quat_axis_mul(quat_mul(r, bquat), ac, q[jidx])
    dp = quat_rot(r, CAM_POS)
    return (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2]), quat_to_axes(quat_mul(r, CAM_QUAT))


def solve_sym(a, b):
    """x with A x = b, A = (xx, xy, xz, yy, yz, zz) symmetric positive."""
    xx, xy, xz, yy, yz, zz = a
    c0, c1, c2 = yy * zz - yz * yz, xz * yz - xy * zz, xy * yz - xz * yy
    d = 1.0 / max(xx * c0 + xy * c1 + xz * c2, 1e-12)      # a landmark seen from nowhere useful carries no information
    c3, c4, c5 = xx * zz - xz * xz, xy * xz - xx * yz, xx * yy - xy * xy
    return (d * (c0 * b[0] + c1 * b[1] + c2 * b[2]), d * (c1 * b[0] + c3 * b[1] + c4 * b[2]), d * (c2 * b[0] + c4 * b[1] + c5 * b[2]))


class Track:
    __slots__ = ("info", "eta", "p", "n", "votes", "last")

    def __init__(self, p, n, tick):
        self.info, self.eta, self.p, self.n, self.votes, self.last = [0.0] * 6, [0.0] * 3, p, n, 0.0, tick

    def add(self, m, ray, dist, n, tick, score=1.0):
        wl, wd = 1.0 / (SL[0] + SL[1] * dist) ** 2, 1.0 / (SD[0] + SD[1] * dist) ** 2
        k, (x, y, z) = wd - wl, ray
        s = (wl + k * x * x, k * x * y, k * x * z, wl + k * y * y, k * y * z, wl + k * z * z)
        e = (s[0] * m[0] + s[1] * m[1] + s[2] * m[2], s[1] * m[0] + s[3] * m[1] + s[4] * m[2], s[2] * m[0] + s[4] * m[1] + s[5] * m[2])
        self.info = [FADE * a + b for a, b in zip(self.info, s)]
        self.eta = [FADE * a + b for a, b in zip(self.eta, e)]
        self.p = solve_sym(self.info, self.eta)
        a = max(0.06, 1.0 / (self.votes + 1.0))
        self.n = (self.n[0] + a * (n[0] - self.n[0]), self.n[1] + a * (n[1] - self.n[1]))
        self.votes, self.last = min(99.0, self.votes + score), tick


class EyePrim:
    def __init__(self):
        self.lib, self.ring = None, deque(maxlen=160)     # (t, waist q, pelvis) every 2nd tick = 640 ms
        self.seq, self.tick, self.lag, self.ms, self.frames = ctypes.c_uint64(0), 0, None, 0.0, 0
        self.t_ms, self.c_ms, self.out = ctypes.c_double(), ctypes.c_double(), (ctypes.c_float * (NF * MAXK))()
        self.live, self.tracks, self.peek = {}, {}, 0
        self.hold = False       # hand at work or body at the stance: the hand hides or mimics the handle, so keep what the walk-in saw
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
        self.ring.append((float(state["t"]), {12: q[12], 13: q[13], 14: q[14]}, tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"]), d["upright"] > 0.85 and d["z"] > 0.6))
        if self.tick % 10 == 0:
            s = self.lib.cortex_peek(ctypes.byref(self.t_ms))
            if s and s != self.peek:        # a frame just appeared (at most one poll old): smallest age seen lately = the clock difference
                self.peek, off = s, self.t_ms.value * 1e-3 - self.ring[-1][0]
                self.lag = off if self.lag is None or abs(off - self.lag) > 0.4 else max(off, self.lag - 0.0005)
            n = self.lib.cortex_get(self.seq, self.out, ctypes.byref(self.seq), ctypes.byref(self.t_ms), ctypes.byref(self.c_ms))
            if n >= 0 and self.lag is not None:
                self._frame(n)

    def _frame(self, n):
        t = self.t_ms.value * 1e-3 - self.lag
        _, qw, pp, pq, ok = min(self.ring, key=lambda e: abs(e[0] - t))
        self.ms = self.c_ms.value
        if not ok:
            return
        self.frames += 1
        if self.hold:
            return
        cam, (X, Y, Z) = camera_pose(qw, pp, pq)
        used = set()
        for e in sorted((self.out[NF * i: NF * i + NF] for i in range(n)), key=lambda e: -e[1]):
            cls, dep = CLASSES[int(e[0])], e[4]
            a, c = (e[2] - 160.0) / FOCAL, -(e[3] - 120.0) / FOCAL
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
            best.add(m, ray, dist, nrm, self.tick, e[1])
            used.add(id(best))
        for cls, L in self.live.items():
            self.live[cls] = [o for o in L if self.tick - o.last < (1500 if o.votes < 4 else 60000)][-24:]
        self.tracks = {cls: [(*o.p, *o.n, o.votes, o.last) for o in L] for cls, L in self.live.items() if L}
