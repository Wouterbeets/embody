"""Obstacle course bodies: one commanded walker on flat ground, then one child per terrain that starts from it.

The walker follows a line (origin, direction) at a commanded speed, so a maze is a list of lines and a lane between
poles is one line. Children append what their terrain adds to the observation and train on the official reward.
"""
import mujoco
import numpy as np

from h1 import ASSETS, DT, FLIP, MIRROR, N, SCALE, Event, Q0, tolerance

wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi


def carry_hands(m):
    """The fingered H1 is the plain one plus 0.8 kg per hand, so a lump on each forearm trains one policy for both."""
    h = mujoco.MjModel.from_xml_path(str(ASSETS / "h1hand_pos_walk.xml"))
    d = mujoco.MjData(h)
    mujoco.mj_kinematics(h, d); mujoco.mj_comPos(h, d)
    for side in ("left", "right"):
        i, e = m.body(f"{side}_elbow_link").id, h.body(f"{side}_elbow_link").id
        R = d.xmat[e].reshape(3, 3)
        hand = [b for b in range(e + 1, h.nbody) if h.body(b).name.startswith(side[0] + "h_")]
        mass = h.body_mass[hand].sum()
        spot = R.T @ ((h.body_mass[hand, None] * d.xipos[hand]).sum(0) / mass - d.xpos[e])
        total = m.body_mass[i] + mass
        com = (m.body_mass[i] * m.body_ipos[i] + mass * spot) / total
        gap = np.linalg.norm(spot - m.body_ipos[i])
        m.body_inertia[i] += m.body_mass[i] * mass / total * gap ** 2 * np.array([1, 1, 1])     # generous about the long axis
        m.body_ipos[i], m.body_mass[i] = com, total
    mujoco.mj_setConst(m, mujoco.MjData(m))


class Walker(Event):
    MODEL, EXTRA = "h1_pos_walk", 1
    BASE, SPAN = Q0, SCALE
    CADENCE, RATE = 1.4, 0.5
    LOADED = True                                          # training only: half of the workers carry the weight of the hands
    SOLID = False                                          # training only: keep every collision, also leg against leg
    NUDGE = 0.0                                            # training only: size of random shoves, m/s and rad/s

    def __init__(self, count=1, seed=0, model=None, datas=None, train=True):
        if model is None:
            model = mujoco.MjModel.from_xml_path(str(ASSETS / f"{self.MODEL}.xml"))
            if train and self.LOADED and seed % 2:
                carry_hands(model)
        super().__init__(count, seed, model, datas, train)

    def setup(self):
        self.th, self.org = np.zeros(self.k), np.zeros((self.k, 2))     # the line to follow
        self.v = np.ones(self.k)                                        # speed along it

    def speed_up(self):
        if self.SOLID:
            self.m.opt.timestep, self.substeps = 0.004, 5
        else:
            super().speed_up()

    # ---- the line -----------------------------------------------------------------------------------------
    def along(self, vec):
        c, s = np.cos(self.th), np.sin(self.th)
        return c * vec[:, 0] + s * vec[:, 1], c * vec[:, 1] - s * vec[:, 0]

    def track(self):
        s, lat = self.along(self.qpos[:, :2] - self.org)
        vs, vl = self.along(self.com_v)
        return s, lat, vs, vl, wrap(self.heading() - self.th)

    def ground(self, x):
        return np.zeros_like(x)

    def extra_obs(self):
        return self.v[:, None]

    def step(self, act):
        if self.NUDGE and self.train:
            for i in np.flatnonzero(self.rng.random(self.k) < 1 / 100):
                self.d[i].qvel[:6] += self.rng.normal(0, self.NUDGE, 6) * [1, 1, 0.3, 1, 1, 1]
        super().step(act)

    def ctrl(self, act):
        a = np.clip(act[:, :N], -4, 4)
        a = np.where(self.flipped()[:, None], a[:, MIRROR] * FLIP, a)
        self.prev[:], self.last[:] = self.last, a
        self.phase = (self.phase + DT * self.CADENCE * (1 + self.RATE * np.clip(act[:, N], -1, 1))) % 1.0
        return np.clip(self.BASE + self.SPAN * a, self.lo, self.hi)

    def obs(self):
        R, yaw, w = self.R, self.heading(), self.qvel[:, 3:6]
        _, lat, _, _, off = self.track()
        c, s, v = np.cos(yaw), np.sin(yaw), self.qvel[:, :3]
        f = self.flipped()
        g = np.where(f, -1.0, 1.0)
        z = self.qpos[:, 2] - self.ground(self.qpos[:, 0])
        cols = [R[:, 2, 0], g * R[:, 2, 1], R[:, 2, 2], g * 0.25 * w[:, 0], 0.25 * w[:, 1], g * 0.25 * w[:, 2],
                0.5 * (c * v[:, 0] + s * v[:, 1]), g * (c * v[:, 1] - s * v[:, 0]), 0.5 * v[:, 2],
                3 * (z - 0.95), g * np.sin(off), np.cos(off), g * np.clip(2 * lat, -2, 2)]
        for x in (self.qpos[:, self.qa] - self.BASE, 0.05 * self.qvel[:, self.va], 0.5 * self.last):
            x = np.where(f[:, None], x[:, MIRROR] * FLIP, x)
            cols.extend(x.T)
        th = 2 * np.pi * (self.phase % 0.5)
        feet = np.where(f[:, None], self.contact[:, ::-1], self.contact)
        cols += [np.sin(th), np.cos(th), feet[:, 0].astype(float) - feet[:, 1]]
        e = self.extra_obs()
        cols.extend(np.where(f[:, None], self.mirror_extra(e), e).T)
        return np.stack(cols, 1).astype(np.float32)

    def gait(self, duty=0.55):
        """Feet down in their own part of the stride while walking, both down while standing."""
        return np.where(self.v > 0.15, super().gait(duty), self.contact.mean(1) * 2 - 1)


