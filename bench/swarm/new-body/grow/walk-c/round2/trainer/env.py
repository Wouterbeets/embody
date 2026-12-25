"""Vectorised walking task: commands, shoves, rewards, resets."""
import numpy as np
import sim
from sim import S
from batch import Batch
from policy_io import *  # noqa
from policy_io import ACT, AP, AS, N_OBS, OP, OS, Q0, RAMP, SCALE, VMAX, VBACK, clock, obs, to_heading

N_ACT = 21
N_PRIV = N_OBS + 40
PP = np.r_[OP, N_OBS + np.array([0, 1, 2, 4, 3, 8, 9, 10, 5, 6, 7, 14, 15, 16, 11, 12, 13, 18, 17, 20, 19, 22, 21, 23, 24, 25, 26, 27, 28, 29, 30, 31, 36, 37, 38, 39, 32, 33, 34, 35])]
PS = np.r_[OS, np.array([1, -1, 1, 1, 1, 1, -1, 1, 1, -1, 1, 1, -1, 1, 1, -1, 1, 1, 1, -1, -1, 1, 1, 1, -1, 1, -1, -1, 1, -1, -1, 1, 1, -1, -1, 1, 1, -1, -1, 1])].astype(np.float32)
W_POSE = np.array([.05, .6, .6, .03, .05, .2, .05, .6, .6, .03, .05, .2, .6, 1, .5, .15, .3, .1, .15, .3, .1])
W_STILL = np.array([.5, .5, .5, .3, .2, .2, .5, .5, .5, .3, .2, .2, .3, .3, .3, .3, .3, .1, .3, .3, .1])
OWN = np.array([12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25])   # waist, then shoulder 3 + elbow per arm: what a reach may take over
ARM_LO = np.array([-.6, -.15, -.15, -2.0, -.05, -.6, -.6, -2.0, -1.2, -.6, -.6])
ARM_HI = np.array([.6, .15, .40, .8, 1.2, .6, 1.5, .8, .05, .6, 1.5])
SOLE = .035 - .0168                                            # height of the foot's centre of mass with the foot flat (rig sensors report that point)


