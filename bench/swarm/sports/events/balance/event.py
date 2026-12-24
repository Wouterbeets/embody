"""balance_simple and balance_hard: stand on a board on a ball for 20 s. Any floor contact but the ball's ends it.

The observation is the benchmark's own qpos and qvel, rewritten in the robot's heading frame around the ball, so
the policy does not care which way it faces. Half of the training episodes are seen through a mirror.
"""
import mujoco
import numpy as np

from h1 import DT, FLIP, MIRROR, N, Q0, Event, tolerance

POSE = Q0.copy()
POSE[[2, 3, 4]] = POSE[[7, 8, 9]] = -0.3, 0.6, -0.3
REACH = np.array([0.3, 0.4, 0.6, 0.6, 0.6, 0.3, 0.4, 0.6, 0.6, 0.6, 0.3, 0.8, 0.8, 0.3, 0.5, 0.8, 0.8, 0.3, 0.5])
POLAR, AXIAL = np.array([1, -1, 1.0]), np.array([-1, 1, -1.0])


class Body(Event):
    MODEL, SYMMETRIC, SHIFT = "h1_pos_balance_simple", False, 0.0
    HEAD = 2.02

    def setup(self):
        m = self.m
        self.nact = N
        self.board, self.ball = m.body("stand_board").id, m.body("rolling_pivot").id
        self.board_geom, self.ball_geom = m.geom("stand_board_collision").id, m.geom("pivot_sphere_collision").id
        self.bq, self.bv = m.jnt_qposadr[m.body_jntadr[self.board]], m.jnt_dofadr[m.body_jntadr[self.board]]
        self.rolls = m.body_dofnum[self.ball] > 0
        self.sv_ball = m.jnt_dofadr[m.body_jntadr[self.ball]] if self.rolls else None
        k = self.k
        self.com, self.ball_x = np.zeros((k, 3)), np.zeros((k, 3))
        self.board_x, self.board_R = np.zeros((k, 3)), np.zeros((k, 3, 3))
        self.illegal, self.flip = np.zeros(k, bool), np.zeros(k, bool)
        self.nobs = 95

    def flipped(self):
        return self.flip

    def begin(self, i):
        super().begin(i)
        self.flip[i] = self.train and self.rng.random() < 0.5

    def after_step(self, i):
        d = self.d[i]
        self.com[i], self.ball_x[i] = d.subtree_com[1], d.xpos[self.ball]
        self.board_x[i], self.board_R[i] = d.xpos[self.board], d.xmat[self.board].reshape(3, 3)
        bad = False
        for a, b in self.pairs:
            if self.floor in (a, b):
                bad |= self.ball_geom not in (a, b)
            elif self.ball_geom in (a, b):
                bad |= self.board_geom not in (a, b)
        self.illegal[i] = bad

    def ctrl(self, act):
        a = np.clip(act, -4, 4)
        a = np.where(self.flip[:, None], a[:, MIRROR] * FLIP, a)
        self.prev[:], self.last[:] = self.last, a
        return np.clip(POSE + REACH * a, self.lo, self.hi)

    def obs(self):
        yaw, f = self.heading(), self.flip
        c, s = np.cos(yaw), np.sin(yaw)
        H = np.zeros((self.k, 3, 3))
        H[:, 0, 0], H[:, 0, 1], H[:, 1, 0], H[:, 1, 1], H[:, 2, 2] = c, -s, s, c, 1
        polar, axial = np.where(f[:, None], POLAR, 1.0), np.where(f[:, None], AXIAL, 1.0)
        to = lambda v: np.einsum("kji,kj->ki", H, v) * polar
        v, w = self.qvel[:, :3], np.einsum("kij,kj->ki", self.R, self.qvel[:, 3:6])
        bv = self.qvel[:, self.bv:self.bv + 3]
        bw = np.einsum("kij,kj->ki", self.board_R, self.qvel[:, self.bv + 3:self.bv + 6])
        ax = lambda x: np.einsum("kji,kj->ki", H, x) * axial
        if self.rolls:
            sv, sw = self.qvel[:, self.sv_ball:self.sv_ball + 3], self.qvel[:, self.sv_ball + 3:self.sv_ball + 6]
            q = self.qpos[:, -4:] / np.linalg.norm(self.qpos[:, -4:], axis=1, keepdims=True)
            u, r = q[:, 1:], q[:, :1]
            sw = sw + 2 * np.cross(u, np.cross(u, sw) + r * sw)
        else:
            sv = sw = np.zeros((self.k, 3))
        o = self.ball_x
        parts = [np.where(f[:, None], x[:, MIRROR] * FLIP, x) for x in
                 (self.qpos[:, self.qa] - POSE, 0.1 * self.qvel[:, self.va], 0.5 * self.last)]
        lateral = np.where(f, -1.0, 1.0)
        feet = np.where(f[:, None], self.contact[:, ::-1], self.contact).astype(float)
        parts += [to(self.R[:, :, 2]), 0.5 * ax(w),                       # pelvis tilt and turn rate
                  to(self.qpos[:, :3] - o - [0, 0, 1.2]) * 3,
                  to(self.com - o - [0, 0, 1.15]) * 5, to(self.com_v) * 2,
                  to(v),
                  to(self.board_x - o - [0, 0, 0.2]) * 5, to(self.board_R[:, :, 2]) * 2,
                  ax(bw) * 0.5, to(bv),
                  to(sv), ax(sw) * 0.2,
                  feet]
        turn = np.einsum("ki,ki->k", self.board_R[:, :, 1], np.stack([c, s, 0 * c], 1)) * lateral
        parts[-1] = np.concatenate([feet[:, :1] - feet[:, 1:], turn[:, None]], 1)
        return np.concatenate(parts, 1).astype(np.float32)

    def stand(self):
        up = tolerance(self.upright, 0.9, np.inf, 1.9, "linear", 0)
        return tolerance(self.headz, self.HEAD, np.inf, 1.65 / 4) * up

    def official(self):
        still = tolerance(self.com_v[:, :2], 0, 0, 2).mean(1)
        return self.small_control() * self.stand() * still

    def over(self):
        return (self.qpos[:, 2] < 0.8) | self.illegal


