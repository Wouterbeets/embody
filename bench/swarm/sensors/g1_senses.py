"""Extra senses for a simulated Unitree G1 with Dex3-1 hands: tactile arrays, wrist cameras, head lidar, IMU.

    rig = SenseRig(model, data, senses=("tactile", "lidar", "wrist", "imu"), seed=0, out_dir="/dev/shm/senses")
    # after every 2 ms physics step:
    state["senses"] = rig.step(tick)

Works on any compiled MuJoCo model holding the G1 (names are matched by suffix, so menagerie and RoboCasa both do).
Nothing is added to the model and the physics is never touched. Everything the robot could not know (object ids, true pose)
stays inside. See SENSORS.md for the wire format, where each number comes from, and which ones are assumptions.
"""
from __future__ import annotations

import math
import mmap
import os
import struct
from collections import deque
from dataclasses import dataclass, field

import mujoco
import numpy as np

DT = 0.002


# ------------------------------------------------------------------ settings
@dataclass
class TactileCfg:
    every: int = 5              # ticks between samples (100 Hz)                                   assumption
    delay: int = 2              # ticks until published                                           assumption
    low: float = 0.10           # N, 10 g: below this a cell reads 0                              datasheet
    high: float = 24.5          # N, 2500 g: a cell saturates here                                datasheet
    noise: tuple = (0.02, 0.03)  # N, share of reading (1 sigma)                                  assumption
    gain: float = 0.15          # cells differ by this much, fixed per robot (1 sigma)            assumption
    spread: float = 0.004       # m, how far rubber spreads a point contact                       assumption
    miss: float = 0.30          # weight of "no cell here": contacts beside an array barely register


@dataclass
class LidarCfg:                 # Livox Mid-360
    every: int = 50             # ticks per frame (10 Hz)                                          datasheet
    slices: int = 10            # a frame is swept over its 100 ms, not taken at once
    rays: int = 4000            # per frame. The real one gives 20000; fewer is cheaper and never flatters the result
    delay: int = 10             # ticks from the end of a frame until published                   assumption
    elev: tuple = (-7.0, 52.0)  # deg in the sensor's own frame                                   datasheet
    near: float = 0.10          # m, blind closer than this                                       datasheet
    far: float = 40.0           # m, 10 % reflective target                                       datasheet
    noise: tuple = (0.03, 0.02)  # m range noise at 0.2 m and from 10 m on (1 sigma, upper bound) datasheet
    angle: float = 0.15         # deg (1 sigma, upper bound)                                      datasheet
    drop: float = 0.01          # share of rays that return nothing                               assumption
    pos: tuple = (0.0002835, 0.00003, 0.428434)           # in torso_link, Unitree URDF rev_1_0
    rpy: tuple = (math.pi, 0.05112069379091391, 0.0)      # upside down: it sees 7 deg up and 52 deg down


@dataclass
class WristCfg:                 # RealSense D405, one per wrist
    every: int = 17             # ticks per frame (~30 Hz)                                         datasheet allows up to 90
    delay: int = 15             # ticks (30 ms) exposure to delivery                              assumption
    size: tuple = (212, 120)    # half of the camera's 424x240 mode, both ways
    fovy: float = 58.0          # deg                                                             datasheet
    near: float = 0.07          # m                                                               datasheet
    clip: float = 0.01          # m, nothing nearer is drawn                                      so that its own hand stays whole
    far: float = 1.0            # m, beyond this depth is thrown away                             datasheet ideal range is 0.5
    depth: tuple = (0.0005, 0.02)  # sigma = a + b z^2: 5.5 mm at 0.5 m, inside the +-2 % given    datasheet
    colour: float = 3.0         # grey levels (1 sigma)                                           assumption
    pos: tuple = (0.02, -0.02, 0.075)   # in the left wrist_yaw link; y flips on the right        assumption: aftermarket bracket
    aim: tuple = (0.165, -0.03, 0.0)    # it looks at the pinch point


