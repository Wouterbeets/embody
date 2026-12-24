"""Vectorised walking environment: batch.Batch physics, stepper.Stepper core, truth-based reward."""
import os, sys
sys.path.insert(0, os.environ.get("RIG", "/root/w/kit/rig"))
import numpy as np
import batch
from stepper import *

SUB = int(os.environ.get('SUB', 4))      # physics steps per 20 ms decision; 4 is a quarter faster than the rig's 5


def touch(m):
    """Contacts that matter for a walker: feet on floor, one leg against the other, forearms and hands against trunk and thighs."""
    for g in range(m.ngeom):
        name, body = m.geom(g).name, m.body(m.geom_bodyid[g]).name; t = a = 0
        if name == "floor": t = 1
        if name in ("robot0_g6_col", "robot0_g12_col"): a = 1
        if any(k in body for k in ("hip_yaw", "knee", "ankle_roll")): t, a = (t | 2, a) if "left" in body else (t, a | 2)
        if any(k in body for k in ("shoulder_yaw", "elbow", "wrist", "hand_middle")): t |= 4
        if any(k in body for k in ("hip_roll", "hip_yaw", "knee", "pelvis")) or name == "robot0_g13_col": a |= 4
        if name in ("robot0_g24_col", "robot0_g32_col"): m.geom_size[g, 0] = .05; m.geom_rbound[g] = .065       # stands in for the thumb
        m.geom_contype[g], m.geom_conaffinity[g] = t, a


def variants(k, seed=0):
    """Models that differ in floor friction, trunk and limb mass, and motor gain."""
    r = np.random.default_rng(seed); out = []
    for i in range(k):
        g = 1 + (r.uniform(-.08, .08) if i else 0)
        m = batch.train_model(kp=KP * g, kd=KD * g * (1 + (r.uniform(-.1, .1) if i else 0)), floor_friction=r.uniform(.5, 1.2) if i else 1.0, timestep=.02 / SUB)
        touch(m)
        if i:
            t = m.body("robot0_torso_link").id
            m.body_mass[t] += r.uniform(-1, 3); m.body_ipos[t] += r.uniform(-.03, .03, 3)
            for b in ("robot0_left_wrist_yaw_link", "robot0_right_wrist_yaw_link"): m.body_mass[m.body(b).id] += r.uniform(0, .5)
        out.append(m)
    return out