class Train(Walker):
    """Random speeds, corners and nudges."""
    HORIZON = 600

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        self.th[i] = r.uniform(-np.pi, np.pi)
        yaw = self.th[i] + r.normal(0, 0.3)
        d.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
        self.org[i] = r.normal(0, 0.2, 2)
        self.v[i] = r.uniform(0.4, 2.3) if r.random() < 0.8 else 0.0

    def step(self, act):
        super().step(act)
        r = self.rng
        for i in np.flatnonzero(r.random(self.k) < 1 / 150):
            u = r.random()
            if u < 0.5:                                      # a corner: a new line through a point just ahead
                c, s = np.cos(self.th[i]), np.sin(self.th[i])
                self.org[i] = self.qpos[i, :2] + r.uniform(0, 0.5) * np.array([c, s]) + r.normal(0, 0.1, 2)
                self.th[i] = wrap(self.th[i] + r.choice([-1, 1]) * r.choice([np.pi / 2, r.uniform(0, 1.6)]))
            elif u < 0.9:
                self.v[i] = r.uniform(0.4, 2.3) if r.random() < 0.75 else 0.0
            else:
                self.d[i].qvel[:2] += r.normal(0, 0.3, 2)

    def reward(self):
        _, lat, vs, vl, off = self.track()
        room = np.maximum(self.v, 0.6)
        speed = np.clip(1 - np.abs(vs - self.v) / room, 0, 1)
        good = self.small_control() * self.stand()
        r = good * (0.4 + 1.6 * speed) + 0.3 * np.exp(-(off / 0.4) ** 2) + 0.3 * np.exp(-(lat / 0.25) ** 2) \
            + 0.3 * self.gait() * (self.t > 25) - 0.05 * self.smooth() - 0.2 * np.minimum(vl ** 2, 4) \
            - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": good * speed, "speed": speed, "lat": np.abs(lat), "off": np.abs(off)}


# ---- ground that goes up and down ------------------------------------------------------------------------------
STEP, TREAD, FIRST = 0.18, 0.6, 0.5
CENTRES = 3.2 + 6.0 * np.arange(4)
HALVES = np.array([2.7, 2.1, 1.5, 0.9, 0.3])