@dataclass
class ImuCfg:
    delay: int = 0
    gyro: float = 5e-4          # rad/s (1 sigma)                                                  Unitree model files
    acc: float = 1e-2           # m/s^2 (1 sigma)                                                  Unitree model files
    gyro_bias: float = 1e-3     # rad/s, fixed per run (1 sigma)                                   assumption
    acc_bias: float = 0.03      # m/s^2                                                            assumption
    tilt: float = 0.004         # rad, slow roll/pitch error of the fused attitude (1 sigma)       assumption
    yaw_walk: float = 2e-4      # rad per sqrt(s); plus the gyro's own bias integrates into yaw    assumption
    pos: tuple = (0.04525, 0.0, -0.08339)                 # in pelvis, Unitree URDF


@dataclass
class SenseCfg:
    tactile: TactileCfg = field(default_factory=TactileCfg)
    lidar: LidarCfg = field(default_factory=LidarCfg)
    wrist: WristCfg = field(default_factory=WristCfg)
    imu: ImuCfg = field(default_factory=ImuCfg)


# ------------------------------------------------------------------ geometry
def quat_mat(q):
    out = np.zeros(9)
    mujoco.mju_quat2Mat(out, np.asarray(q, float))
    return out.reshape(3, 3)


def rpy_mat(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])


def look(pos, aim, up=(0.0, 0.0, 1.0)):
    """MuJoCo camera axes (looks along -z, +y up) as columns, in the frame pos and aim are given in."""
    z = np.subtract(pos, aim).astype(float)
    z /= np.linalg.norm(z)
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], axis=1)


def wrist_pose(cfg, side):
    """(R, p) of a wrist camera in its wrist_yaw link."""
    s = 1.0 if side == "l" else -1.0
    p, a = (np.array([v[0], v[1] * s, v[2]]) for v in (cfg.pos, cfg.aim))
    return look(p, a), p


def body_id(model, *tails):
    for tail in tails:
        for b in range(model.nbody):
            if (model.body(b).name or "").endswith(tail):
                return b
    raise KeyError(f"no body ending in {tails}")


# ------------------------------------------------------------------ files for the big frames
HEAD = "<IIQQIII"               # magic, version, seq (bit 63: being written), capture tick, rows, cols, bytes
MAGIC, BUSY = 0x534E5345, 1 << 63


class FrameFile:
    """One latest frame behind a seqlock, the way the head camera's retina file works. Header 64 bytes, then the payload."""

    def __init__(self, path, size):
        self.path, self.seq = path, 0
        with open(path, "wb") as f:
            f.truncate(64 + size)
        fd = os.open(path, os.O_RDWR)
        self.mm = mmap.mmap(fd, 64 + size)
        os.close(fd)

    def put(self, raw, tick, rows, cols):
        n = self.seq + 1
        struct.pack_into(HEAD, self.mm, 0, MAGIC, 1, n | BUSY, tick, rows, cols, len(raw))
        self.mm[64:64 + len(raw)] = raw
        struct.pack_into("<Q", self.mm, 8, n)
        self.seq = n


def read_frame(path):
    """-> (seq, tick, rows, cols, bytes) or None while it is being written. For tests and numpy users."""
    with open(path, "rb") as f:
        raw = f.read()
        f.seek(8)
        again = struct.unpack("<Q", f.read(8))[0]
    _, _, seq, tick, rows, cols, n = struct.unpack_from(HEAD, raw)
    return None if seq & BUSY or seq != again or not seq else (seq, tick, rows, cols, raw[64:64 + n])


# ------------------------------------------------------------------ hands
# The 9 arrays of one hand in wire order: 33 cells. Cell places are for the LEFT hand (y flips on the right).
ARRAYS = (("thumb_pad", 4), ("thumb_tip", 3), ("middle_pad", 4), ("middle_tip", 3), ("index_pad", 4), ("index_tip", 3),
          ("palm_a", 4), ("palm_b", 4), ("palm_c", 4))
