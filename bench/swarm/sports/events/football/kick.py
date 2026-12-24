"""Training events: strike a dead ball with a wanted launch velocity (Penalty), or as far as possible (Long)."""
from pathlib import Path

import mujoco
import numpy as np

import pitch  # noqa: F401  puts the kit on the path
import g1
from flight import aim, carry
from gait import BASE, KD, KP, Q0, Gait
from pitch import BALL_R, GOAL_H, GOAL_W, LIMB, Physics, Robot, build
from ppo import Policy

EXTRA = 17


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


class Striker:
    """The striker's commands and observation; the same code trains, plays penalties and takes long kicks."""

    def __init__(self, robot, physics, train=False):
        k = robot.k
        self.r, self.p, self.g = robot, physics, Gait(robot)
        self.want, self.pace = np.zeros((k, 3)), np.full(k, 2.5)          # wanted launch velocity (m/s), run-up speed
        self.t0, self.since = np.full(k, -1), np.zeros(k)                 # decision of the first touch, seconds since then
        self.spot = np.zeros((k, 2))

    def reset(self, i, want, pace, spot=(0, 0), phase=0.0):
        self.g.reset(i, phase)
        self.want[i], self.pace[i], self.spot[i], self.since[i], self.t0[i] = want, pace, spot, 0, -1

    def command(self):
        """Run through the ball along the line to the target; stand once it has gone."""
        r, az = self.r, np.arctan2(self.want[:, 1], self.want[:, 0])
        c, s, yaw = np.cos(az), np.sin(az), r.yaw()
        dx, dy = r.pos[:, 0] - self.spot[:, 0], r.pos[:, 1] - self.spot[:, 1]
        off = dy * c - dx * s                                             # left of the line
        err = wrap(az - np.clip(1.0 * off, -0.6, 0.6) - yaw)
        cmd = np.stack([self.pace * np.maximum(0, np.cos(err)) ** 2, np.clip(-0.8 * off, -0.3, 0.3), np.clip(4 * err, -1.4, 1.4)], 1)
        return np.where((self.t0 >= 0)[:, None], 0.0, cmd)

    def obs(self):
        r, p = self.r, self.p
        base = self.g.obs()
        f = self.g.flipped()
        yaw, side = r.yaw(), np.where(f, -1.0, 1.0)
        c, s = np.cos(yaw), np.sin(yaw)
        turn = lambda v: np.stack([c * v[:, 0] + s * v[:, 1], side * (c * v[:, 1] - s * v[:, 0]), v[:, 2]], 1)
        ball = 3 * np.clip(turn(p.ball - r.pos), -2, 2)
        feet = [6 * np.clip(turn(p.ball - r.foot[:, n]), -0.75, 0.75) for n in (0, 1)]
        near = [np.where(f[:, None], feet[1 - n], feet[n]) for n in (0, 1)]
        kicked = (self.t0 >= 0).astype(float)
        return np.concatenate([base, ball, 0.15 * turn(p.ball_v), 0.3 * turn(self.want), kicked[:, None], np.minimum(self.since, 1)[:, None], *near], 1)

    def watch(self, t):
        """After every step: note the first touch, advance the gait clock."""
        first = (self.t0 < 0) & (self.p.touch & 7 & ~4 > 0)
        self.t0 = np.where(first, t, self.t0)
        self.since = np.where(self.t0 >= 0, self.since + 0.02, 0)
        self.g.tick(self.command())