class Climber(Walker):
    """Stairs: the course is fixed, so the ground height is a formula. The body sees where the next edges are."""
    MODEL, SPEED = "h1_pos_stair", 1.15
    AHEAD = np.array([-0.3, 0.0, 0.3, 0.6, 0.9, 1.2])
    EXTRA = 1 + 2 + len(AHEAD) + 2 * 4
    TOP = 1.0                                              # training only: step height as a fraction of the real one

    def ground(self, x):
        d = np.abs(np.asarray(x)[..., None] - CENTRES).min(-1)
        return STEP * self.TOP * (d[..., None] < HALVES).sum(-1)

    def edge(self, x):
        p = 2 * np.pi * (x - FIRST) / TREAD
        return np.sin(p), np.cos(p)

    def extra_obs(self):
        x = self.qpos[:, 0]
        here = self.ground(x)
        out = [self.v, *self.edge(x), *(4 * (self.ground(x + a) - here) for a in self.AHEAD)]
        for s in (0, 1):
            fx, fz = self.feet[:, s, 0], self.feet[:, s, 2]
            under = self.ground(fx)
            out += [*self.edge(fx), np.clip(4 * (fz - under), -2, 4), np.clip(4 * (self.ground(fx + 0.3) - under), -2, 2)]
        return np.stack(out, 1)

    def mirror_extra(self, e):
        n = 3 + len(self.AHEAD)
        return np.concatenate([e[:, :n], e[:, n + 4:], e[:, n:n + 4]], 1)

    def tall(self):
        out = np.ones(self.k)
        for s in (0, 1):
            out = out * tolerance(self.headz - self.feet[:, s, 2], 1.2, np.inf, 0.45)
        return out * tolerance(self.upright, 0.5, np.inf, 1.9, "linear", 0)

    def official(self):
        return self.tall() * self.small_control() * self.move(1.0)


class Slider(Climber):
    """Slides: 19 degree ramps, 1.75 m high, up and down."""
    MODEL = "h1_pos_slide"

    def ground(self, x):
        x = np.asarray(x)
        p = np.abs((x - 0.3) % 10 - 5)
        return np.where((x > 0.3) & (x < 90.3), 1.75 * (1 - p / 5), 0.0)

    def edge(self, x):
        return np.zeros_like(x), np.zeros_like(x)