CELLS = 33


def _cells():
    """[(link, place, outward normal)] of the left hand, projected onto the mesh later."""
    out, g = [], 0.0045                                  # half the pitch of a 2x2 array
    for link in ("thumb_2", "middle_1", "index_1"):
        for along in (0.014, 0.023):                     # pad 2x2, then the tip 3x1 across the finger
            for z in (-g, g):
                out.append((link, along, z))
        for z in (-0.007, 0.0, 0.007):
            out.append((link, 0.040, z))
    cells = [(l, (0.0, -a, z), (1.0, 0.0, 0.0)) if l == "thumb_2" else (l, (a, 0.0, z), (0.0, -1.0, 0.0)) for l, a, z in out]
    for cx, cz in ((0.105, 0.024), (0.105, -0.024), (0.075, 0.0)):        # palm: behind index, behind middle, heel
        cells += [("wrist", (cx + i, 0.0, cz + k), (0.0, -1.0, 0.0)) for i in (-g, g) for k in (-g, g)]
    return cells


class Tactile:
    def __init__(self, m, cfg, rng):
        self.m, self.cfg, self.rng = m, cfg, rng
        self.link, self.pos, self.nrm = [], np.zeros((2, CELLS, 3)), np.zeros((2, CELLS, 3))
        probe = mujoco.MjData(m)
        mujoco.mj_kinematics(m, probe)
        for h, side in enumerate(("left", "right")):
            s = 1.0 if h == 0 else -1.0
            links = []
            for i, (link, p, n) in enumerate(_cells()):
                b = body_id(m, f"{side}_wrist_yaw_link") if link == "wrist" else body_id(m, f"{side}_hand_{link}_link")
                links.append(b)
                p, n = np.array([p[0], p[1] * s, p[2]]), np.array([n[0], n[1] * s, n[2]])
                self.pos[h, i], self.nrm[h, i] = self._surface(probe, b, p, n), n
            self.link.append(np.array(links))
        self.gain = 1.0 + cfg.gain * rng.standard_normal((2, CELLS))
        self.hand = {}                                   # geom -> (hand, body)
        for h in (0, 1):
            for b in set(self.link[h].tolist()):
                for g in range(m.body_geomadr[b], m.body_geomadr[b] + m.body_geomnum[b]):
                    self.hand[g] = (h, b)

    def _surface(self, d, b, p, n):
        """Slide a cell inward along its normal until it lies on the link's own mesh."""
        R, o = d.xmat[b].reshape(3, 3), d.xpos[b]
        start, best = p + 0.06 * n, None
        for g in range(self.m.body_geomadr[b], self.m.body_geomadr[b] + self.m.body_geomnum[b]):
            if self.m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
                r = mujoco.mj_rayMesh(self.m, d, g, o + R @ start, R @ -n)
                if r >= 0 and (best is None or r < best):
                    best = r
        return p if best is None else start - best * n

    def sample(self, d):
        f = np.zeros((2, CELLS))
        w = np.zeros(6)
        for i in range(d.ncon):
            c = d.contact[i]
            for g, sign in ((int(c.geom1), 1.0), (int(c.geom2), -1.0)):
                if g not in self.hand:
                    continue
                h, b = self.hand[g]
                mujoco.mj_contactForce(self.m, d, i, w)
                if w[0] <= 0.0:
                    continue
                R = d.xmat[b].reshape(3, 3)
                p, out = R.T @ (c.pos - d.xpos[b]), R.T @ (sign * c.frame[:3])
                k = self.link[h] == b
                k &= self.nrm[h] @ out > 0.35            # the back of a finger feels nothing
                e = np.where(k, np.exp(-((self.pos[h] - p) ** 2).sum(1) / (2 * self.cfg.spread ** 2)), 0.0)
                f[h] += w[0] * e / (e.sum() + self.cfg.miss)
        a, b = self.cfg.noise
        f = f * self.gain
        f += self.rng.standard_normal(f.shape) * (a + b * f)
        return np.where(f < self.cfg.low, 0.0, np.minimum(f, self.cfg.high)).round(2)


