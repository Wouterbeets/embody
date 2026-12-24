"""Where am I, without being told: pelvis pose and waist beams from the head lidar, the IMU and the legs.

    self.where = Whereabouts()                      # in motor.Body.__init__
    self.where.observe(state)                       # first line of motor.Body.observe

Needs state["senses"]["lidar"] and ["imu"]; without them it leaves the state alone. With them it overwrites everything in
state["body"] the simulator knows and a robot does not (position, heading, velocity, hand and foot places) and state["spatial"].
The world frame is its own: z up from the floor, x and y along the walls, origin where the body lay when it woke.

Every tick: IMU attitude, speed from the IMU pulled to what the loaded feet say, height from the soles. Every lidar frame: points
taken to the pose their slice was shot from, matched to the map so far, and the pose corrected at the tick the frame was taken.
Pure stdlib plus liblidar_map.so. The pixel work of one frame takes a few ms; `threaded` keeps it off the control tick.
"""
from __future__ import annotations

import ctypes
import math
import mmap
import os
import struct
import threading
from array import array
from collections import deque

from robot_core import DT, SOLE, Kin, clamp, mat_mul, mat_vec, quat_mat

HERE = os.path.dirname(os.path.abspath(__file__))
LIDAR_POS, LIDAR_PITCH = (0.0002835, 0.00003, 0.428434), 0.05112069379091391      # in torso_link, mounted upside down (rev_1_0)
_c, _s = math.cos(LIDAR_PITCH), math.sin(LIDAR_PITCH)
LIDAR_ROT = ((_c, 0.0, -_s), (0.0, -1.0, 0.0), (-_s, 0.0, -_c))                    # Ry(pitch) Rx(pi)
HEAD, BUSY = "<IIQQIII", 1 << 63
SLICE_MS, SLICES = 10.0, 10
WAKE = 3                    # frames looked at lying still before the body may move
SIGMA, SHARE = 0.03, 0.15   # range noise (m); how much of a point's evidence is its own, for neighbours share a plane's error
LOADED = 30.0               # N on a foot that is taken to stand still
LEG_GAIN, SOLE_GAIN = 0.08, 0.05
SMOOTH = 0.04               # share of a correction shown to the body per tick: the map may jump, the body's picture of itself glides
FIT = 0.35                  # share of points that must land on known planes for a match to count
#          x     y     z     tilt  tilt  yaw
SURE = (0.012, 0.012, 0.006, 0.004, 0.004, 0.006)      # how far legs and IMU can be off after 0.1 s on loaded feet
LOOSE = (0.08, 0.08, 0.06, 0.010, 0.010, 0.03)         # and while falling or getting up
LIMBS = (("pelvis", "torso", 0.20), ("l_shoulder_pitch", "l_elbow", 0.10), ("l_elbow", "l_wrist_yaw", 0.10), ("l_wrist_yaw", "l_tip", 0.12),
         ("r_shoulder_pitch", "r_elbow", 0.10), ("r_elbow", "r_wrist_yaw", 0.10), ("r_wrist_yaw", "r_tip", 0.12),
         ("l_hip_pitch", "l_knee", 0.13), ("l_knee", "l_ankle_roll", 0.11), ("r_hip_pitch", "r_knee", 0.13), ("r_knee", "r_ankle_roll", 0.11))


def qmul(a, b):
    w, x, y, z = a
    W, X, Y, Z = b
    return (w * W - x * X - y * Y - z * Z, w * X + x * W + y * Z - z * Y, w * Y - x * Z + y * W + z * X, w * Z + x * Y - y * X + z * W)


def turn(yaw):
    return (math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2))


def floats(seq):
    a = array("f", seq)
    return (ctypes.c_float * len(a)).from_buffer(a)


