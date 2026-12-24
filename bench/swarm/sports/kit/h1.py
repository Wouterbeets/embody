"""Batched H1 bodies on HumanoidBench's own MuJoCo models, with the official reward terms in vector form.

An Event reads and drives a list of MjData, so the same code serves the trainer (its own bodies) and the
referee (the one body inside the official environment). Nothing here changes the physics.
"""
import ctypes
import os
from pathlib import Path

import mujoco
import numpy as np

SRC = Path(os.environ.get("HB_SRC", Path.home() / "humanoid-bench"))
ASSETS = SRC / "humanoid_bench" / "assets" / "envs"
SUBSTEPS, DT = 10, 0.02

# order: leg (yaw, roll, pitch, knee, ankle) L then R, torso, arm (sh pitch, sh roll, sh yaw, elbow) L then R
N = 19
MIRROR = np.array([5, 6, 7, 8, 9, 0, 1, 2, 3, 4, 10, 15, 16, 17, 18, 11, 12, 13, 14])
FLIP = np.array([-1, -1, 1, 1, 1, -1, -1, 1, 1, 1, -1, 1, -1, -1, 1, 1, -1, -1, 1.0])
Q0 = np.array([0, 0, -0.4, 0.8, -0.4, 0, 0, -0.4, 0.8, -0.4, 0, 0, 0, 0, 0.5, 0, 0, 0, 0.5])
SCALE = np.array([0.3, 0.3, 0.8, 0.8, 0.6, 0.3, 0.3, 0.8, 0.8, 0.6, 0.3, 0.8, 0.2, 0.2, 0.5, 0.8, 0.2, 0.2, 0.5])


def tolerance(x, lo, hi, margin, sigmoid="gaussian", at_margin=0.1):
    """dm_control.utils.rewards.tolerance for arrays."""
    d = np.where(x < lo, lo - x, x - hi) / margin
    if sigmoid == "gaussian":
        out = np.exp(-0.5 * (d * np.sqrt(-2 * np.log(at_margin))) ** 2)
    elif sigmoid == "linear":
        s = d * (1 - at_margin)
        out = np.where(np.abs(s) < 1, 1 - s, 0.0)
    elif sigmoid == "quadratic":
        s = d * np.sqrt(1 - at_margin)
        out = np.where(np.abs(s) < 1, 1 - s * s, 0.0)
    else:
        raise ValueError(sigmoid)
    return np.where((x >= lo) & (x <= hi), 1.0, out)


def skip_mesh_trees(m):
    """MuJoCo clears a drawing flag for every node of every mesh's search tree on each step: half the time of a robot step.
    Telling it there are none changes no physics (test_kit.py checks). Do not copy, save or cast rays with the model afterwards."""
    sizes = ctypes.cast(m._address, ctypes.POINTER(ctypes.c_int))
    if [sizes[i] for i in range(6)] == [m.nq, m.nv, m.nu, m.na, m.nbody, m.nbvh]:       # 3.x; newer versions no longer need this
        sizes[5] = 0