# ------------------------------------------------------------------ lidar
class Lidar:
    GOLD = (0.7548776662466927, 0.5698402909980532)     # low-discrepancy steps: like the real scan, no two frames repeat

    def __init__(self, m, cfg, rng, groups=None):
        self.m, self.cfg, self.rng, self.n = m, cfg, rng, 0
        self.body = body_id(m, "torso_link")            # it sits inside the head, which is part of this body
        self.R, self.p = rpy_mat(*cfg.rpy), np.array(cfg.pos)
        self.groups = None if groups is None else np.array(groups, dtype=np.uint8)
        self.per = cfg.rays // cfg.slices
        self.parts = []

    def pose(self, d):
        T = d.xmat[self.body].reshape(3, 3)
        return T @ self.R, d.xpos[self.body] + T @ self.p

    def slice(self, d, k):
        c, n = self.cfg, self.per
        i = self.n + np.arange(n)
        self.n += n
        az = 2 * np.pi * ((i * self.GOLD[0]) % 1.0)
        lo, hi = np.radians(c.elev)
        el = lo + (hi - lo) * ((i * self.GOLD[1]) % 1.0)
        def unit(a, e):
            return np.stack([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)], 1)
        say, (R, p) = unit(az, el), self.pose(d)
        s = math.radians(c.angle)
        real = unit(az + s * self.rng.standard_normal(n), el + s * self.rng.standard_normal(n)) @ R.T
        gid = np.zeros(1, np.int32)         # one at a time: mj_multiRay with a body left out looks through nearby edges (MuJoCo 3.3.1)
        dist = np.array([mujoco.mj_ray(self.m, d, p, u, self.groups, 1, self.body, gid) for u in real])
        a, b = c.noise
        r = dist + self.rng.standard_normal(n) * (a + (b - a) * np.clip((dist - 0.2) / 9.8, 0, 1))
        ok = (dist > c.near) & (dist < c.far) & (self.rng.random(n) > c.drop)
        age = np.full(ok.sum(), (c.slices - 1 - k) * c.every / c.slices * DT * 1000.0)
        self.parts.append(np.concatenate([say[ok] * r[ok, None], age[:, None]], 1).astype(np.float32))

    def frame(self):
        out, self.parts = np.concatenate(self.parts), []
        return out