class Train:
    HIDDEN, FREEZE_NORM = (512, 256, 128), True
    HORIZON, BACK, SIDE, TURN, LATE = 160, (1.0, 2.6), 0.5, 0.3, 110      # LATE: give up when the ball still lies there
    PACE, SPEED, HIGH, LONG = (2.0, 3.5), (6.0, 13.0), 0.5, False
    NEAR = 0.0                             # share of episodes that begin mid-run, a stride before the ball
    SETTLE = 3                             # decisions between first touch and reading the launch
    STAND, SMOOTH = 1.5, 0.01

    def __init__(self, count=1, seed=0):
        self.k, self.rng = count, np.random.default_rng(seed)
        self.m = build(fast=True)
        self.d = [mujoco.MjData(self.m) for _ in range(count)]
        self.r = Robot(self.m, self.d)
        self.p = Physics(self.m, self.d, [self.r], KP, KD)
        self.s = Striker(self.r, self.p)
        self.nobs, self.nact, self.t = BASE + EXTRA, 32, np.zeros(count, int)
        self.launch, self.q, self.late = np.zeros((count, 3)), np.zeros(count), np.zeros(count)
        self.stats = {n: np.zeros(count) for n in ("speed", "miss", "side", "carry", "feet")}
        self.bank = self.running_starts() if self.NEAR else []
        for i in range(count):
            self.reset(i)

    def running_starts(self, steps=110):
        """States of the plain running policy at many speeds, to begin episodes from."""
        gait, bank = Policy(Path(g1.__file__).with_name("g1_run.npz")), []
        far, self.bank = self.BACK, []
        for i in range(self.k):
            self.reset(i)
            self.d[i].qpos[self.p.bq] = 50
        for t in range(steps):
            self.p.advance(self.s.g.targets(gait(self.s.g.obs())))
            self.r.read()
            self.s.spot[:] = self.r.pos[:, :2] + np.array([3, 0])
            self.s.g.tick(np.stack([self.s.pace, np.zeros(self.k), np.clip(-4 * self.r.yaw(), -1, 1)], 1))
            if t > 40 and t % 3 == 0:
                g = self.s.g
                for i in np.flatnonzero((self.r.pos[:, 2] > 0.6) & (self.r.R[:, 2, 2] > 0.9)):
                    bank.append((self.d[i].qpos.copy(), self.d[i].qvel.copy(), g.phase[i], g.rate[i], g.act[i].copy(), self.s.pace[i]))
        self.BACK = far
        return bank

    def start_running(self, i, want):
        """Put robot i into a running state with the ball 0.35 to 1.1 m ahead on the line to the target."""
        q, v, phase, rate, act, pace = self.bank[self.rng.integers(len(self.bank))]
        d, r, u = self.d[i], self.r, self.rng.uniform
        d.qpos[:], d.qvel[:] = q, v
        ahead, side, turn = u(0.35, 1.1), u(-0.2, 0.2), np.arctan2(want[1], want[0]) + u(-0.15, 0.15)
        yaw = 2 * np.arctan2(q[r.q0 + 6], q[r.q0 + 3])
        # turn the world about the pelvis so the run-up points along the kick
        a = turn - yaw
        c, s = np.cos(a), np.sin(a)
        vx, vy = v[r.v0], v[r.v0 + 1]
        d.qvel[r.v0:r.v0 + 2] = c * vx - s * vy, s * vx + c * vy
        w, x, y, z = q[r.q0 + 3:r.q0 + 7]
        ch, sh = np.cos(a / 2), np.sin(a / 2)
        d.qpos[r.q0 + 3:r.q0 + 7] = ch * w - sh * z, ch * x - sh * y, ch * y + sh * x, ch * z + sh * w
        c, s = np.cos(np.arctan2(want[1], want[0])), np.sin(np.arctan2(want[1], want[0]))
        d.qpos[r.q0:r.q0 + 2] = -ahead * c - side * s, -ahead * s + side * c
        d.qpos[self.p.bq:self.p.bq + 7], d.qvel[self.p.bv:self.p.bv + 6] = (0, 0, BALL_R, 1, 0, 0, 0), 0
        return phase, rate, act, pace

    def reset(self, i):
        u, d = self.rng.uniform, self.d[i]
        mujoco.mj_resetData(self.m, d)
        if self.LONG:
            want = np.array([1.0, 0, 0.7]) * 15
        else:
            z = u(BALL_R + 0.05, GOAL_H - BALL_R) if self.rng.random() < self.HIGH else BALL_R
            pace = u(*self.SPEED)
            want = aim(u(-1, 1) * (GOAL_W / 2 - 0.15), z, pace if z <= BALL_R else max(pace, 11.0))
        az = np.arctan2(want[1], want[0])
        back, side = u(*self.BACK), u(-1, 1) * self.SIDE
        c, s = np.cos(az), np.sin(az)
        self.r.put(i, d, (-back * c - side * s, -back * s + side * c, 0.765), az + u(-1, 1) * self.TURN, Q0 + self.rng.normal(0, 0.03, 29))
        d.qpos[self.p.bq + 2] = BALL_R
        near = self.bank and self.rng.random() < self.NEAR
        if near:
            run = self.start_running(i, want)
        mujoco.mj_forward(self.m, d)
        self.r.read_one(i, d)
        self.p.ball[i], self.p.ball_v[i], self.p.touch[i] = (0, 0, BALL_R), 0, 0
        self.s.reset(i, want, u(*self.PACE), phase=0.5 * (self.rng.random() < 0.5))
        if near:
            g = self.s.g
            g.phase[i], g.rate[i], g.act[i], self.s.pace[i] = run
            g.was[i] = g.act[i]
        self.s.g.cmd[i], self.s.g.fresh[i] = self.s.command()[i], False
        self.t[i], self.q[i], self.launch[i] = self.HORIZON - 75 if near else 0, 0, 0
        self.late[i] = self.t[i] + 35 if near else self.LATE
        for v in self.stats.values():
            v[i] = 0
        self.stats["miss"][i] = 9.9

    def obs(self):
        return self.s.obs().astype(np.float32)

    def step(self, act):
        q = self.s.g.targets(act.astype(float))
        self.was = self.r.foot.copy()
        self.p.advance(q)
        self.r.read(); self.p.read()
        self.t += 1
        self.s.watch(self.t)

    def quality(self, i):
        v, want = self.launch[i], self.s.want[i]
        if self.LONG:
            straight = np.exp(-(np.arctan2(v[:, 1], v[:, 0]) / 0.35) ** 2)
            return (0.05 * np.clip(v[:, 0], 0, 20) + 0.12 * carry(v) * straight) / 1.5
        n, m = np.linalg.norm(want, axis=1), np.linalg.norm(v, axis=1) + 1e-6
        side = wrap(np.arctan2(v[:, 1], v[:, 0]) - np.arctan2(want[:, 1], want[:, 0]))
        lift = np.arcsin(v[:, 2] / m) - np.arcsin(want[:, 2] / n)
        hard, pace = np.clip(m / n, 0, 1), np.minimum(m / n, n / m)
        bell = lambda x, w: np.exp(-(x / w) ** 2)
        return 0.2 * pace + hard * (0.3 * bell(side, 0.4) + 0.25 * bell(side, 0.1) + 0.15 * bell(lift, 0.35) + 0.15 * bell(lift, 0.1)
                                    + 0.15 * bell(side, 0.1) * bell(lift, 0.1) * bell(pace - 1, 0.15))

    def reward(self):
        r, s = self.r, self.s
        now = np.flatnonzero((s.t0 >= 0) & (self.t == s.t0 + self.SETTLE))
        if len(now):
            self.launch[now] = self.p.ball_v[now]
            self.q[now] = self.quality(now)
            v = self.launch[now]
            self.stats["speed"][now], self.stats["carry"][now] = np.linalg.norm(v, axis=1), carry(v)
            self.stats["miss"][now] = np.linalg.norm(v - s.want[now], axis=1)
            w = s.want[now]
            self.stats["side"][now] = np.degrees(np.abs(wrap(np.arctan2(v[:, 1], v[:, 0]) - np.arctan2(w[:, 1], w[:, 0]))))
        up = r.R[:, 2, 2]
        still = np.exp(-(r.v[:, 0] ** 2 + r.v[:, 1] ** 2) / 0.5) * np.clip(up, 0, 1) * np.exp(-((r.pos[:, 2] - 0.75) / 0.15) ** 2)
        gone = s.t0 >= 0
        yaw = r.yaw()
        vx = r.v[:, 0] * np.cos(yaw) + r.v[:, 1] * np.sin(yaw)
        run = np.exp(-((vx - s.g.cmd[:, 0]) / 1.0) ** 2)
        u = s.want / np.linalg.norm(s.want, axis=1, keepdims=True)
        swing = (((r.foot - self.was) / 0.02 * u[:, None]).sum(2) * (np.linalg.norm(self.p.ball[:, None] - r.foot, axis=2) < 0.5)).max(1)
        cost = self.SMOOTH * ((s.g.act - s.g.was) ** 2).mean(1) + 0.02 * (r.w[:, :2] ** 2).sum(1) * 0.2
        rew = np.where(gone, 5 * self.q + self.STAND * still, 0.3 * run + 0.3 * np.clip(swing, 0, 15)) + 0.1 - cost
        limb = gone & (self.t == s.t0) & (self.p.touch & LIMB > 0)
        rew = rew - 1.0 * limb
        dead = (r.pos[:, 2] < 0.45) | (up < 0.4) | (~gone & (self.t > self.late))
        self.stats["feet"] = np.where(gone, still, self.stats["feet"])
        return rew, dead, {"official": self.q + 0.0, **self.stats, "q": self.q.copy(), "kicked": gone.astype(float), "fell": (r.pos[:, 2] < 0.45).astype(float)}