class Env:
    def __init__(self, n, threads=4, seed=0, variants=32, smooth=.05, fmax=800.):
        self.rng = r = np.random.default_rng(seed)
        ms = sim.randomised(variants, r)
        self.b, self.n, self.smooth, self.fmax = Batch(n, threads, [ms[i % variants] for i in range(n)]), n, smooth, fmax
        self.pool = sim.start_poses(ms[0], 1500, r)
        z = lambda *s: np.zeros((n, *s))
        self.cmd, self.goal, self.last, self.phase, self.left = z(3), z(3), z(N_ACT), z(), z()
        self.t, self.t_cmd, self.t_push, self.push_left, self.since = z(), z(), z(), z(), z() + 1e6
        self.level = z() + 100.; self.drift = z(3)
        self.owned, self.arm, self.arm_goal, self.t_arm = z(), z(11) + Q0[OWN], z(11) + Q0[OWN], z()
        self.stats = {}
        self.reset(np.arange(n)); self.t[:] = r.integers(0, 900, n)
        self.b.step(np.tile(Q0, (n, 1)), 1)
        self.o, self.p = self.observe()

    def reset(self, i):
        k, r = len(i), self.rng
        if not k: return
        q = self.pool[r.integers(0, len(self.pool), k)].copy()
        yaw = r.uniform(-np.pi, np.pi, k); c, s = np.cos(yaw / 2), np.sin(yaw / 2); a = q[:, 3:7].copy()
        q[:, 3:7] = np.stack([c * a[:, 0] - s * a[:, 3], c * a[:, 1] - s * a[:, 2], c * a[:, 2] + s * a[:, 1], c * a[:, 3] + s * a[:, 0]], 1)
        hard = r.random((k, 1)) ** 3
        v = np.concatenate([r.normal(0, .5, (k, 2)), r.normal(0, .2, (k, 1)), r.normal(0, .6, (k, 3)), r.normal(0, 1.5, (k, 29))], 1) * hard
        self.b.set_state(i, q, v)
        self.last[i] = (q[:, 7:][:, ACT] - Q0[ACT]) / SCALE; self.last[i] = self.last[i].clip(-1, 1)
        self.phase[i], self.left[i], self.t[i], self.push_left[i], self.since[i], self.cmd[i] = r.random(k), 0, 0, 0, 1e6, 0
        self.drift[i] = 0; self.t_push[i] = r.integers(50, 250, k); self.b.push[i] = 0
        self.owned[i] = r.random(k) < .5; self.arm[i] = q[:, 7:][:, OWN]; self.t_arm[i] = 0
        self.new_goal(i)

    def arms(self):
        """Someone else's reach: new targets every 0.5 to 3 s, moved at 1.5 rad/s."""
        r = self.rng; self.t_arm -= 1; i = np.flatnonzero(self.t_arm <= 0); k = len(i)
        if k:
            g = r.uniform(ARM_LO, ARM_HI, (k, 11))
            for cols, p in ((slice(0, 3), .5), (slice(3, 7), .3), (slice(7, 11), .3)):
                rest = r.random(k) < p; g[np.ix_(rest, np.arange(11)[cols])] = Q0[OWN][cols]
            self.arm_goal[i] = g; self.t_arm[i] = r.integers(25, 150, k)
        now = self.b.qpos[:, 7:][:, OWN]
        self.arm = np.where(self.owned[:, None] > 0, self.arm + np.clip(self.arm_goal - self.arm, -.03, .03), now)

    def new_goal(self, i):
        k, r = len(i), self.rng
        g = np.stack([r.uniform(-VBACK, VMAX[0], k), r.uniform(-VMAX[1], VMAX[1], k), r.uniform(-VMAX[2], VMAX[2], k)], 1)
        g *= r.random((k, 3)) < np.array([.65, .5, .55])
        g[r.random(k) < .3] = 0
        self.goal[i], self.t_cmd[i] = g, r.integers(150, 400, k)
        swap = i[r.random(k) < .3]; self.owned[swap] = 1 - self.owned[swap]

    def shoves(self):
        r, b = self.rng, self.b
        self.t_push -= 1; self.push_left -= 1; self.since += 1
        ended = self.push_left == 0
        b.push[ended] = 0
        won = self.since == 150
        self.level[won] = np.minimum(self.level[won] * 1.06 + 10, self.fmax)
        i = np.flatnonzero(self.t_push <= 0); k = len(i)
        if k:
            a, long = r.uniform(0, 2 * np.pi, k), r.random(k) < .12
            f = np.where(long, r.uniform(10, 60, k), self.level[i] * r.uniform(.45, 1, k))
            moving = np.abs(self.goal[i]).max(1) > .08
            q = self.b.qpos[i, 3:7]; head = np.arctan2(2 * (q[:, 0] * q[:, 3] + q[:, 1] * q[:, 2]), 1 - 2 * (q[:, 2] ** 2 + q[:, 3] ** 2))
            a = np.where(moving & (r.random(k) < .45), head + r.uniform(-1.1, 1.1, k), a)   # in the back while walking: where the first version fell
            b.push[i] = np.stack([f * np.cos(a), f * np.sin(a), 0 * a], 1)
            self.push_left[i] = np.where(long, r.integers(25, 100, k), 5)
            self.since[i] = np.where(long, 1e6, 0)
            self.t_push[i] = np.where(moving, r.integers(150, 260, k), r.integers(160, 400, k))

    def observe(self):
        b = self.b; q, v, s, r = b.qpos, b.qvel, b.sensor, self.rng
        self.vb = to_heading(q[:, 3:7], v[:, :3])
        self.on, self.left, self.phase = clock(self.cmd, self.vb, self.left, self.phase)
        self.contact = (s[:, S["touch"]] > 5).astype(float)
        o = obs(q[:, 3:7], v[:, 3:6], v[:, :3], q[:, 2], self.cmd, self.on, self.phase, self.contact, q[:, 7:], v[:, 6:], self.last)
        pos, vel = s[:, S["pos"]].reshape(-1, 2, 3), s[:, S["vel"]].reshape(-1, 2, 3)
        rel, fv = [], []
        for k in (0, 1):
            d = pos[:, k] - q[:, :3]; d[:, 2] = pos[:, k, 2] - SOLE
            rel.append(to_heading(q[:, 3:7], d)); fv.append(to_heading(q[:, 3:7], vel[:, k]))
        self.rel, self.fv = rel, fv
        self.xl = [to_heading(q[:, 3:7], s[:, S["xax"]].reshape(-1, 2, 3)[:, k])[:, 1] for k in (0, 1)]
        self.tilt = [1 - s[:, S["zax"]].reshape(-1, 2, 3)[:, k, 2] for k in (0, 1)]
        th = to_heading(q[:, 3:7], s[:, S["torso"]])
        f = to_heading(q[:, 3:7], b.push)[:, :2] / 200
        p = np.concatenate([o, f, np.clip(self.push_left, 0, 5)[:, None] / 5, s[:, S["touch"]] / 300, rel[0] * 3, rel[1] * 3, fv[0], fv[1],
                            self.tilt[0][:, None] * 5, self.tilt[1][:, None] * 5, self.xl[0][:, None] * 2, self.xl[1][:, None] * 2,
                            self.level_free()[:, None], self.level_free()[:, None] * 0, th[:, :1] * 5, th[:, 1:2] * 5, self.drift * 5, self.owned[:, None], self.owned[:, None] * (self.arm - Q0[OWN])], 1).astype(np.float32)
        self.th = th
        n = o.copy()
        n[:, :3] += r.normal(0, .01, (self.n, 3)); n[:, 3:6] += r.normal(0, .02, (self.n, 3)); n[:, 6:9] += r.normal(0, .03, (self.n, 3))
        n[:, 9] += r.normal(0, .03, self.n); n[:, 18:39] += r.normal(0, .007, (self.n, 21)); n[:, 39:60] += r.normal(0, .015, (self.n, 21))
        return n, p

    def level_free(self): return np.clip(self.since, 0, 150) / 150

    def swing(self):
        """Wanted height of each sole over the floor: a smooth 8 cm bump during that foot's half of the clock."""
        out = []
        for shift in (0., .5):
            x = ((self.phase - shift) % 1) / .45
            out.append(self.on * np.where(x < 1, .08 * np.sin(np.pi * np.clip(x, 0, 1)) ** 2, 0.))
        return out

    def step(self, a):
        """a in [-1, 1]. Returns next obs and priv (before any reset), reward, fell, timed out."""
        self.shoves(); self.arms()
        prev_on, want = self.on, self.swing()
        q = np.tile(Q0, (self.n, 1)); q[:, ACT] += SCALE * a
        own = self.owned > 0; q[np.ix_(own, OWN)] = self.arm[own]
        a = ((q[:, ACT] - Q0[ACT]) / SCALE).clip(-4, 4)            # what was really applied
        bad = self.b.step(q)
        rate = ((a - self.last) ** 2).sum(1); self.last = a.astype(float)
        self.t += 1; self.t_cmd -= 1
        cmd_used = self.cmd.copy()
        now = np.c_[to_heading(self.b.qpos[:, 3:7], self.b.qvel[:, :3])[:, :2], self.b.qvel[:, 5]] - cmd_used
        self.drift += .03 * (now - self.drift)             # error averaged over about one stride
        self.cmd += np.clip(self.goal - self.cmd, -RAMP, RAMP)
        o, p = self.observe()
        z, w, g = self.b.qpos[:, 2], self.b.qvel[:, 3:6], o_grav(self.b.qpos[:, 3:7])
        ev = ((self.vb[:, :2] - cmd_used[:, :2]) ** 2).sum(1); ew = (w[:, 2] - cmd_used[:, 2]) ** 2
        free = np.ones((self.n, 21)); free[own, 12:] = 0           # joints someone else holds cost nothing
        dq = (self.b.qpos[:, 7:][:, ACT] - Q0[ACT]) * free
        hl, hr = self.rel[0][:, 2], self.rel[1][:, 2]
        lift = (hl - want[0]) ** 2 + (hr - want[1]) ** 2
        stance = np.stack([want[0] < .01, want[1] < .01], 1)
        calm = 1 - prev_on
        terms = {
            "vel": 1.4 * np.exp(-ev / .12) + .5 * np.exp(-ev / 1.0),
            "turn": .8 * np.exp(-ew / .15) + .8 * np.exp(-ew / 1.5),
            "stride": 1.0 * np.exp(-(self.drift[:, :2] ** 2).sum(1) / .01) + .6 * np.exp(-self.drift[:, 2] ** 2 / .02),
            "alive": np.full(self.n, .2),
            "swing": .8 * np.exp(-lift / .002) + .7 * np.exp(-lift / .012),
            "contact": .25 * (self.contact == stance).sum(1),
            "upright": -4 * (g[:, 0] ** 2 + g[:, 1] ** 2) - 3 * (1 - own) * (self.th[:, 0] ** 2 + self.th[:, 1] ** 2),
            "rock": -.05 * (w[:, 0] ** 2 + w[:, 1] ** 2) - .8 * self.b.qvel[:, 2] ** 2,
            "height": -15 * np.clip(np.abs(z - .74) - .02, 0, .3) ** 2 * 4,
            "pose": -(dq ** 2 * W_POSE).sum(1) - calm * (dq ** 2 * W_STILL).sum(1),
            "rate": -self.smooth * rate,
            "joint": -4e-4 * (self.b.qvel[:, 6:18] ** 2).sum(1),
            "still": -calm * (self.since > 75) * (.03 * ((self.b.qvel[:, 6:][:, ACT] * free) ** 2).sum(1).clip(0, 30) + .4 * rate.clip(0, 3)),   # no trembling at rest
            "slip": -.4 * sum(self.contact[:, k] * (self.fv[k][:, :2] ** 2).sum(1).clip(0, 4) for k in (0, 1)),
            "feet": -.8 * (self.xl[0] ** 2 + self.xl[1] ** 2) - 2 * (self.tilt[0] + self.tilt[1]) - 8 * np.clip(.19 - (self.rel[0][:, 1] - self.rel[1][:, 1]), 0, .2)
                    - calm * 1.0 * np.abs(self.rel[0][:, 0] - self.rel[1][:, 0]),
        }
        rew = sum(terms.values())
        fell = bad | (z < .48) | (-g[:, 2] < .6)
        rew = np.where(fell, 0, rew.clip(-3, 7))
        out = (self.t >= 1000) & ~fell
        pushed = fell & (self.since < 150)
        self.level[pushed] = np.maximum(self.level[pushed] * .97 - 5, 80)
        for k, x in terms.items(): self.stats[k] = .99 * self.stats.get(k, x.mean()) + .01 * x.mean()
        for k, x in (("ev", np.sqrt(ev).mean()), ("ew", np.sqrt(ew).mean()), ("falls_per_min", fell.mean() * 3000), ("level", self.level.mean()), ("rate_raw", rate.mean()), ("fall_own", (fell & own).mean() * 6000), ("fall_walk", (fell & (np.abs(self.goal).max(1) > .08)).mean() * 3000), ("bias", np.hypot(self.drift[:, 0], self.drift[:, 1]).mean()), ("bias_w", np.abs(self.drift[:, 2]).mean())):
            self.stats[k] = .99 * self.stats.get(k, x) + .01 * x
        j = np.flatnonzero(self.t_cmd <= 0)
        if len(j): self.new_goal(j)
        i = np.flatnonzero(fell | out)
        o_next, p_next = o, p
        if len(i):
            self.reset(i)
            keep = (self.left.copy(), self.phase.copy())
            o, p = o.copy(), p.copy()
            sens = self.reset_sensors(i)
            no, np_ = sens
            o[i], p[i] = no, np_
            self.left, self.phase = keep
        self.o, self.p = o, p
        return o_next, p_next, rew.astype(np.float32), fell, out

    def reset_sensors(self, i):
        """First observation of fresh episodes: soles on the floor, feet at rest. Exact sensors arrive one step later."""
        q, v = self.b.qpos[i], self.b.qvel[i]
        self.on[i] = 0
        o = obs(q[:, 3:7], v[:, 3:6], v[:, :3], q[:, 2], self.cmd[i], self.on[i], self.phase[i], np.ones((len(i), 2)), q[:, 7:], v[:, 6:], self.last[i])
        x = np.zeros((len(i), 40), np.float32); x[:, 3:5] = .6; x[:, 5:11] = np.tile([0, .12, 0, 0, -.12, 0], (len(i), 1)) * np.float32(3); x[:, 21] = 1
        x[:, 28] = self.owned[i]; x[:, 29:] = self.owned[i][:, None] * (self.arm[i] - Q0[OWN])
        return o, np.concatenate([o, x], 1)