class HandBatch(batch.Batch):
    """batch.Batch with a second force, on one wrist."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.wrist = [self.m.body(f"robot0_{x}_wrist_yaw_link").id for x in ("left", "right")]
        self.pull = np.zeros((self.n, 3)); self.hand = np.zeros(self.n, int)

    def step(self, target, substeps=5):
        n = self.n; c = np.zeros((n, 1, self.nc)); c[:, 0, :29] = target
        x = 29 + 6 * self.torso; c[:, 0, x:x + 3] = self.push
        at = 29 + 6 * np.array(self.wrist)[self.hand]
        for k in range(3): c[np.arange(n), 0, at + k] = self.pull[:, k]
        c = np.broadcast_to(c, (n, substeps, self.nc)).copy()
        st, se = self.pool.rollout(self.models, self.data, self.state, c, control_spec=self.cspec, nstep=substeps, initial_warmstart=self.warm)
        self.state[:], self.sensor[:] = st[:, -1], se[:, -1]
        bad = ~np.isfinite(self.state).all(1) | (np.abs(self.qvel).max(1) > 200)
        self.state[bad] = 0; self.state[bad, 1:1 + self.nq] = self.m.qpos0
        return bad


class Env:
    def __init__(self, n, seed=0, vary=16, noise=1.0, push=1.0, train=True, threads=4, goals=.5, **par):
        self.n, self.rng, self.noise, self.train, self.goals = n, np.random.default_rng(seed), noise, train, goals
        ms = variants(max(vary, 1))
        self.b = HandBatch(n, threads=threads, models=[ms[i % len(ms)] for i in range(n)] if vary > 1 else ms[0])
        self.s = Stepper(n, **par)
        self.push_max = np.full(n, 150.0 * push); self.cmd = np.zeros((n, 3)); self.t = np.zeros(n, int); self.tp = np.zeros(n, int); self.pushleft = np.zeros(n, int)
        self.level = np.zeros(n); self.nextcmd = np.zeros(n, int); self.last = np.zeros((n, NA)); self.air = np.zeros((n, 2)); self.cmdf = np.zeros((n, 3))
        self.arm = np.tile(ARMS, (n, 1)); self.armw = self.arm.copy(); self.foreign = np.zeros(n, bool); self.last_push = np.zeros(n); self.pq = np.zeros((n, 29))
        self.reset(np.arange(n))
        self.t[:] = self.rng.integers(0, 500, n) if train else 0

    def reset(self, i):
        k = len(i)
        if not k: return
        r = self.rng
        q = np.tile(np.r_[0, 0, .795, 1, 0, 0, 0, NOM], (k, 1)); v = np.zeros((k, 35))
        if self.train:
            q[:, 7:] += r.normal(0, .08, (k, 29)); q[:, 7:19] += r.normal(0, .06, (k, 12)); q[:, 7:] = np.clip(q[:, 7:], QMIN, QMAX)
            e = r.normal(0, .06, (k, 2)); y = r.uniform(-np.pi, np.pi, k); cy, sy = np.cos(y / 2), np.sin(y / 2)
            q[:, 3:7] = np.stack([cy, cy * e[:, 0] / 2 - sy * e[:, 1] / 2, cy * e[:, 1] / 2 + sy * e[:, 0] / 2, sy], 1); q[:, 3:7] /= np.linalg.norm(q[:, 3:7], axis=1)[:, None]
            v[:, :2] = r.normal(0, .25, (k, 2)); v[:, 3:6] = r.normal(0, .3, (k, 3)); v[:, 6:] = r.normal(0, .5, (k, 29))
        legs = q[:, 7:19].reshape(-1, 2, 6).copy(); legs[:, 1] *= LEGSIGN
        p, R, _, _ = fk(legs); p[:, 1] *= YM
        z = (quat_mat(q[:, 3:7])[:, None] @ p[..., None])[..., 2, 0].min(1); q[:, 2] = -z + .003
        self.b.set_state(i, q, v); self.b.push[i] = 0; self.b.pull[i] = 0; self.pushleft[i] = 0; self.last_push[i] = 0
        self.b.sensor[i] = 0; self.b.sensor[i, 6:8] = 100
        self.t[i] = 0; self.tp[i] = r.integers(50, 200, k); self.nextcmd[i] = 0
        self.s.reset(i); self.arm[i] = q[:, 22:]

    def commands(self, i):
        r, k = self.rng, len(i)
        c = np.stack([r.uniform(-.6, 1.2, k), r.uniform(-.5, .5, k), r.uniform(-1.2, 1.2, k)], 1)
        c *= r.random((k, 3)) < (.65, .4, .5)
        c[r.random(k) < .22] = 0
        g = r.random(k) < self.goals; c[g] = 0
        self.cmd[i] = c; self.nextcmd[i] = self.t[i] + np.where(g, r.integers(220, 400, k), r.integers(100, 250, k))
        self.s.set_goal(i[~g], None); j = i[g]; k = len(j)
        if k:       # a stance: often a small correction, sometimes a walk away
            u = r.random(k); d = np.where(u < .4, .15, np.where(u < .8, .6, 1.5)) * np.sqrt(r.random(k)); a = r.uniform(-np.pi, np.pi, k) * np.where(u < .8, 1, .3)
            R = quat_mat(self.b.qpos[j, 3:7]); y = yaw_of(R); m = self.b.qpos[j, :2]
            self.s.set_goal(j, np.stack([m[:, 0] + d * np.cos(a + y), m[:, 1] + d * np.sin(a + y), y + r.uniform(-1, 1, k) * np.where(u < .4, .25, .7)], 1))
        # the arms belong to someone else in half of the segments: hanging tucked, or anywhere in a wide range
        self.foreign[i] = r.random(len(i)) < .55; j = i[self.foreign[i]]; k = len(j)
        T = np.array([.45, .16, 0, 1.15, 0, 0, 0]); lo, hi = np.array([-1.2, .05, -.5, -1.0, -.5, -.6, -.5]), np.array([1.0, .7, .5, 1.28, .5, .6, .5]); M = np.array([1, -1, -1, 1, -1, 1, -1])
        L = np.where(r.random((k, 1)) < .6, T + r.normal(0, .05, (k, 7)), r.uniform(lo, hi, (k, 7))); Q = np.where(r.random((k, 1)) < .6, T + r.normal(0, .05, (k, 7)), r.uniform(lo, hi, (k, 7)))
        self.armw[j] = np.c_[L, Q * M]
        p = i[r.random(len(i)) < .5]; k = len(p)                        # a steady pull on one hand in half of the segments
        self.b.pull[i] = 0; a = r.uniform(-np.pi, np.pi, k); f = r.uniform(0, 25, k); self.b.hand[p] = r.integers(0, 2, k)
        self.b.pull[p] = np.stack([f * np.cos(a), f * np.sin(a), r.uniform(-.5, .5, k) * f], 1)

    def obs(self):
        if self.train:
            i = np.flatnonzero(self.t >= self.nextcmd)
            if len(i): self.commands(i)
        q, v, z, r = self.b.qpos, self.b.qvel, self.noise, self.rng; n = self.n
        self.con = self.b.sensor[:, 6:8] > 5
        N = (lambda *a: 0) if z == 0 else (lambda s, *a: z * r.normal(0, s, a))
        o = self.s.pre(q[:, :3] + N(.001, n, 3), q[:, 3:7] + N(.001, n, 4), v[:, :3] + N(.04, n, 3), v[:, 3:6] + N(.08, n, 3), q[:, 7:] + N(.003, n, 29), v[:, 6:] + N(.3, n, 29), self.con, self.cmd)
        # privileged: the push in the mirrored heading frame, true velocity
        px, py = self.s._h(self.b.push * np.stack([np.ones(n), self.s.side, np.ones(n)], 1)[:, :3])
        self.priv = np.stack([px / 300, py / 300, self.pushleft / 10., np.minimum(self.t / 500., 1)], 1).astype(np.float32)
        return o

    def step(self, act):
        r, n = self.rng, self.n
        self.last = self.s.last.copy()                     # already mirrored along with the state
        target = self.s.post(act)
        if self.train:                                  # someone else's arms, slewed
            self.arm += np.clip(self.armw - self.arm, -.036, .036)
            if self.foreign.any(): target = self.s.override(target, self.arm, self.foreign)
            self.arm = np.where(self.foreign[:, None], self.arm, target[:, 15:])
        # shoves of 0.1 s mostly, and some long light ones
        go = np.flatnonzero((self.t >= self.tp) & (self.pushleft == 0)) if self.train else []
        if len(go):
            k = len(go); a = r.uniform(-np.pi, np.pi, k); long = r.random(k) < .2
            f = self.push_max[go] * np.sqrt(r.uniform(.05, 1, k)); f[long] = np.minimum(f[long] * .15, 60); f[self.s.has[go]] *= np.where(r.random(int(self.s.has[go].sum())) < .5, 0, .6)
            self.b.push[go] = np.stack([f * np.cos(a), f * np.sin(a), r.normal(0, .1, k) * f], 1)
            self.pushleft[go] = np.where(long, r.integers(20, 75, k), 5); self.tp[go] = self.t[go] + r.integers(120, 250, k); self.last_push[go] = np.where(long, 0, f)
        bad = self.b.step(target, SUB)
        on = self.pushleft > 0; self.pushleft[on] -= 1
        if self.train: self.b.push[on & (self.pushleft == 0)] = 0
        self.t += 1
        q, v, sen = self.b.qpos, self.b.qvel, self.b.sensor
        R = quat_mat(q[:, 3:7]); up = R[:, 2, 2]; yaw = yaw_of(R); c, s = np.cos(yaw), np.sin(yaw)
        vx, vy = c * v[:, 0] + s * v[:, 1], c * v[:, 1] - s * v[:, 0]
        fell = bad | (q[:, 2] < .5) | (up < .55)
        cmd = np.where(self.s.side[:, None] > 0, self.s.c, self.s.c * (1, -1, -1))     # the ramped command, unmirrored
        self.err = np.stack([vx - cmd[:, 0], vy - cmd[:, 1], v[:, 5] - cmd[:, 2]], 1)
        a = .15                                                                       # judge speed averaged over a step
        self.cmdf += a * (self.err - self.cmdf)
        ef = self.cmdf; st = self.s.stand
        tau = np.clip(KP * (target - q[:, 7:]) - KD * v[:, 6:], -TAU, TAU)
        lf, rf = sen[:, 0:3], sen[:, 3:6]
        sepy = np.abs(c * (lf[:, 1] - rf[:, 1]) - s * (lf[:, 0] - rf[:, 0])); sepx = np.abs(c * (lf[:, 0] - rf[:, 0]) + s * (lf[:, 1] - rf[:, 1]))
        con = sen[:, 6:8] > 5
        slip = (con * np.stack([np.hypot(sen[:, 8], sen[:, 9]), np.hypot(sen[:, 11], sen[:, 12])], 1)).sum(1)
        zero = np.where(self.s.has, self.s.placed, np.abs(self.cmd).sum(1) == 0)
        quiet = zero & (self.t - (self.tp - 185) > 100)
        A = act if act.shape[1] == NA else np.zeros((n, NA))
        rew = {
            "lin": 1.5 * np.exp(-(ef[:, 0] ** 2 + ef[:, 1] ** 2) / .04) + .5 * np.exp(-(self.err[:, 0] ** 2 + self.err[:, 1] ** 2) / .25),
            "ang": .8 * np.exp(-ef[:, 2] ** 2 / .05) + .5 * np.exp(-ef[:, 2] ** 2 / .5),
            "up": -1.5 * (1 - up) - .3 * np.minimum(np.abs(R[:, 2, 0]), 1),
            "height": -8 * np.minimum((q[:, 2] - .78) ** 2, .05),
            "rate": -.012 * np.minimum(((self.s.last - self.last)[:, :29] ** 2).sum(1), 60),
            "act": -.004 * (A[:, :29] ** 2).sum(1) - .02 * (A[:, 29:] ** 2).sum(1),
            "arms": -.015 * (A[:, 12:29] ** 2).sum(1),
            "tau": -1.0e-5 * (tau ** 2).sum(1),
            "dq": -2.0e-4 * np.minimum((v[:, 6:] ** 2).sum(1), 2000),
            "wxy": -.03 * np.minimum((v[:, 3:5] ** 2).sum(1), 20) - .3 * np.minimum(v[:, 2] ** 2, 1),
            "slip": -.15 * np.minimum(slip, 4),
            "sep": -10 * np.clip(.16 - sepy, 0, .1) * (sepx < .22),
            "still": .3 * st * zero - .004 * st * np.minimum(np.abs(v[:, 6:]).sum(1), 40),
            "fall": -20.0 * fell,
            "creep": -1.0 * (st & self.s.held) * np.minimum(6 * np.abs(wrap(self.s.anchor[..., 3] - self.s.yf)).max(1) + 25 * np.linalg.norm(self.s.anchor[:, :, :2] - self.s.pf[:, :, :2], axis=2).max(1), 1.5),
            "place": self.s.landed * (3 * np.exp(-(self.s.land[:, 0] ** 2 + self.s.land[:, 1] ** 2) / .015 ** 2) + np.exp(-(self.s.land[:, 2] / .03) ** 2) + np.exp(-(self.s.land[:, 0] ** 2 + self.s.land[:, 1] ** 2) / .05 ** 2)),
            "hold": .6 * (self.s.placed & st) + .6 * self.s.exact * st + 1.0 * (~self.s.has & zero & st),
        }
        self.rew = rew
        total = sum(rew.values()) * .1
        timeout = self.t >= 600
        done = fell | (timeout & self.train)
        if self.train:
            ended = fell & (self.t - (self.tp - 185) < 200)
            self.push_max[fell] = np.maximum(self.push_max[fell] * .96, 100)          # each robot finds the shove it can just take
            self.push_max[timeout & ~fell] = np.minimum(self.push_max[timeout & ~fell] + 60, 800)
        return total.astype(np.float32), fell, timeout & ~fell