class Train(Body):
    """Learns with training wheels: a spring and damper on the board (and the ball), as strong as HELP in each world.
    A world that lasts loses some of its help, a world that falls early gets some back. The score counts help 0 only."""
    TOUCH, EASY, HORIZON = ("ankle",), 0.5, 500
    BANK = 0.0               # share of episodes that start from a state some earlier episode reached (2 s or later)
    SLIDE, CENTRE = 0.0, 0.0 # cost of soles sliding on the board, and of a board or stance off centre
    HEAD_START = 0.0         # metres nearer to balance at the start; each world earns its way back to the official start
    FINE = False             # practice physics at the benchmark's own 2 ms instead of 4 ms: foot contact differs a lot
    BUMP = ()                # robot parts that still hit each other in practice, e.g. upper arms resting on the torso
    HANDS = False            # train with and without the weight of the hands, and keep them clear of the thighs
    HELP, STIFF, DAMP = 1.0, 800.0, 40.0

    def setup(self):
        super().setup()
        if self.FINE and self.FAST:
            self.m.opt.timestep, self.substeps = 0.002, 10
        if self.FAST:
            for g in np.flatnonzero(self.robot_geom & (self.m.geom_group == 3)):
                if any(part in self.m.body(self.m.geom_bodyid[g]).name for part in self.BUMP):
                    self.m.geom_contype[g] |= 4; self.m.geom_conaffinity[g] |= 4
        if self.HANDS:
            self.carry_hands((self.seed - 1) % 4 / 3)
        self.start = np.full(self.k, float(self.HEAD_START))
        self.help = np.full(self.k, float(self.HELP))
        self.bank, self.banked, self.foot = [], np.zeros(self.k, bool), np.zeros((self.k, 2, 3))
        self.free = [self.m.body_jntadr[self.board]] + ([self.m.body_jntadr[self.ball]] if self.rolls else [])

    def step(self, act):
        q, m = self.ctrl(act), self.m
        for i, d in enumerate(self.d):
            d.ctrl[:] = self.rest
            d.ctrl[self.act_id] = q[i]
            for j in self.free:
                v = m.jnt_dofadr[j]
                m.jnt_stiffness[j], m.dof_damping[v:v + 6] = self.help[i] * self.STIFF, self.help[i] * self.DAMP
            mujoco.mj_step(m, d, self.substeps)
            self.read(i)
            if self.BANK and self.t[i] > 100 and self.t[i] % 100 == 0 and not self.illegal[i]:
                row = d.qpos.copy(), d.qvel.copy(), self.last[i].copy()
                if len(self.bank) < 400:
                    self.bank.append(row)
                else:
                    self.bank[self.rng.integers(400)] = row
        self.t += 1

    def reset(self, i):
        t = self.t[i]
        if self.HEAD_START and t > 0 and not self.banked[i]:
            self.start[i] = np.clip(self.start[i] + (-0.004 if t >= min(150, self.HORIZON) else 0.002), 0, self.HEAD_START)
        if not self.HELP:
            pass
        elif t >= self.HORIZON:
            self.help[i] = max(0.0, self.help[i] * 0.85 - 0.01)
        elif 0 < t < 150:
            self.help[i] = min(1.0, self.help[i] * 1.05 + 0.003)
        super().reset(i)

    def reset_state(self, i):
        """The official start, or, in a share EASY of the episodes, up to 9 cm further forward (nearer balance)."""
        d, r = self.d[i], self.rng
        self.banked[i] = len(self.bank) > 50 and r.random() < self.BANK
        if self.banked[i]:
            d.qpos[:], d.qvel[:], self.last[i] = self.bank[r.integers(len(self.bank))]
            d.qvel[:6] += r.normal(size=6) * 0.05
        elif r.random() < self.EASY:
            d.qpos[0] += r.uniform(0, 0.09)
            d.qvel[:6] += r.normal(size=6) * 0.05
        else:
            d.qpos[0] += self.start[i]

    def reward(self):
        off = self.official()
        gap = np.linalg.norm(self.com[:, :2] - self.ball_x[:, :2], axis=1)
        tilt = 1 - self.board_R[:, 2, 2]
        spin = (self.qvel[:, 3:6] ** 2).sum(1)
        r = off + 0.5 * np.exp(-(gap / 0.06) ** 2) + 0.3 * np.exp(-tilt / 0.05) + 0.2 \
            - 0.02 * self.smooth() - 0.01 * spin - 0.0004 * (self.qvel[:, self.va] ** 2).sum(1)
        if self.HANDS:
            r = r - 4 * np.maximum(0, 0.24 - self.hand_clearance())
        if self.SLIDE or self.CENTRE:
            foot = np.stack([(self.feet[:, s] - self.board_x) for s in (0, 1)], 1)
            foot = np.einsum("kji,ksj->ksi", self.board_R, foot)            # soles as the board sees them
            slide = np.minimum(np.abs(foot - self.foot) / DT, 1)[..., :2].sum((1, 2)) * (self.t > 1)
            self.foot = foot
            off_board = ((self.board_x - self.ball_x)[:, :2] ** 2).sum(1)
            stance = (np.abs(foot[:, :, 1]) - 0.2) ** 2
            r = r - self.SLIDE * slide - self.CENTRE * np.minimum(off_board / 0.03 ** 2 + stance.sum(1) / 0.05 ** 2, 8)
        dead = self.over() | (self.headz < 1.6)
        return r, dead, {"official": off * ((self.help < 0.005) & (self.start < 0.001)), "help": self.help.copy(), "full": self.t >= self.HORIZON,
                         "gap": gap, "tilt": tilt, "start_cm": 100 * self.start}