def o_grav(quat):
    w, x, y, z = quat.T
    return np.stack([2 * (w * y - x * z), -2 * (y * z + w * x), 2 * (x * x + y * y) - 1], 1)


if __name__ == "__main__":
    import time
    e = Env(512); t = time.time()
    for k in range(60): e.step(np.clip(e.rng.normal(0, .1, (512, 21)), -1, 1))
    print("samples/s", 512 * 60 / (time.time() - t)); print({k: round(float(v), 3) for k, v in e.stats.items()})
    # mirror check: mirrored state and action must give the mirrored next observation
    m = sim.model(); b = Batch(2, 1, m); import mujoco
    r = np.random.default_rng(1); q = sim.start_poses(m, 1, r)[0]; v = r.normal(0, .3, 35)
    full_p = np.arange(29); full_s = np.ones(29)
    full_p[ACT] = ACT[AP]; full_s[ACT] = AS
    for a_, c_ in ((17, 24), (19, 26), (20, 27), (21, 28)): full_p[a_], full_p[c_] = c_, a_
    full_s[[17, 24, 19, 26, 21, 28]] = -1
    qm, vm = q.copy(), v.copy()
    qm[4] *= -1; qm[6] *= -1; qm[1] *= -1; qm[7:] = q[7:][full_p] * full_s
    vm[[1, 3, 5]] *= -1; vm[6:] = v[6:][full_p] * full_s
    b.set_state(0, q, v); b.set_state(1, qm, vm)
    a = r.uniform(-.3, .3, 21)
    for k in range(10):
        T = np.tile(Q0, (2, 1)); T[0, ACT] += SCALE * a; T[1, ACT] += SCALE * a[AP] * AS; b.step(T)
        o = obs(b.qpos[:, 3:7], b.qvel[:, 3:6], b.qvel[:, :3], b.qpos[:, 2], np.zeros((2, 3)), np.zeros(2), np.zeros(2), (b.sensor[:, 6:8] > 5) * 1., b.qpos[:, 7:], b.qvel[:, 6:], np.stack([a, a[AP] * AS]))
        if k in (0, 4, 9): print("mirror gap", k, np.abs(o[0][OP] * OS - o[1]).max())