class ClimbTraining:
    VALLEY, FASTEST, START = 0.0, 9.0, 0.3                 # START: share of episodes from the real start line
    HORIZON, SPREAD, RISE = 1000, 24.0, 0.0                # RISE: share of the run spent raising the steps

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        self.th[i], self.v[i] = 0, self.SPEED
        self.org[i] = 0
        if r.random() > self.START:
            x = r.uniform(-0.5, self.SPREAD)
            if self.VALLEY and r.random() < 0.6:           # come down into the foot of the next flight, where most falls are
                x = self.VALLEY + 6 * r.integers(0, 4) - r.uniform(0, 3)
            d.qpos[0], d.qpos[1] = x, r.normal(0, 0.3)
            d.qpos[2] = 1.0 + self.ground(x + np.linspace(-0.15, 0.2, 8)).max()
            d.qvel[0] = r.uniform(0, 1.0)

    def after_step(self, i):
        d = self.d[i]
        if not hasattr(self, "toe"):
            self.toe, self.ankle = np.zeros((self.k, 2, 2)), [self.m.body(f"{s}_ankle_link").id for s in ("left", "right")]
        for s, b in enumerate(self.ankle):
            self.toe[i, s] = self.feet[i, s, 0] + 0.2 * d.xmat[b, 0], self.feet[i, s, 2] + 0.2 * d.xmat[b, 6] - 0.02

    def step(self, act):
        if self.RISE and isinstance(self, Climber) and not isinstance(self, Slider):
            top = float(np.clip(0.25 + 0.75 * getattr(self, "progress", 0) / self.RISE, 0, 1))
            if top > self.TOP or not hasattr(self, "steps"):
                self.raise_steps(top)
        super().step(act)

    def raise_steps(self, top):
        m = self.m
        if not hasattr(self, "steps"):
            self.steps = [g for g in range(m.ngeom) if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX
                          and abs(m.geom_size[g, 2] - STEP / 2) < 1e-6]
            self.level = np.round(m.geom_pos[self.steps, 2] / STEP - 0.5)
        type(self).TOP = top
        m.geom_size[self.steps, 2] = STEP * top / 2
        m.geom_pos[self.steps, 2] = (self.level + 0.5) * STEP * top

    def reward(self):
        _, lat, vs, vl, off = self.track()
        q = self.official()
        slip = sum(self.contact[:, s] * np.minimum((self.feet[:, s, 0] - self.was[:, s, 0]) ** 2 / DT ** 2, 4) for s in (0, 1)) \
            if hasattr(self, "was") else 0
        stub = np.zeros(self.k)
        if hasattr(self, "was"):                           # a toe that swings forward lower than the ground just ahead of it
            fast = (self.feet[:, :, 0] - self.was[:, :, 0]) / DT > 0.4
            stub = (fast * np.clip(self.ground(self.toe[:, :, 0] + 0.08) + 0.03 - self.toe[:, :, 1], 0, 0.1)).sum(1) * 10
        self.was = self.feet.copy()
        r = 2 * q + 0.2 * self.gait() * (self.t > 25) + 0.2 - 0.04 * self.smooth() - 0.3 * off ** 2 \
            - 0.2 * np.minimum(np.abs(lat), 2) - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1) - 0.05 * slip \
            - 0.6 * stub - np.minimum(np.maximum(vs - self.FASTEST, 0), 1)
        tilt = self.headz - self.ground(self.qpos[:, 0])
        dead = (tilt < 0.95) | (self.upright < 0.4)
        return r, dead, {"official": q, "vs": vs, "dist": self.qpos[:, 0].copy(), "lat": np.abs(lat), "stub": stub}


class Stair(ClimbTraining, Climber):
    RISE, VALLEY, FASTEST = 0.25, 6.2, 1.3


class Slide(ClimbTraining, Slider):
    SPREAD = 28.0


# ---- the lane between poles --------------------------------------------------------------------------------------
class Lane(Walker):
    """Poles stand every 0.75 m across, staggered by half a pitch, so y = 0.375 is a straight lane 0.65 m wide."""
    MODEL, SPEED, Y = "h1_pos_pole", 0.9, 0.375
    WIDE = 0.305                                           # half width allowed around the lane centre while training
    HAND = 0.055                                           # radius kept clear around each hand; the fingered hand needs 0.13

    def setup(self):
        super().setup()
        m = self.m
        self.org[:, 1], self.v[:] = self.Y, self.SPEED
        self.poles = {g for g in range(m.ngeom) if (m.geom(g).name or "").startswith("pole_r")}
        self.hit, self.width = np.zeros(self.k, bool), np.zeros(self.k)
        self.arm = [m.body(f"{s}_{b}_link").id for s in ("left", "right") for b in ("shoulder_roll", "shoulder_yaw", "elbow", "knee", "ankle")]
        self.sites = [m.site(s).id for s in ("left_hand", "right_hand")]

    def after_step(self, i):
        d = self.d[i]
        self.width[i] = max(np.abs(d.xpos[self.arm, 1] - self.Y).max() + 0.055, np.abs(d.site_xpos[self.sites, 1] - self.Y).max() + self.HAND)
        self.hit[i] = any(a in self.poles or b in self.poles for a, b in self.pairs)

    def official(self):
        still = self.small_control() * self.stand()
        return (0.5 * still + 0.5 * self.move(0.5)) * np.where(self.hit, 0.1, 1.0)