# ------------------------------------------------------------------ wrist cameras
class Wrist:
    def __init__(self, m, cfg, rng, scene_option=None):
        self.m, self.cfg, self.rng, self.opt = m, cfg, rng, scene_option
        self.link = {"l": body_id(m, "left_wrist_yaw_link"), "r": body_id(m, "right_wrist_yaw_link")}
        self.pose = {s: wrist_pose(cfg, s) for s in "lr"}
        if m.ncam == 0:
            raise ValueError("the model needs one camera of any kind to borrow")
        m.vis.global_.offwidth, m.vis.global_.offheight = max(m.vis.global_.offwidth, cfg.size[0]), max(m.vis.global_.offheight, cfg.size[1])
        soft, m.vis.quality.offsamples = int(m.vis.quality.offsamples), 0
        self.eye = mujoco.Renderer(m, height=cfg.size[1], width=cfg.size[0])
        m.vis.quality.offsamples = soft
        for flag in (mujoco.mjtRndFlag.mjRND_SHADOW, mujoco.mjtRndFlag.mjRND_REFLECTION):
            self.eye.scene.flags[flag] = 0              # software rendering: they cost most and teach nothing here

    def _draw(self, d):
        """One pass for colour and depth together; mujoco.Renderer would draw everything twice."""
        (w, h), r, m = self.cfg.size, self.eye, self.m
        r.update_scene(d, camera=0, **({"scene_option": self.opt} if self.opt else {}))
        r._gl_context.make_current()
        r._mjr_context.readDepthMap = mujoco.mjtDepthMap.mjDEPTH_ZEROFAR
        box, rgb, z = mujoco.MjrRect(0, 0, w, h), np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.float32)
        mujoco.mjr_render(box, r.scene, r._mjr_context)
        mujoco.mjr_readPixels(rgb, z, box, r._mjr_context)
        near, far = m.vis.map.znear * m.stat.extent, m.vis.map.zfar * m.stat.extent
        return rgb[::-1], (near * far / (near + z * (far - near)))[::-1]

    def shoot(self, d, side):
        """-> (rgb uint8 HxWx3, depth in 0.1 mm uint16 HxW, 0: no depth). Borrows camera 0 for the moment of the picture."""
        m, c, b = self.m, self.cfg, self.link[side]
        R, p = self.pose[side]
        T = d.xmat[b].reshape(3, 3)
        keep, znear = (d.cam_xpos[0].copy(), d.cam_xmat[0].copy(), float(m.cam_fovy[0])), float(m.vis.map.znear)
        try:
            m.vis.map.znear = c.clip / m.stat.extent      # MuJoCo's own limit grows with the scene: 8 cm in a kitchen
            d.cam_xpos[0], d.cam_xmat[0], m.cam_fovy[0] = d.xpos[b] + T @ p, (T @ R).ravel(), c.fovy
            rgb, z = self._draw(d)
        finally:
            d.cam_xpos[0], d.cam_xmat[0], m.cam_fovy[0] = keep
            m.vis.map.znear = znear
        rgb = np.clip(rgb + self.rng.normal(0, c.colour, rgb.shape), 0, 255).astype(np.uint8)
        gy, gx = np.gradient(z)
        edge = np.hypot(gx, gy) > 0.02 + 0.1 * z         # stereo has no answer where depth jumps
        z = z + self.rng.standard_normal(z.shape) * (c.depth[0] + c.depth[1] * z * z)
        z = np.where((z < c.near) | (z > c.far) | edge, 0.0, z)
        return rgb, (z * 1e4).astype(np.uint16)

    def close(self):
        self.eye.close()


# ------------------------------------------------------------------ IMU
class Imu:
    def __init__(self, m, cfg, rng):
        self.m, self.cfg, self.rng = m, cfg, rng
        self.body = body_id(m, "pelvis")
        self.gb, self.ab = cfg.gyro_bias * rng.standard_normal(3), cfg.acc_bias * rng.standard_normal(3)
        self.tilt, self.yaw = cfg.tilt * rng.standard_normal(2), 0.0
        self.last = None

    def sample(self, d):
        c, r, b = self.cfg, self.rng, self.body
        R, v, p = d.xmat[b].reshape(3, 3), np.zeros(6), np.array(c.pos)
        mujoco.mj_objectVelocity(self.m, d, mujoco.mjtObj.mjOBJ_XBODY, b, v, 1)
        w = v[:3]
        now = R @ (v[3:] + np.cross(w, p))               # the chip's own velocity in the world: its change per tick is what it feels
        acc = R.T @ ((now - (now if self.last is None else self.last)) / DT + (0.0, 0.0, 9.81))
        self.last = now
        self.tilt += -self.tilt * DT / 20.0 + c.tilt * math.sqrt(2 * DT / 20.0) * r.standard_normal(2)
        self.yaw += self.gb[2] * DT + c.yaw_walk * math.sqrt(DT) * r.standard_normal()
        q = np.zeros(4)
        mujoco.mju_mat2Quat(q, (rpy_mat(0, 0, self.yaw) @ R @ rpy_mat(self.tilt[0], self.tilt[1], 0.0)).ravel())
        return {"gyro": (w + self.gb + c.gyro * r.standard_normal(3)).round(5).tolist(),
                "acc": (acc + self.ab + c.acc * r.standard_normal(3)).round(4).tolist(), "quat": q.round(6).tolist()}


