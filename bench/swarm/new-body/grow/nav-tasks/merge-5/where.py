"""Where am I? Pelvis place, heading and velocity from IMU, joints, feet and lidar. The simulator's truth is never read.

    w = Where()
    pose = w.tick(state)        # every state line: {"tick", "pos", "quat", "yaw", "vel", "sigma_xy", "sigma_yaw", "lidar"}
    w.at(tick)                  # (R, p) of the pelvis on a past tick, to pair a late reading with (last second)
    w.scan                      # the newest lidar frame, placed in the room: see Scan. room.py lives on it

The frame. Origin: the pelvis on the first tick. Heading: the IMU's own first heading. Height: z = 0 is the floor, as soon as the
lidar or a planted foot has found it. It is the robot's private frame; it has nothing to do with the simulator's world.

How it works. The IMU carries the pose from tick to tick. Every 5 ticks each planted foot holds it: a foot that is loaded and flat
does not move and does not turn, which also reveals how fast the gyro's yaw runs away. Every lidar frame is laid onto a map of small
flat patches that the lidar itself has drawn, and the fit corrects the drift. Nothing else needs the lidar: without it the same
filter walks on with feet and IMU.
"""
import math
import struct
from collections import deque

import numpy as np

import kin

G, STILL = 9.81, 5                                         # m/s^2, ticks between updates of the covariance and feet
GAP, WARM = 145, 20                                         # ticks from one lidar frame to the next that is used, once so many made a map: a frame costs 36 ms
HIST = 500                                                 # ticks of past poses kept


class Cfg:
    acc = 0.08                                             # m/s^2 per sqrt(Hz): accelerometer noise and everything unmodelled
    tilt, tilt_tau, yaw_walk = 0.005, 20.0, 5e-4           # rad, s, rad per sqrt(s): slow error of the IMU's attitude
    yaw_bias, acc_bias = 1.5e-3, 0.05                      # rad/s, m/s^2 (1 sigma)
    creep, twist = 0.008, 0.02                             # a planted foot wanders this much, m and rad per sqrt(s)
    foot, foot_yaw, sole = 0.002, 0.004, 0.008             # m, rad: joints and foot shape; m: floor under the sole
    load, flat = 60.0, 0.07                                # N, rad: a foot counts when loaded and flat
    range_sigma, beam = (0.03, 0.02), 0.0026               # m at 0.2 m and 10 m; rad (Mid-360 data sheet)
    map_sigma = 0.004                                      # m, how well a patch is known
    trust = 6.0                                            # the fit's own covariance times this: neighbours share errors
    body_margin = 0.015                                    # m, rays this close to the robot's own links are not used