class LidarMap:
    def __init__(self, room=24000):
        L = self.L = ctypes.CDLL(os.path.join(HERE, "liblidar_map.so"))
        P, F, I = ctypes.c_void_p, ctypes.c_float, ctypes.c_int
        L.lm_new.restype, L.lm_level.restype = P, F
        L.lm_clear.argtypes, L.lm_free.argtypes, L.lm_add.argtypes = [P], [P], [P, P, I]
        L.lm_world.argtypes = [P, I, P, I, F, P, I, P]
        L.lm_match.argtypes = [P, P, I, P, P, F, F, P, P]
        L.lm_level.argtypes = [P, P, I, P, P]
        L.lm_shift.argtypes = [P, I, P, P]
        L.lm_beams.argtypes = [P, F, F, F, F, F, F, F, P]
        self.h, self.buf, self.D, self.rms = L.lm_new(), (F * (3 * room))(), (F * 12)(), F(0)

    def __del__(self):
        if getattr(self, "h", None):
            self.L.lm_free(self.h)

    def world(self, raw, n, poses, limbs):
        """points of a frame -> number of world points now in self.buf"""
        pts = (ctypes.c_float * (4 * n)).from_buffer_copy(raw)
        return self.L.lm_world(pts, n, floats(poses), len(poses) // 12, SLICE_MS, floats(limbs), len(limbs) // 7, self.buf)

    def match(self, n, centre, prior):
        hit = self.L.lm_match(self.h, self.buf, n, floats(centre), floats(prior), SIGMA, SHARE, self.D, ctypes.byref(self.rms))
        return hit, list(self.D), self.rms.value

    def add(self, n):
        self.L.lm_add(self.h, self.buf, n)

    def level(self, n):
        yaw, z = ctypes.c_float(0), ctypes.c_float(0)
        votes = self.L.lm_level(self.h, self.buf, n, ctypes.byref(yaw), ctypes.byref(z))
        return votes, yaw.value, z.value

    def beams(self, x, y, z):
        out = (ctypes.c_float * 8)()
        self.L.lm_beams(self.h, x, y, z - 0.18, z + 0.03, 0.07, 0.4, 3.0, out)
        return [round(v, 2) for v in out]

    def clear(self):
        self.L.lm_clear(self.h)


def read_points(path, seq):
    """raw float32 bytes and count of one frame, or None when a newer one is being written over it"""
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ) as mm:
        _, _, now, _, rows, _, size = struct.unpack_from(HEAD, mm)
        raw = mm[64:64 + size]
        same = now == seq == struct.unpack_from("<Q", mm, 8)[0]
    return (raw, rows) if same else None