# ------------------------------------------------------------------ the rig
class SenseRig:
    ALL = ("tactile", "lidar", "wrist", "imu")

    def __init__(self, model, data, senses=ALL, seed=0, out_dir=None, cfg=None, ray_groups=None, scene_option=None):
        """ray_groups: six 0/1 flags, geom groups the lidar can hit (None: all). scene_option: MjvOption for the wrist cameras."""
        bad = set(senses) - set(self.ALL)
        if bad:
            raise ValueError(f"unknown senses {bad}")
        self.m, self.d, self.cfg, self.on = model, data, cfg or SenseCfg(), tuple(senses)
        rng = lambda k: np.random.default_rng([seed, k])          # one stream each: switching a sense on never changes another
        self.out_dir = out_dir
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        self.tactile = Tactile(model, self.cfg.tactile, rng(1)) if "tactile" in senses else None
        self.lidar = Lidar(model, self.cfg.lidar, rng(2), ray_groups) if "lidar" in senses else None
        self.wrist = Wrist(model, self.cfg.wrist, rng(3), scene_option) if "wrist" in senses else None
        self.imu = Imu(model, self.cfg.imu, rng(4)) if "imu" in senses else None
        self.files, self.queue, self.frames, self.now, self.seq = {}, deque(), {}, {}, {}
        w, h = self.cfg.wrist.size
        if out_dir and self.lidar:
            self.files["lidar"] = FrameFile(os.path.join(out_dir, "lidar.bin"), self.cfg.lidar.rays * 16)
        if out_dir and self.wrist:
            self.files.update({f"wrist_{s}": FrameFile(os.path.join(out_dir, f"wrist_{s}.bin"), w * h * 5) for s in "lr"})

    def _later(self, due, name, tick, value):
        self.queue.append((due, name, tick, value))

    def step(self, tick):
        """Call once per 2 ms tick, after the physics. Returns the JSON-ready `senses` block. Raw arrays: rig.frames[name]."""
        d, c = self.d, self.cfg
        if self.tactile and tick % c.tactile.every == 0:
            self._later(tick + c.tactile.delay, "tactile", tick, self.tactile.sample(d))
        if self.lidar:
            every, n = c.lidar.every, c.lidar.slices
            k, rest = divmod(tick % every, every // n)
            if rest == 0:
                if k == 0:
                    self.lidar.parts = []
                self.lidar.slice(d, k)
                if k == n - 1 and len(self.lidar.parts) == n:
                    self._later(tick + c.lidar.delay, "lidar", tick, self.lidar.frame())
        if self.wrist:
            for s, phase in (("l", 0), ("r", c.wrist.every // 2)):
                if tick % c.wrist.every == phase:
                    self._later(tick + c.wrist.delay, f"wrist_{s}", tick, self.wrist.shoot(d, s))
        if self.imu:
            self.now["imu"] = {"tick": tick, **self.imu.sample(d)}
        for item in [q for q in self.queue if q[0] <= tick]:
            self.queue.remove(item)
            self._publish(*item[1:])
        return dict(self.now)

    def _publish(self, name, tick, value):
        self.frames[name] = (tick, value)
        self.seq[name] = seq = self.seq.get(name, 0) + 1
        note = {"seq": seq, "tick": tick}
        if name == "tactile":
            note.update(l=value[0].tolist(), r=value[1].tolist())
        elif name == "lidar":
            note["n"] = len(value)
            if name in self.files:
                self.files[name].put(value.tobytes(), tick, len(value), 4)
        else:
            rgb, z = value
            note.update(h=rgb.shape[0], w=rgb.shape[1])
            if name in self.files:
                self.files[name].put(rgb.tobytes() + z.tobytes(), tick, *rgb.shape[:2])
        if name in self.files:
            note["path"] = self.files[name].path
        self.now[name] = note

    def close(self):
        if self.wrist:
            self.wrist.close()
