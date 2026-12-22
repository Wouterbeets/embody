"""Layer 0 visual cortex: the ice cube on the counter in WORLD coordinates, from the 10 Hz head camera (libcortex_eye.so).

Camera pose = torso FK at the frame's own timestamp (pose ring), so it also works while walking. No object state is read:
only pixels, joint angles and the pelvis pose. derived.cube = [x, y] (filtered), cube_age (ticks since last seen), cube_n.
"""
import ctypes
import math
import os
from collections import deque
from pathlib import Path

from prim_arm_fk import WAIST_CHAIN, quat_axis_mul, quat_mul, quat_rot
from prim_spec import quat_to_axes

RETINA = os.environ.get("RETINA_PATH", "/live/retina/retina.bin")
CAM_POS, CAM_QUAT = (0.0576, 0.0175, 0.4299), (0.6593, 0.2557, -0.2557, -0.6593)
FOCAL = 120.0 / math.tan(math.radians(89.24112750655473) / 2.0)
COUNTER_ROI = (ctypes.c_double * 4)(0.22, 2.10, -0.645, -0.10)  # the worktop with the sink in it
CUTOUT = (ctypes.c_double * 4)(0.789, 1.711, -0.565, -0.035)    # sink cut-out: its flush steel rim is dark, a cube can rest on it
CUBE_Z, CUBE_SIZE = 0.936, 0.036
BASIN = (0.80, 1.70)  # x range of the sink cut-out


FLOOR_ROI = (ctypes.c_double * 4)(0.0, 4.0, -2.8, -0.612)
HAND_R = 0.17                 # a hand hides (and mimics a cube) where the line of sight through it meets the floor
BODY_R = 0.45                 # floor blobs nearer the pelvis than this are my own hands and feet


def camera_pose(q, p_pos, p_quat):
    p, r = p_pos, p_quat
    for jidx, bpos, bquat, ac in WAIST_CHAIN:
        dp = quat_rot(r, bpos)
        p = (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2])
        r = quat_axis_mul(quat_mul(r, bquat), ac, q[jidx])
    dp = quat_rot(r, CAM_POS)
    ax = quat_to_axes(quat_mul(r, CAM_QUAT))
    return (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2]), tuple(ax[c][k] for k in range(3) for c in range(3))