class Whereabouts:
    def __init__(self, threaded=False):
        self.map, self.threaded = LidarMap(), threaded
        self.key = None
        self.reset()

    def reset(self):
        self.pos, self.vel, self.yaw = [0.0, 0.0, 0.15], [0.0, 0.0, 0.0], 0.0      # yaw: ours minus the IMU's
        self.lag, self.lag_yaw = [0.0, 0.0, 0.0], 0.0       # what has been corrected but not shown yet
        self.trail, self.soles, self.seq, self.first = deque(maxlen=120), None, None, []
        self.ready, self.rings, self.frames, self.lost = False, [3.0] * 8, 0, 0
        self.stats = {"hit": 0.0, "rms": 0.0}
        self.job = None
        self.map.clear()

    # -- per tick
    def observe(self, state):
        s = state.get("senses") or {}
        if "imu" not in s:
            return False
        key = (state.get("ep"), (state.get("task") or {}).get("idx"))
        if key != self.key:
            self.key = key
            self.reset()
        b, q, tick, imu = state["body"], state["motors"]["q"], state["tick"], s["imu"]
        quat = qmul(turn(self.yaw), imu["quat"])
        k = Kin(q, quat)
        self._legs(k, b.get("foot_fn") or (0.0, 0.0), imu)
        self.trail.append([tick, tuple(self.pos), self.yaw, imu["quat"], tuple(q[12:15])])
        note = s.get("lidar")
        if note and note["seq"] != self.seq:
            self.seq = note["seq"]
            got = read_points(note["path"], note["seq"])
            if got:
                self._frame(got, note["tick"], q)
        self._show(state, q, imu)
        return True

    def _legs(self, k, load, imu):
        """Dead reckoning: the IMU says how the speed changes, the loaded soles say what it is."""
        R, soles = k.R[0], []
        for side in ("l_foot", "r_foot"):
            soles.append([k.point(side, (x, y, -0.035)) for x, y in SOLE])
        a = mat_vec(R, imu["acc"])
        v = self.vel = [self.vel[0] + a[0] * DT, self.vel[1] + a[1] * DT, self.vel[2] + (a[2] - 9.81) * DT]
        total = sum(f for f in load if f > LOADED)
        self.standing = total > 100.0 and R[2][2] > 0.8
        if total and self.soles and R[2][2] > 0.5:
            say, low = [0.0, 0.0, 0.0], 0.0
            for f, now, old in zip(load, soles, self.soles):
                if f <= LOADED:
                    continue
                floor = min(p[2] for p in now)
                on = [(p, o) for p, o in zip(now, old) if p[2] < floor + 0.004]
                for p, o in on:
                    for i in (0, 1, 2):
                        say[i] -= f / total * (p[i] - o[i]) / DT / len(on)
                low += f / total * floor
            g = LEG_GAIN * min(1.0, total / 200.0)
            for i in (0, 1, 2):
                v[i] += g * (say[i] - v[i])
            self.pos[2] += SOLE_GAIN * (-low - self.pos[2])
        elif math.hypot(*imu["gyro"]) < 0.1:                # lying still
            for i in (0, 1, 2):
                v[i] *= 0.98
        else:
            for i in (0, 1, 2):
                v[i] *= 0.998
        for i in (0, 1, 2):
            self.pos[i] += v[i] * DT
        self.soles = soles

    def _head(self, entry):
        """lidar pose (row-major 3x4) for one entry of the trail"""
        _, pos, yaw, quat, waist = entry
        k = Kin([0.0] * 12 + list(waist), qmul(turn(yaw), quat), pos)
        R, p = mat_mul(k.rot("torso"), LIDAR_ROT), k.point("torso", LIDAR_POS)
        return [*R[0], p[0], *R[1], p[1], *R[2], p[2]]

    # -- per lidar frame
    def _frame(self, got, tick, q):
        at = {e[0]: e for e in self.trail}
        step = round(SLICE_MS / 1000.0 / DT)
        if tick - step * (SLICES - 1) not in at or tick not in at:
            return
        e = at[tick]
        poses = [v for i in range(SLICES) for v in self._head(at[tick - i * step])]
        k = Kin(q, qmul(turn(e[2]), e[3]), e[1])            # arms move little in the 30 ms since
        limbs = [v for a, b, r in LIMBS for v in (*k.point(a), *k.point(b), r)]
        if not self.ready:
            self._wake(got, poses, limbs)
        elif self.threaded:
            if self.job is None or not self.job.is_alive():
                self.job = threading.Thread(target=self._match, args=(got, poses, limbs, tick, e[1]), daemon=True)
                self.job.start()
        else:
            self._match(got, poses, limbs, tick, e[1])
        if self.ready and not self.threaded:
            self._correct()

    def _wake(self, got, poses, limbs):
        """Lying still: a first map, then turn it square to the walls and put the floor at zero."""
        self.first.append((got, poses, limbs))
        if len(self.first) < WAKE:
            return
        for (raw, n), P, L in self.first:
            self.map.add(self.map.world(raw, n, P, L))
        votes, yaw, floor = self.map.level(self.map.world(*self.first[-1][0], *self.first[-1][1:]))
        self.map.clear()
        c, s = math.cos(-yaw), math.sin(-yaw)
        def fix(p):
            return (c * p[0] - s * p[1], s * p[0] + c * p[1], p[2] - floor)
        for (raw, n), P, L in self.first:
            Q = []
            for i in range(0, len(P), 12):
                a, b, z = P[i:i + 4], P[i + 4:i + 8], P[i + 8:i + 12]
                Q += [c * u - s * v for u, v in zip(a, b)] + [s * u + c * v for u, v in zip(a, b)] + z[:3] + [z[3] - floor]
            M = [v for i in range(0, len(L), 7) for v in (*fix(L[i:i + 3]), *fix(L[i + 3:i + 6]), L[i + 6])]
            self.map.add(self.map.world(raw, n, Q, M))
        self.pos, self.yaw = list(fix(self.pos)), self.yaw - yaw
        for e in self.trail:
            e[1], e[2] = fix(e[1]), e[2] - yaw
        self.soles, self.first, self.ready = None, [], True
        self.stats["square"] = votes
        self.rings = self.map.beams(self.pos[0], self.pos[1], 0.45)

    def _match(self, got, poses, limbs, tick, centre):
        n = self.map.world(*got, poses, limbs)
        if n < 100:
            return
        hit, D, rms = self.map.match(n, centre, SURE if self.standing else LOOSE)
        self.found = (tick, centre, D, hit / n, rms, n)

    found = None

    def _correct(self):
        """Move the present by what the past turned out to be wrong by, and let the frame into the map."""
        got, self.found = self.found, None
        if got is None:
            return
        tick, c, D, hit, rms, n = got
        self.stats.update(hit=hit, rms=rms)
        self.frames += 1
        if hit < FIT:
            self.lost += 1
            return
        dyaw = math.atan2(D[4] - D[1], D[0] + D[5])
        cs, sn = math.cos(dyaw), math.sin(dyaw)
        t = (D[3], D[7], D[11])
        def fix(p):
            x, y = p[0] - c[0], p[1] - c[1]
            return (cs * x - sn * y + c[0] + t[0], sn * x + cs * y + c[1] + t[1], p[2] + t[2])
        old = tuple(self.pos)
        self.pos = list(fix(self.pos))
        for i in (0, 1, 2):
            self.lag[i] += old[i] - self.pos[i]
        self.lag_yaw -= dyaw
        self.yaw += dyaw
        vx, vy = self.vel[:2]
        self.vel[:2] = cs * vx - sn * vy, sn * vx + cs * vy
        if not self.standing:                               # no feet to tell the speed: what moved us in 0.1 s was wrong by that much
            self.vel = [v + 3.0 * d for v, d in zip(self.vel, t)]
        for e in self.trail:
            e[1], e[2] = fix(e[1]), e[2] + dyaw
        self.map.L.lm_shift(self.map.buf, n, floats(c), floats(D))      # the points follow the same correction into the map
        self.map.add(n)
        self.rings = self.map.beams(self.pos[0], self.pos[1], max(0.30, self.pos[2] + 0.15))

    # -- what the body is told
    def _show(self, state, q, imu):
        if self.threaded and self.found:
            self._correct()
        b = state["body"]
        for i in (0, 1, 2):
            self.lag[i] *= 1.0 - SMOOTH
        self.lag_yaw *= 1.0 - SMOOTH
        pos = [p + d for p, d in zip(self.pos, self.lag)]
        quat = qmul(turn(self.yaw + self.lag_yaw), imu["quat"])
        k = Kin(q, quat, pos)
        up = k.R[0][2][2]
        b.update(pelvis_pos=[round(p, 4) for p in pos], pelvis_quat=[round(v, 5) for v in quat], pelvis_vel=[round(v, 3) for v in self.vel],
                 pelvis_angvel=[round(v, 4) for v in imu["gyro"]], upright=round(up, 4), fallen=pos[2] < 0.45 or up < 0.45,
                 **{n: [round(v, 4) for v in k.point(n)] for n in ("l_hand", "r_hand", "l_foot", "r_foot")})
        b["valid"] = b.get("valid", True) and self.ready
        state["spatial"] = {"clearance_8": list(self.rings)}