class Event:
    """Subclass per event: set MODEL and override extra_obs, reward, reset_state."""

    MODEL, HORIZON, EXTRA = "h1_pos_run", 1000, 0
    CADENCE = 1.5            # strides per second; the policy may bend it by RATE
    RATE = 0.4
    SYMMETRIC = True         # the second half of each stride is the mirror image of the first
    NOISE = 0.01             # HumanoidBench's own reset noise
    FAST = True              # training only: 4 ms physics and no self-collision, 3x faster. Finish with --set FAST=false
    SELF = False             # training only: with FAST, keep the robot's collisions with itself (needed for fast arm swings)
    TOUCH = ("ankle",)       # training only: robot bodies (name parts) that still collide with the world

    def __init__(self, count=1, seed=0, model=None, datas=None, train=True):
        self.m = model or mujoco.MjModel.from_xml_path(str(ASSETS / f"{self.MODEL}.xml"))
        self.d = datas or [mujoco.MjData(self.m) for _ in range(count)]
        self.k, self.rng, self.train = len(self.d), np.random.default_rng(seed), train
        self.seed = seed
        m, k = self.m, self.k
        self.substeps = SUBSTEPS
        if self.FAST and train:
            self.speed_up()
        if train and datas is None:
            skip_mesh_trees(self.m)
        joints = [m.joint(m.actuator_trnid[i, 0]).name for i in range(m.nu)]
        body = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle"]
        arm = ["shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow"]
        order = [f"left_{j}" for j in body] + [f"right_{j}" for j in body] + ["torso"] + \
                [f"left_{j}" for j in arm] + [f"right_{j}" for j in arm]
        self.act_id = np.array([joints.index(j) for j in order])            # works with and without hands
        self.qa = np.array([m.joint(j).qposadr[0] for j in order])
        self.va = np.array([m.joint(j).dofadr[0] for j in order])
        self.lo, self.hi = m.actuator_ctrlrange[self.act_id].T
        self.rest = np.zeros(m.nu)
        self.head, self.lfoot, self.rfoot = (m.site(s).id for s in ("head", "left_foot", "right_foot"))
        self.torso = m.body("torso_link").id
        s = m.sensor("pelvis_subtreelinvel")
        self.sv = slice(s.adr[0], s.adr[0] + 3)
        self.floor = m.geom("floor").id
        self.foot_geoms = [{g for g in range(m.ngeom) if m.body(m.geom_bodyid[g]).name == f"{side}_ankle_link"
                            and m.geom_contype[g]} for side in ("left", "right")]
        self.robot_geom = np.array([m.body_rootid[m.geom_bodyid[g]] == m.body("pelvis").id for g in range(m.ngeom)])
        self.nact = N + 1
        self.nobs = 13 + 3 * N + 3 + self.EXTRA
        self.qpos, self.qvel = np.zeros((k, m.nq)), np.zeros((k, m.nv))
        self.R, self.headz, self.upright = np.zeros((k, 3, 3)), np.zeros(k), np.zeros(k)
        self.com_v, self.force = np.zeros((k, 3)), np.zeros((k, m.nu))
        self.feet, self.contact = np.zeros((k, 2, 3)), np.zeros((k, 2), bool)
        self.last, self.prev = np.zeros((k, N)), np.zeros((k, N))
        self.phase, self.t = np.zeros(k), np.zeros(k, int)
        self.setup()
        if datas is None:
            for i in range(k):
                self.reset(i)

    # ---- event hooks -------------------------------------------------------------------------------------
    def setup(self): ...
    def reset_state(self, i): ...
    def extra_obs(self): return np.zeros((self.k, 0))
    def mirror_extra(self, extra): return extra
    def after_step(self, i): ...
    def reward(self): return self.official(), self.headz < 0.9, {}

    def speed_up(self):
        m, root = self.m, self.m.body("pelvis").id
        m.opt.timestep, self.substeps = 0.004, 5
        if self.SELF:
            return
        for g in np.flatnonzero(m.geom_contype | m.geom_conaffinity):
            robot = m.body_rootid[m.geom_bodyid[g]] == root
            keep = not robot or any(t in m.body(m.geom_bodyid[g]).name for t in self.TOUCH)
            free = not robot and m.geom_bodyid[g] and m.body_dofnum[m.body_rootid[m.geom_bodyid[g]]] > 0
            m.geom_contype[g], m.geom_conaffinity[g] = (0, 0) if not keep else (2, 1) if robot else (3, 3) if free else (1, 2)

    def carry_hands(self, share):
        """Training on `h1`: give the forearms this share of the Shadow Hands' weight, so one policy fits both robots."""
        for side in ("left", "right"):
            b = self.m.body(f"{side}_elbow_link").id
            own, extra = self.m.body_mass[b], 0.795 * share
            at, hand = self.m.body_ipos[b].copy(), np.array([0.423, 0, -0.018])
            total = own + extra
            self.m.body_ipos[b] = (own * at + extra * hand) / total
            self.m.body_inertia[b] += own * extra / total * ((at - hand) ** 2).sum()
            self.m.body_mass[b] = total
        mujoco.mj_setConst(self.m, self.d[0])

    # ---- body --------------------------------------------------------------------------------------------
    def reset(self, i):
        m, d = self.m, self.d[i]
        mujoco.mj_resetDataKeyframe(m, d, 0)
        d.qpos[:] += self.rng.uniform(-self.NOISE, self.NOISE, m.nq)
        self.begin(i)
        self.reset_state(i)
        mujoco.mj_forward(m, d)
        self.read(i)

    def begin(self, i):
        self.last[i] = self.prev[i] = 0
        self.phase[i], self.t[i] = 0.5 * (self.rng.random() < 0.5) if self.train else 0.0, 0

    def read(self, i):
        d = self.d[i]
        self.qpos[i], self.qvel[i] = d.qpos, d.qvel
        q = d.qpos[3:7]
        w, x, y, z = q / np.linalg.norm(q)
        self.R[i] = ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
                     (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
                     (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))
        self.headz[i], self.upright[i] = d.site_xpos[self.head, 2], d.xmat[self.torso, 8]
        self.com_v[i], self.force[i] = d.sensordata[self.sv], d.actuator_force
        self.feet[i, 0], self.feet[i, 1] = d.site_xpos[self.lfoot], d.site_xpos[self.rfoot]
        self.pairs = pairs = d.contact.geom[:d.ncon].tolist()
        for s in (0, 1):
            self.contact[i, s] = any(a in self.foot_geoms[s] or b in self.foot_geoms[s] for a, b in pairs)
        self.after_step(i)

    def ctrl(self, act):
        """Policy output (k, N+1) in the canonical (mirrored) frame -> joint targets; also advances the clock."""
        a = np.clip(act[:, :N], -4, 4)
        f = self.flipped()[:, None]
        a = np.where(f, a[:, MIRROR] * FLIP, a)
        self.prev[:], self.last[:] = self.last, a
        self.phase = (self.phase + DT * self.CADENCE * (1 + self.RATE * np.clip(act[:, N], -1, 1))) % 1.0
        return np.clip(Q0 + SCALE * a, self.lo, self.hi)

    def step(self, act):
        q = self.ctrl(act)
        for i, d in enumerate(self.d):
            d.ctrl[:] = self.rest
            d.ctrl[self.act_id] = q[i]
            mujoco.mj_step(self.m, d, self.substeps)
            self.read(i)
        self.t += 1

    def flipped(self):
        return self.phase >= 0.5 if self.SYMMETRIC else np.zeros(self.k, bool)

    def heading(self):
        return np.arctan2(self.R[:, 1, 0], self.R[:, 0, 0])

    def obs(self):
        R, yaw = self.R, self.heading()
        c, s = np.cos(yaw), np.sin(yaw)
        v, w = self.qvel[:, :3], self.qvel[:, 3:6]
        f = self.flipped()
        g = np.where(f, -1.0, 1.0)
        head = np.stack([R[:, 2, 0], g * R[:, 2, 1], R[:, 2, 2], g * 0.25 * w[:, 0], 0.25 * w[:, 1], g * 0.25 * w[:, 2],
                         0.3 * (c * v[:, 0] + s * v[:, 1]), g * (c * v[:, 1] - s * v[:, 0]), 0.5 * v[:, 2],
                         3 * (self.qpos[:, 2] - 0.95), g * np.sin(yaw), np.cos(yaw), g * np.clip(self.qpos[:, 1], -2, 2)], 1)
        parts = []
        for x in (self.qpos[:, self.qa] - Q0, 0.05 * self.qvel[:, self.va], 0.5 * self.last):
            parts.append(np.where(f[:, None], x[:, MIRROR] * FLIP, x))
        th = 2 * np.pi * (self.phase % 0.5 if self.SYMMETRIC else self.phase)
        feet = np.where(f[:, None], self.contact[:, ::-1], self.contact)
        extra = self.extra_obs()
        if self.EXTRA:
            extra = np.where(f[:, None], self.mirror_extra(extra), extra)
        return np.concatenate([head, *parts, np.sin(th)[:, None], np.cos(th)[:, None],
                               (feet[:, 0].astype(float) - feet[:, 1])[:, None], extra], 1).astype(np.float32)

    # ---- official HumanoidBench terms --------------------------------------------------------------------
    def stand(self, height=1.65, bound=0.9, div=4):
        return tolerance(self.headz, height, np.inf, height / div) * tolerance(self.upright, bound, np.inf, 1.9, "linear", 0)

    def small_control(self):
        return (4 + tolerance(self.force, 0, 0, 10, "quadratic", 0).mean(1)) / 5

    def move(self, speed):
        return (5 * tolerance(self.com_v[:, 0], speed, np.inf, speed, "linear", 0) + 1) / 6

    def official(self):
        """h1-run by default."""
        return self.small_control() * self.stand() * self.move(5.0)

    def hand_clearance(self):
        """(k,) smallest distance from forearm and fingertips to the thigh axes, in metres. Below about 0.2 the
        hands of `h1hand` strike the thighs, which FAST physics does not show."""
        if not hasattr(self, "_limbs"):
            ids = lambda part: [self.m.body(f"{s}_{part}").id for s in ("left", "right")]
            self._limbs = np.array([ids("elbow_link"), ids("hip_pitch_link"), ids("knee_link")])
        elbow, hip, knee = self._limbs
        P = np.stack([d.xpos for d in self.d]); X = np.stack([d.xmat for d in self.d]).reshape(self.k, -1, 3, 3)[:, elbow][..., 0]
        pts = np.concatenate([P[:, elbow] + r * X for r in (0.2, 0.35, 0.5)], 1)[:, :, None]      # points along both forearms
        a, b = P[:, hip][:, None], P[:, knee][:, None]
        u = np.clip(((pts - a) * (b - a)).sum(-1) / ((b - a) ** 2).sum(-1), 0, 1)[..., None]
        return np.linalg.norm(pts - a - u * (b - a), axis=-1).min((1, 2))

    # ---- shaping ------------------------------------------------------------------------------------------
    def gait(self, duty=0.4):
        """+1 when each foot is down in its own part of the stride and up otherwise, -1 when all wrong."""
        out = np.zeros(self.k)
        for s in (0, 1):
            p = (self.phase + 0.5 * s) % 1.0
            down = p < duty
            grey = (np.minimum(np.abs(p - duty), np.minimum(p, 1 - p)) < 0.05)
            ok = np.where(self.contact[:, s] == down, 1.0, -1.0)
            out += np.where(grey, 0.5, ok)
        return out / 2

    def smooth(self):
        return ((self.last - self.prev) ** 2).mean(1)