class Pole(Lane):
    HORIZON = 1000

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        if r.random() < 0.5:
            d.qpos[0], d.qpos[1] = r.uniform(0, 18), self.Y + r.normal(0, 0.03)
            d.qvel[0] = r.uniform(0, 0.8)
        else:
            d.qpos[1] += r.normal(0, 0.03)

    def reward(self):
        _, lat, vs, vl, off = self.track()
        q, x = self.official(), self.qpos[:, 0]
        wide = np.clip(self.width - self.WIDE, 0, 0.3) * (x > 1.2)
        r = 2 * q + 0.2 * self.gait() * (self.t > 25) + 0.2 - 0.05 * self.smooth() - 0.3 * off ** 2 \
            - 0.5 * np.minimum(np.abs(lat), 1) - 6 * wide - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": q, "hits": self.hit, "width": self.width.copy(), "vs": vs, "dist": x.copy()}


# ---- the maze ------------------------------------------------------------------------------------------------------
GOALS = np.array([[0, 0], [3, 0], [3, 6], [6, 6], [6, 6.0]])
TURN = np.array([0, 0, np.pi / 2, 0, np.pi / 2])


class Route(Walker):
    """Line by line through the corridors, then stand on the last mark. stage counts the marks already passed."""
    MODEL, SPEED = "h1_pos_maze", 2.05
    EXTRA = 3                                              # speed, distance to the end of this line, last line or not

    def setup(self):
        super().setup()
        m = self.m
        self.stage = np.zeros(self.k, int)
        self.walls = {g for g in range(m.ngeom) if (m.geom(g).name or "").startswith("block_collision")}
        self.hit = np.zeros(self.k, bool)
        self.bonus, self.left = np.zeros(self.k), np.zeros(self.k)
        self.fresh, self.at = np.ones(self.k, bool), np.zeros((self.k, 2))
        self.pelvis, self.imu = m.body("pelvis").id, m.site("imu").id

    def begin(self, i):
        super().begin(i)
        self.stage[i], self.fresh[i] = 0, True

    def after_step(self, i):
        self.bonus[i] = 0
        self.hit[i] = any(a in self.walls or b in self.walls for a, b in self.pairs)
        p, self.at[i] = self.d[i].xpos[self.pelvis, :2], self.d[i].site_xpos[self.imu, :2]
        if self.fresh[i]:                                  # the referee hands out marks after steps, not at the reset
            self.fresh[i] = False
        elif self.stage[i] < 4 and np.hypot(*(p - GOALS[self.stage[i]])) < 0.4:
            self.stage[i] += 1
            self.bonus[i] = 100.0 * self.stage[i]
        self.aim(i, p)

    def aim(self, i, p):
        s = max(self.stage[i], 1)
        self.org[i] = GOALS[min(s, 3)]
        self.th[i] = TURN[s] if s < 4 else 0.0
        gap = GOALS[min(s, 3)] - p
        self.left[i] = left = np.cos(self.th[i]) * gap[0] + np.sin(self.th[i]) * gap[1]
        self.v[i] = self.SPEED if s < 4 else np.clip(1.5 * left, 0, self.SPEED)

    def extra_obs(self):
        return np.stack([self.v, np.clip(self.left, -1, 2), (self.stage == 4).astype(float)], 1)

    def official(self):
        st = self.stage
        way = np.stack([np.cos(TURN[st]), np.sin(TURN[st])], 1)
        way[st == 4] = 0
        e = self.com_v[:, :2] - 2.0 * way
        move = tolerance(e[:, 0], 0, 0, 1, "linear", 0) * tolerance(e[:, 1], 0, 0, 1, "linear", 0)
        move = (5 * np.where(st == 4, 1.0, move) + 1) / 6
        near = tolerance(np.hypot(*(GOALS[st] - self.at).T), 0, 0, 1)
        return (0.2 * self.stand() * self.small_control() + 0.4 * move + 0.4 * near) * np.where(self.hit, 0.1, 1) + self.bonus