# ------------------------------------------------------------------ the lidar's map: a grid of flat patches
class Patches:
    """Each cell keeps the weighted moments of the points around it (tent weights, so cells overlap) and the plane through them."""
    CELL, FULL, ROUGH = 0.25, 160.0, 1.5e-4                 # m, points, m^2 of thickness that the range noise does not explain

    def __init__(self, half=8.0, low=-0.6, high=2.8):
        c = self.CELL
        self.shape = (int(2 * half / c), int(2 * half / c), int((high - low) / c))
        self.low, n = np.array([-half, -half, low]), int(np.prod(self.shape))
        self.w, self.s1, self.s2, self.blur = np.zeros(n), np.zeros((n, 3)), np.zeros((n, 6)), np.zeros((n, 6))
        self.normal, self.offset, self.ok, self.fitted = np.zeros((n, 3)), np.zeros(n), np.zeros(n, bool), np.zeros(n)
        self.r0, self.r1 = np.zeros(n), np.zeros(n)        # unweighted residuals: they undo the tent's pull towards the cell's middle
        self.step = np.array([self.shape[1] * self.shape[2], self.shape[2], 1])

    def cells(self, P):
        k = np.floor((P - self.low) / self.CELL).astype(np.int64)
        good = ((k >= 0) & (k < self.shape)).all(1)
        return np.where(good, k @ self.step, 0), good

    def centre(self, i):
        a, b, c = self.shape
        return self.low + (np.stack([i // (b * c), i // c % b, i % c], 1) + 0.5) * self.CELL

    def match(self, P):
        """-> (normals, residuals, valid) of points against the patch of their own cell."""
        i, good = self.cells(P)
        n = self.normal[i]
        return n, np.einsum("ij,ij->i", n, P) - self.offset[i], good & self.ok[i]

    def add(self, P, ray, sigma):
        E = sigma[:, None] * ray                           # each point's range noise as a vector
        c, lo = self.CELL, self.low
        f = (P - lo) / c - 0.5
        k0 = np.floor(f).astype(np.int64)
        good = ((k0 >= 0) & (k0 + 1 < self.shape)).all(1)
        P, E, k0, f = P[good], E[good], k0[good], (f - np.floor(f))[good]
        ids, ws, qs = [], [], []
        for corner in range(8):
            e = np.array([corner >> 2 & 1, corner >> 1 & 1, corner & 1])
            i = (k0 + e) @ self.step
            ids.append(i)
            ws.append(np.where(e, f, 1 - f).prod(1))
            qs.append(P - (lo + (k0 + e + 0.5) * c))
        i, w, q = np.concatenate(ids), np.concatenate(ws), np.concatenate(qs)
        E8 = np.tile(E, (8, 1))
        new = self.w[i] < self.FULL                        # a full patch is left alone: the first map stays the map. Ask the patch, not the
        if not new.any():                                  # point's own cell: that lets in only the noise on one side of a wall
            return
        i, w, q, E8 = i[new], w[new], q[new], E8[new]
        u, j = np.unique(i, return_inverse=True)
        add = lambda v: np.bincount(j, v, len(u))
        # residuals against the planes known so far, from every point within the patch and near its plane
        r = np.einsum("ij,ij->i", self.normal[i], q) - (self.offset[i] - np.einsum("ij,ij->i", self.normal[i], self.centre(i)))
        side = q - r[:, None] * self.normal[i]
        near = self.ok[i] & (np.abs(r) < 0.09) & ((side * side).sum(1) < 0.0169)
        self.r0[u] += add(near.astype(float))
        self.r1[u] += add(np.where(near, r, 0.0))
        self.w[u] += add(w)
        for a in range(3):
            self.s1[u, a] += add(w * q[:, a])
        for k, (a, b) in enumerate(((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))):
            self.s2[u, k] += add(w * q[:, a] * q[:, b])
            self.blur[u, k] += add(w * E8[:, a] * E8[:, b])
        go = u[(self.w[u] > 6) & (self.w[u] > 1.25 * self.fitted[u])]
        if len(go):
            self._fit(go)
        slide = u[self.ok[u] & (self.r0[u] > 25)]
        self.offset[slide] += self.r1[slide] / self.r0[slide]
        self.r0[slide] = self.r1[slide] = 0.0

    def _fit(self, i):
        w = self.w[i][:, None]
        m, s = self.s1[i] / w, self.s2[i] / w
        C = np.empty((len(i), 3, 3))
        for k, (a, b) in enumerate(((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))):
            C[:, a, b] = C[:, b, a] = s[:, k] - m[:, a] * m[:, b]
        val, vec = np.linalg.eigh(C)
        n = vec[:, :, 0]
        b = self.blur[i] / w                               # how thick a flat patch would look through this noise
        thick = (b[:, :3] * n * n).sum(1) + 2 * (b[:, 3] * n[:, 0] * n[:, 1] + b[:, 4] * n[:, 0] * n[:, 2] + b[:, 5] * n[:, 1] * n[:, 2])
        ok = (val[:, 0] - thick < self.ROUGH * (1 + 8 / w[:, 0])) & (val[:, 1] > 0.0022)
        at = np.einsum("ij,ij->i", n, m + self.centre(i))
        fresh = ~self.ok[i] | ~ok | (np.abs(np.einsum("ij,ij->i", n, self.normal[i])) < 0.995)
        self.normal[i], self.ok[i], self.fitted[i] = np.where(fresh[:, None], n, self.normal[i]), ok, self.w[i]
        self.offset[i] = np.where(fresh, at, self.offset[i])
        f = i[fresh]
        self.r0[f] = self.r1[f] = 0.0


class Scan:
    """One lidar frame placed in the room. end = start + reach * ray. Points on the robot itself are already gone."""
    __slots__ = ("tick", "start", "ray", "reach", "end")

    def __init__(self, tick, start, ray, reach):
        self.tick, self.start, self.ray, self.reach, self.end = tick, start, ray, reach, start + reach[:, None] * ray


def read_lidar(note, seen):
    """The frame file named in state["senses"]["lidar"] -> (tick, n x 4 array), or None if old, torn or missing."""
    if not note or note.get("seq") == seen or "path" not in note:
        return None
    try:
        with open(note["path"], "rb") as f:
            raw = f.read()
            f.seek(8)
            again = struct.unpack("<Q", f.read(8))[0]
    except OSError:
        return None
    _, _, seq, tick, rows, cols, size = struct.unpack_from("<IIQQIII", raw)
    if seq != again or seq >> 63 or tick != note["tick"]:
        return None
    return tick, np.frombuffer(raw, np.float32, rows * cols, 64).reshape(rows, cols).astype(float)


# ------------------------------------------------------------------ the filter
# error state: 0:3 place of the IMU, 3:6 velocity, 6:9 attitude (world side), 9:12 accelerometer bias, 12 yaw drift, 13:17 left foot (x y z yaw), 17:21 right
N = 21
FOOT = (slice(13, 17), slice(17, 21))
SOLE = (kin.LINK["left_ankle_roll_link"], kin.LINK["right_ankle_roll_link"])


def skew(v):
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


class Where:
    def __init__(self, cfg=Cfg):
        self.c = cfg
        self.now = None
        self.p = self.v = self.ba = None                   # of the IMU chip
        self.D, self.bz = np.eye(3), 0.0                   # correction of the IMU's attitude, and its yaw drift in rad/s
        self.P = np.diag([1e-8] * 2 + [0.5] + [1e-4] * 3 + [cfg.tilt ** 2] * 2 + [1e-8] + [cfg.acc_bias ** 2] * 3 + [cfg.yaw_bias ** 2] + [1.0] * 8)
        self.foot = [None, None]                           # planted: [x, y, z, yaw] in the room
        self.past = deque(maxlen=HIST)                     # (tick, R, p of the pelvis)
        self.shape = deque(maxlen=60)                      # (tick, link rotations, link places), every STILL ticks
        self.map, self.scan, self.seen, self.lidar_tick, self.floor_known = Patches(), None, None, None, False
        self.off_floor = 0                                  # ticks its feet have stood where no floor was believed to be
        self.fits = self.lost = 0
        self.lag_acc, self.calm = np.zeros(3), 0

    # ---- once per state
    def tick(self, state):
        imu = (state.get("senses") or {}).get("imu")
        if imu is None:
            return self._answer() if self.now is not None else None
        t, c = state["tick"], self.c
        q, a = imu["quat"], imu["acc"]
        Ri = kin.quat_mat(q)
        if self.now is None:
            self.now, self.p, self.v, self.ba, self.Ri = t, Ri @ kin.IMU_POS, np.zeros(3), np.zeros(3), Ri
            self.p[2] += 0.1
            self.P[2, 2] = 0.04
        h = (t - self.now) * 0.002
        if h < 0 or h > 0.5:                               # another life, or a long gap: start again
            self.__init__(c)
            return self.tick(state)
        if h > 0:
            z = self.bz * h
            D = self.D
            self.D = D = np.array([D[0] - z * D[1], D[1] + z * D[0], D[2]])
            self.R = R = D.dot(Ri)
            f = R.dot((a[0] - self.ba[0], a[1] - self.ba[1], a[2] - self.ba[2]))
            self.lag_acc += (f - self.lag_acc) * 0.2
            f[2] -= G
            self.v = self.v + f * h
            self.p = self.p + self.v * h
        else:
            self.R = R = self.D.dot(Ri)
        self.Ri, self.gyro, self.now = Ri, imu["gyro"], t
        self.past.append((t, R, self.p - R.dot(kin.IMU_POS)))
        if t % STILL == 0:
            self._spread(STILL * 0.002)
            Rl, pl = kin.links(state["motors"]["q"])
            self.shape.append((t, Rl, pl))
            self._feet(state["body"].get("foot_fn") or (0, 0), Rl, pl)
            self._stands()
            self._rest(imu)
            self.past[-1] = (t, self.R, self.p - self.R.dot(kin.IMU_POS))
        early = self.lidar_tick is not None and t - self.lidar_tick < GAP and self.fits > WARM
        got = None if early else read_lidar(state["senses"].get("lidar"), self.seen)
        if got:
            self.seen = state["senses"]["lidar"]["seq"]
            self._lidar(*got)
        return self._answer()

    def at(self, tick):
        """(R, p) of the pelvis on a past tick, as believed then plus what was learned since; None if too old."""
        if not self.past or tick < self.past[0][0] or tick > self.past[-1][0]:
            return None
        k = min(len(self.past) - 1, max(0, len(self.past) - 1 - (self.past[-1][0] - tick)))
        while self.past[k][0] < tick:
            k += 1
        while self.past[k][0] > tick and k:
            k -= 1
        return self.past[k][1:]

    def _answer(self):
        R, r = self.R, kin.IMU_POS
        p = self.p - R.dot(r)
        w = R.dot(self.gyro)
        rr = R.dot(r)
        v = self.v - np.array([w[1] * rr[2] - w[2] * rr[1], w[2] * rr[0] - w[0] * rr[2], w[0] * rr[1] - w[1] * rr[0]])
        return {"tick": self.now, "pos": p, "quat": kin.mat_quat(R), "R": R, "yaw": math.atan2(R[1, 0], R[0, 0]), "vel": v,
                "sigma_xy": math.sqrt(max(self.P[0, 0], self.P[1, 1])), "sigma_yaw": math.sqrt(self.P[8, 8]),
                "lidar": self.lidar_tick is not None and self.now - self.lidar_tick < 250}

    # ---- covariance
    def _spread(self, h):
        c, P = self.c, self.P
        F = np.eye(N)
        F[0, 3] = F[1, 4] = F[2, 5] = h
        F[3:6, 6:9] = -h * skew(self.lag_acc)
        F[3:6, 9:12] = -h * self.R
        F[8, 12] = h
        k = 1 - h / c.tilt_tau
        F[6, 6] = F[7, 7] = k
        P = F.dot(P).dot(F.T)
        q = np.zeros(N)
        q[3:6] = c.acc ** 2 * h
        q[6:8] = 2 * c.tilt ** 2 / c.tilt_tau * h
        q[8] = c.yaw_walk ** 2 * h
        q[9:12] = 1e-8 * h
        q[12] = 1e-10 * h
        q[13:16] = q[17:20] = c.creep ** 2 * h
        q[16] = q[20] = c.twist ** 2 * h
        P[np.arange(N), np.arange(N)] += q
        self.P = P

    def _learn(self, H, r, V, gate=None):
        """One Kalman update: r = H x + noise of covariance V. -> False if it was refused."""
        PH = self.P.dot(H.T)
        S = H.dot(PH) + V
        Si = np.linalg.inv(S)
        if gate and r.dot(Si).dot(r) > gate:
            return False
        K = PH.dot(Si)
        x = K.dot(r)
        self.P = self.P - K.dot(PH.T)
        self.P = (self.P + self.P.T) / 2
        self.p, self.v, self.ba, self.bz = self.p + x[:3], self.v + x[3:6], self.ba + x[9:12], self.bz + x[12]
        self.D = kin.exp_mat(x[6:9]).dot(self.D)
        self.R = self.D.dot(self.Ri)
        for s in (0, 1):
            if self.foot[s] is not None:
                self.foot[s] = self.foot[s] + x[FOOT[s]]
        return True

    # ---- feet
    def _feet(self, load, Rl, pl):
        c, R = self.c, self.R
        for s in (0, 1):
            Rf = R.dot(Rl[SOLE[s]])
            down = load[s] > c.load and Rf[2, 2] > math.cos(c.flat)
            if not down:
                self.foot[s] = None
                continue
            arm = R.dot(pl[SOLE[s]] - kin.IMU_POS)
            yaw = math.atan2(Rf[1, 0], Rf[0, 0])
            here = np.array([*(self.p + arm), yaw])
            H = np.zeros((4, N))
            H[0, 0] = H[1, 1] = H[2, 2] = 1.0
            H[:3, 6:9] = -skew(arm)
            H[3, 8] = 1.0
            V = np.array([c.foot ** 2] * 3 + [c.foot_yaw ** 2])
            f = FOOT[s]
            if self.foot[s] is None:                       # newly planted: remember where, as sure as the body's own place
                self.foot[s] = here
                self.P[f, :] = 0.0
                self.P[:, f] = 0.0
                HP = H.dot(self.P)
                self.P[f, :] = HP
                self.P[:, f] = HP.T
                self.P[f, f] = HP.dot(H.T) + np.diag(V)
            else:
                r = self.foot[s] - here
                r[3] = (r[3] + math.pi) % (2 * math.pi) - math.pi
                H[np.arange(4), np.arange(f.start, f.stop)] = -1.0
                if not self._learn(H, r, np.diag(V), gate=60.0):
                    self.foot[s] = None                    # it slipped or was knocked away
                    continue
            if self.floor_known or self.P[2, 2] > 1e-3:    # the sole stands on the floor
                H = np.zeros((1, N))
                H[0, f.start + 2] = 1.0
                r = np.array([kin.ANKLE - self.foot[s][2]])
                if abs(r[0]) < 0.03 or self.P[2, 2] > 1e-3:
                    self._learn(H, r, np.array([[c.sole ** 2]]))
                    self.floor_known = True

    def _stands(self):
        """Every sole that is down stands far from where the floor is believed to be, for a second on end: the belief is wrong, whatever the map says."""
        z = [f[2] - kin.ANKLE for f in self.foot if f is not None]
        if z and self.floor_known:
            self.off_floor = self.off_floor + STILL if min(map(abs, z)) > 0.06 and max(z) - min(z) < 0.03 else 0
            if self.off_floor > 500:
                self._anew()

    def _rest(self, imu):
        """Lying still, before any foot is planted: the speed is nought, which also shows what the accelerometer adds of its own."""
        g, a = imu["gyro"], imu["acc"]
        still = self.foot[0] is None and self.foot[1] is None and g[0] ** 2 + g[1] ** 2 + g[2] ** 2 < 0.02 ** 2 and abs(math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) - G) < 0.25
        self.calm = self.calm + 1 if still else 0
        if self.calm > 10:
            H = np.zeros((3, N))
            H[:, 3:6] = np.eye(3)
            self._learn(H, -self.v, np.eye(3) * 0.01 ** 2)

    # ---- lidar
    def _lidar(self, tick, pts):
        c, parts = self.c, []
        shape = {s[0]: s for s in self.shape}
        for age in np.unique(pts[:, 3]):                   # a frame is swept over 100 ms: place each slice with its own pose
            t = tick - int(round(age / 2.0))
            pose, body = self.at(t), shape.get(t) or shape.get(t - t % STILL)
            if pose is None or body is None:
                continue
            k = pts[:, 3] == age
            Rl, pl = body[1][kin.LINK["torso_link"]], body[2][kin.LINK["torso_link"]]
            q = (pts[k, :3] @ kin.LIDAR_ROT.T + kin.LIDAR_POS) @ Rl.T + pl            # in the pelvis frame
            o = Rl @ kin.LIDAR_POS + pl
            q = q[~own_body(q, o, body[1], body[2], c.body_margin)]
            R, p = pose
            start = R @ o + p
            parts.append((np.broadcast_to(start, q.shape), q @ R.T + p, np.broadcast_to(p + R @ kin.IMU_POS, q.shape)))
        if not parts:
            return
        O, X, B = (np.concatenate(z) for z in zip(*parts))
        ray = X - O
        d = np.linalg.norm(ray, axis=1)
        ray /= d[:, None]
        if not self.floor_known:
            z = self._floor(X, ray, d)
            if z is None:
                return
            H = np.zeros((1, N))
            H[0, 2] = 1.0
            self._learn(H, np.array([-z]), np.array([[1e-5]]))
            self.past = deque(((a, b, p - (0, 0, z)) for a, b, p in self.past), maxlen=HIST)
            X, O, B = X - (0, 0, z), O - (0, 0, z), B - (0, 0, z)
            self.floor_known = True
        lag = (self.now - tick) * 0.002 + 0.045
        if self.fits:
            x = self._fit(X, ray, d, B, lag)
            if x is None:
                self.lost += 1
                if self.lost >= 20:                        # after a fall, perhaps: its own height may have run away meanwhile
                    self._anew()
                return
            else:
                self.lost, self.lidar_tick = 0, tick
                dR = kin.exp_mat(x[3:])
                X, O, ray = (X - B) @ dR.T + B + x[:3], (O - B) @ dR.T + B + x[:3], ray @ dR.T
        else:
            self.lidar_tick = tick
        self.fits += 1
        self.map.add(X, ray, self._sigma(d))
        self.scan = Scan(tick, O, ray, d)

    def _anew(self):
        """The map and the frames no longer agree: a fresh map from here, and the floor is looked for again. Place and heading go on from what is believed."""
        self.map, self.scan, self.floor_known, self.lost, self.fits, self.off_floor = Patches(), None, False, 0, 0, 0
        self.foot = [None, None]
        self.P[2, 2] += 1.0

    def _sigma(self, d):
        a, b = self.c.range_sigma
        return a + (b - a) * np.clip((d - 0.2) / 9.8, 0, 1)

    def _floor(self, X, ray, d):
        """Height of the lowest broad level surface under the robot in the robot's still unanchored frame."""
        z = X[X[:, 2] < self.p[2] + 0.1, 2]
        if len(z) < 150:
            return None
        h, e = np.histogram(z, np.arange(z.min() - 0.03, z.max() + 0.03, 0.02))
        h = np.convolve(h, [1, 1, 1], "same")
        k = np.flatnonzero(h > max(60, 0.3 * h.max()))[0]
        k = k + np.argmax(h[k:k + 4])
        at = e[k] + 0.01
        for _ in range(4):
            at = z[np.abs(z - at) < 0.05].mean()
        return at

    def _fit(self, X, ray, d, B, lag):
        """Lay the frame on the map: Gauss-Newton on point-to-patch distances, held by the filter's own expectation."""
        c, m = self.c, self.map
        idx = [0, 1, 2, 6, 7, 8]
        T = np.zeros((6, N))
        T[:3, :3], T[:3, 3:6], T[3:, 6:9] = np.eye(3), -lag * np.eye(3), np.eye(3)
        prior = np.linalg.inv(T.dot(self.P).dot(T.T) + np.diag([1e-6] * 3 + [1e-7] * 3))
        x, sig = np.zeros(6), self._sigma(d)
        L = X - B
        for it in range(6):
            Y = L @ kin.exp_mat(x[3:]).T
            n, r, ok = m.match(Y + B + x[:3])
            s = np.sqrt((sig * np.einsum("ij,ij->i", n, ray)) ** 2 + (c.beam * d) ** 2 + c.map_sigma ** 2)
            wide = 0.08 if it < 2 else 0.0
            ok &= np.abs(r) < 3.0 * s + wide
            if ok.sum() < 150:
                return None
            n, r, s, Y = n[ok], r[ok], s[ok], Y[ok]
            J = np.concatenate([n, np.cross(Y, n)], 1)
            w = 1 / (s * s) / (1 + (r / (2 * s + wide)) ** 2)
            A = (J * w[:, None]).T @ J / c.trust
            b = -(J * w[:, None]).T @ r / c.trust
            dx = np.linalg.solve(A + prior, b - prior @ x)
            x = x + dx
            if np.abs(dx).max() < 2e-4 and it > 2:
                break
        info = A + 1e-3 * np.eye(6)
        z = x + np.linalg.solve(info, prior @ x)           # what the frame alone says, with the expectation taken out again
        p0, D0 = self.p, self.D
        self._learn(T, z, np.linalg.inv(info))
        turn, piv = self.D @ D0.T, p0                      # the last moments were off by the same amount: mend them too
        self.past = deque(((t, turn @ R, turn @ (p - piv) + self.p) if t > self.now - 120 else (t, R, p) for t, R, p in self.past), maxlen=HIST)
        return x


_CAPS = [(i, np.array(r["capsule"][:3]), np.array(r["capsule"][3:6]), r["capsule"][6]) for i, r in enumerate(kin.ROWS) if r["capsule"] and "hand" not in r["name"]]
_CAPS += [(kin.LINK[f"{s}_wrist_yaw_link"], np.array([0.05, 0, 0]), np.array([0.17, 0, 0]), 0.065) for s in ("left", "right")]    # the hand, any grip
_CAPS = [c for c in _CAPS if kin.ROWS[c[0]]["name"] != "torso_link"]        # the lidar sits in it and does not see it
_CI, _CA, _CB, _CR = [c[0] for c in _CAPS], np.array([c[1] for c in _CAPS]), np.array([c[2] for c in _CAPS]), np.array([c[3] for c in _CAPS])


def own_body(q, o, Rl, pl, margin):
    """Which returns q (pelvis frame, all seen from o) are the robot itself, or may be. Judged by the ray, not by its noisy end:
    judging the end would keep only the too-long readings of a worktop edge beside the hand, and push the edge back by centimetres."""
    u = q - o
    r = np.sqrt((u * u).sum(1))
    u /= r[:, None]
    a = np.einsum("nij,nj->ni", Rl[_CI], _CA) + pl[_CI]
    v = np.einsum("nij,nj->ni", Rl[_CI], _CB) + pl[_CI] - a
    w = o - a
    e, f = np.maximum((v * v).sum(1), 1e-9), (v * w).sum(1)
    c, b = u @ w.T, u @ v.T
    s = np.maximum((b * f - c * e) / np.maximum(e - b * b, 1e-9), 0)
    t = np.clip((b * s + f) / e, 0, 1)
    s = np.maximum(b * t - c, 0)
    d2 = (w * w).sum(1) + s * s + t * t * e + 2 * s * c - 2 * t * f - 2 * s * t * b
    return ((d2 < (_CR + margin) ** 2) & (s < r[:, None] + 0.2)).any(1)