class EyePrim:
    def __init__(self):
        self.lib = None
        self.ring = deque(maxlen=60)  # (t, q waist, pelvis) every 2nd tick = 240 ms
        self.seq = self.tick = 0
        self.alt = None  # (x, y, frames) of a sighting away from the tracked cube
        self.lag = None  # frame clock minus body clock (the live clocks drift apart by seconds as ticks are skipped)
        self.cube, self.last_seen, self.hits, self.raw = None, -10**9, 0, None
        self.out = (ctypes.c_double * 48)()
        self.floor = []           # tracks [x, y, votes, last tick] of small bright things lying on the floor
        try:
            lib = ctypes.CDLL(str(Path(__file__).resolve().parent / "libcortex_eye.so"))
            lib.eye_seq.restype = ctypes.c_uint64
            if lib.eye_open(RETINA.encode()):
                self.lib = lib
        except OSError:
            pass

    def forget(self):
        self.cube, self.hits, self.last_seen = None, 0, -10**9
        self.floor = []

    def update(self, state, d):
        self.tick += 1
        b, q = state["body"], state["motors"]["q"]
        if self.lib is not None and self.tick % 2 == 0:
            self.ring.append((float(state["t"]), {12: q[12], 13: q[13], 14: q[14]}, tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])))
            if self.tick % 10 == 0:
                self._frame(d, (b["l_hand"], b["r_hand"]))
        d["cube"], d["cube_age"], d["cube_n"] = self.cube, self.tick - self.last_seen, self.hits
        f = max(self.floor, key=lambda o: o[2], default=None)
        d["floor_cube"] = (f[0], f[1]) if f is not None and f[2] >= 11 else None

    def _floor(self, cam, R, pp, hands=()):
        """Vote for blobs that stay put in the WORLD while the body moves: a dropped cube does, limbs and glints do not."""
        n = self.lib.eye_floor((ctypes.c_double * 3)(*cam), (ctypes.c_double * 9)(*R), ctypes.c_double(FOCAL), ctypes.c_double(0.018), FLOOR_ROI, ctypes.c_double(CUBE_SIZE), self.out, 8)
        mine = []
        for h in hands:
            k = (cam[2] - 0.018) / max(0.05, cam[2] - h[2])
            mine.append((cam[0] + k * (h[0] - cam[0]), cam[1] + k * (h[1] - cam[1])))
        for i in range(max(0, n)):
            x, y = self.out[6 * i], self.out[6 * i + 1]
            if math.hypot(x - pp[0], y - pp[1]) < BODY_R or any(math.hypot(x - m[0], y - m[1]) < HAND_R for m in mine):
                continue
            o = min(self.floor, key=lambda t: math.hypot(t[0] - x, t[1] - y), default=None)
            if o is None or math.hypot(o[0] - x, o[1] - y) > 0.03:
                self.floor.append([x, y, 1.0, self.tick])
            else:
                a = max(0.05, 1.0 / (o[2] + 1.0))
                o[0], o[1], o[2], o[3] = o[0] + a * (x - o[0]), o[1] + a * (y - o[1]), min(60.0, o[2] + 1.0), self.tick
        self.floor = [o for o in self.floor if self.tick - o[3] < 200 + 1500 * o[2]][-40:]

    def _frame(self, d, hands=()):
        t_ms = ctypes.c_double()
        seq = self.lib.eye_seq(ctypes.byref(t_ms))
        if not seq or seq == self.seq:
            return
        self.seq = seq
        if d["upright"] < 0.85 or d["z"] < 0.6:
            return
        # a fresh frame is at most one poll (20 ms) old: the smallest offset seen lately is the clock difference
        off = t_ms.value * 1e-3 - self.ring[-1][0] if self.ring else 0.0
        self.lag = off if self.lag is None or abs(off - self.lag) > 0.3 else max(off, self.lag - 0.0005)
        t = t_ms.value * 1e-3 - self.lag
        _, qw, pp, pq = min(self.ring, key=lambda e: abs(e[0] - t))
        cam, R = camera_pose(qw, pp, pq)
        self._floor(cam, R, pp, hands)
        n = self.lib.eye_look((ctypes.c_double * 3)(*cam), (ctypes.c_double * 9)(*R), ctypes.c_double(FOCAL), ctypes.c_double(CUBE_Z), COUNTER_ROI, CUTOUT, ctypes.c_double(CUBE_SIZE), self.out, 8)
        if n <= 0:
            return
        c = [self.out[6 * i: 6 * i + 6] for i in range(n)]
        if any(h[2] > 0.88 and h[1] > -0.75 for h in hands):  # an arm over the sink: its grey fingers mimic a cube on the rim
            c = [o for o in c if o[3] > 0]
        if not c:
            return
        if self.cube is not None:  # prefer the blob near the tracked one
            c.sort(key=lambda o: math.hypot(o[0] - self.cube[0], o[1] - self.cube[1]) - 0.1 * o[2])
        else:
            c.sort(key=lambda o: -o[2])
        x, y = c[0][0], c[0][1]
        self.raw = (round(x, 3), round(y, 3), round(c[0][2], 2), n)
        if self.cube is None or math.hypot(x - self.cube[0], y - self.cube[1]) > 0.03:
            if self.cube is not None and self.hits >= 3 and self.tick - self.last_seen < 100:
                # one odd frame does not move a well-tracked cube, three that agree do (a knocked cube is re-aimed within 0.3 s)
                same = self.alt is not None and math.hypot(x - self.alt[0], y - self.alt[1]) < 0.015
                self.alt = (x, y, self.alt[2] + 1 if same else 1)
                if self.alt[2] < 3:
                    return
                self.cube, self.hits, self.alt, self.last_seen = [x, y], 3, None, self.tick
                return
            self.cube, self.hits = [x, y], 1
        else:
            a, self.alt = 0.25, None
            self.cube = [self.cube[0] + a * (x - self.cube[0]), self.cube[1] + a * (y - self.cube[1])]
            self.hits = min(20, self.hits + 1)
        self.last_seen = self.tick