class Maze(Route):
    HORIZON = 700

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        u = r.random()
        if u < 0.6:
            s = int(r.integers(1, 5))
            a, b = GOALS[s - 1], GOALS[s]
            p = a + r.uniform(0, 0.8) * (b - a) + r.normal(0, 0.1, 2)
            yaw = (TURN[s] if s < 4 else 0) + r.normal(0, 0.3) - (r.random() < 0.3) * (TURN[s] - TURN[s - 1])
            d.qpos[:2], d.qpos[3:7] = p, [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            d.qvel[:2] = r.uniform(0, 1.5) * np.array([np.cos(yaw), np.sin(yaw)]) * (s < 4)
            self.stage[i] = s

    def reward(self):
        _, lat, vs, vl, off = self.track()
        q = self.official()
        base = q - self.bonus
        end = self.stage == 4
        toward = np.clip(vs, -1, self.SPEED) * ~end
        still = end * (0.5 * np.exp(-(self.com_v[:, :2] ** 2).sum(1) / 0.1) + 0.5 * np.exp(-(self.left ** 2 + lat ** 2) / 0.05))
        r = 2 * base + 0.02 * self.bonus + 0.6 * toward + still + 0.2 * self.gait() * (self.t > 25) + 0.2 \
            - 0.04 * self.smooth() - 0.1 * off ** 2 - 0.3 * np.minimum(np.abs(lat), 1) - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": q, "hits": self.hit, "stage": self.stage.astype(float)}


# ---- the tunnel ------------------------------------------------------------------------------------------------------
class Tunnel(Walker):
    """1.15 m of headroom. The score wants pelvis and head between 0.6 and 1.0 m and the trunk level, so the body
    walks folded at the hips; at these joint angles its weight is over its feet."""
    MODEL, SPEED = "h1_pos_crawl", 1.1
    BASE = np.array([0, 0, -2.08, 0.8, -0.15] * 2 + [0] + [0, 0, 0, 0.3] * 2, float)

    def setup(self):
        super().setup()
        self.v[:], self.imu = self.SPEED, self.m.site("imu").id
        self.pz, self.y, self.quat = np.zeros(self.k), np.zeros(self.k), np.zeros((self.k, 4))
        self.pelvis = self.m.body("pelvis").id

    def after_step(self, i):
        self.pz[i], self.y[i] = self.d[i].site_xpos[self.imu, 2], self.d[i].site_xpos[self.imu, 1]
        self.quat[i] = self.d[i].xquat[self.pelvis]

    def heading(self):                                     # nose down, so read the heading from the body's left side
        return np.arctan2(-self.R[:, 0, 1], self.R[:, 1, 1])

    def official(self):
        low = np.minimum(tolerance(self.headz, 0.6, 1.0, 1), tolerance(self.pz, 0.6, 1.0, 1))
        level = tolerance(np.linalg.norm(self.quat - [0.75, 0, 0.65, 0], axis=1), 0, 0, 1)
        return (0.1 * self.small_control() + 0.25 * low + 0.4 * self.move(1.0) + 0.25 * level) * (np.abs(self.y) <= 1)


class Crawl(Tunnel):
    HORIZON, UPRIGHT = 1000, 0.4                           # share of episodes that start standing, as in the real event

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        self.org[i] = 0
        if r.random() > self.UPRIGHT:
            p = r.normal(1.4, 0.1)
            d.qpos[0], d.qpos[2] = r.uniform(0, 18), 0.93
            d.qpos[3:7] = [np.cos(p / 2), 0, np.sin(p / 2), 0]
            d.qpos[self.qa] = self.BASE + r.normal(0, 0.05, N)
            d.qvel[0] = r.uniform(0, 0.8)

    def reward(self):
        _, lat, vs, vl, off = self.track()
        q, x = self.official(), self.qpos[:, 0]
        high = np.clip(self.headz - 1.02, 0, 0.5) + np.clip(self.pz - 1.02, 0, 0.5)
        r = 3 * q - 1.0 + 0.3 * self.gait() * (self.t > 40) - 0.04 * self.smooth() - 0.3 * off ** 2 \
            - 0.3 * np.minimum(np.abs(lat), 1) - 0.02 * (self.qvel[:, 3:6] ** 2).sum(1).clip(0, 50) - 3 * high * (x > 1.0)
        dead = (self.pz < 0.5) | (self.headz < 0.4) | ((self.t > 75) & (self.headz > 1.3))
        return r + 0.5, dead, {"official": q, "vs": vs, "headz": self.headz.copy(), "pz": self.pz.copy(), "dist": x.copy()}
