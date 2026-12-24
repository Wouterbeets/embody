"""Batched walking environment on rig/batch.py: randomised robots, pushes, commands, rewards."""
import os
import numpy as np, mujoco
from fastmodel import fast_model, rb
import gait as G

SUB, H = 4, .005
W = dict(lin=1.2, lin_f=1.8, yaw=1.1, yaw_f=1.2, alive=.5, tilt=-3.0, height=-20.0, vz=-1.0, wxy=-.05, da=-.012, dda=-.004, tau=-2e-5, acc=-1.5e-7,
         phase=.7, swing=-60.0, slip=-.2, hips=-1.2, waist=-1.5, arms=-.4, width=-6.0, flat=-.6, still=-.6, still_dq=-.008, over=-.02, creep=-3.0)


class Env:
    def __init__(self, n, threads=4, seed=0, nmodels=48):
        self.n, self.rng = n, np.random.default_rng(seed)
        self.mods, pr = make_models(nmodels, seed)
        idx = np.arange(n) % nmodels
        self.b = rb.Batch(n, threads, [self.mods[i] for i in idx])
        self.priv0 = pr[idx]
        self.delay = self.rng.integers(0, 3, n)
        self.clock = G.Clock(n)
        self.last, self.last2, self.target = np.zeros((n, G.NA)), np.zeros((n, G.NA)), np.tile(G.Q0, (n, 1))
        self.want, self.cmd_t, self.push_t, self.push_left, self.t = np.zeros((n, 3)), np.zeros(n, int), np.zeros(n, int), np.zeros(n, int), np.zeros(n, int)
        self.push, self.dq_prev = np.zeros((n, 3)), np.zeros((n, G.NA))
        self.ext, self.ext_goal, self.ext_q = np.zeros(n, bool), np.zeros((n, 11)), np.zeros((n, 11))
        self.level, self.fmax, self.ext_frac, self.noise = .4, 50.0, 0.0, 1.0
        self.sums = {k: 0.0 for k in W}; self.cnt = 0
        self.reset(np.arange(n)); self.t[:] = self.rng.integers(0, 1000, n)

    def reset(self, i):
        k, r = len(i), self.rng
        if not k: return
        yaw = r.uniform(-np.pi, np.pi, k); big = (r.random(k) < .3)[:, None]
        qp = np.zeros((k, self.b.nq)); qp[:, 2] = .735 + r.uniform(0, .02, k)
        rp = r.uniform(-1, 1, (k, 2)) * np.where(big, .15, .03)
        cy, sy = np.cos(yaw / 2), np.sin(yaw / 2)
        qp[:, 3], qp[:, 4], qp[:, 5], qp[:, 6] = cy, cy * rp[:, 0] / 2 - sy * rp[:, 1] / 2, cy * rp[:, 1] / 2 + sy * rp[:, 0] / 2, sy
        qp[:, 3:7] /= np.linalg.norm(qp[:, 3:7], axis=1, keepdims=True)
        qp[:, 7:] = np.clip(G.Q0 + r.uniform(-1, 1, (k, G.NA)) * np.where(big, .16, .03), G.LO, G.HI)
        cr = r.uniform(0, .7, k) * (r.random(k) < .5) * big[:, 0]   # some start half risen, as a getup may hand over
        for a in (7, 13): qp[:, a] -= cr / 2; qp[:, a + 3] += cr; qp[:, a + 4] -= cr / 2
        qp[:, 7:] = np.clip(qp[:, 7:], G.LO, G.HI)
        qp[:, 2] -= .3 * (np.cos(.312) + np.cos(.357) - np.cos(.312 + cr / 2) - np.cos(.357 + cr / 2))
        qv = r.uniform(-1, 1, (k, self.b.nv)) * np.where(big, .4, .05)
        self.b.set_state(i, qp, qv)
        self.b.sensor[i] = 0; self.b.sensor[i, 6:8] = 180
        # feet are needed before the first step: nominal, close enough
        c, s = np.cos(yaw), np.sin(yaw)
        for o, y in ((0, G.FOOT_Y), (3, -G.FOOT_Y)):
            self.b.sensor[i, o], self.b.sensor[i, o + 1], self.b.sensor[i, o + 2] = -s * y, c * y, .036
        self.clock.reset(i)
        self.last[i] = self.last2[i] = 0; self.target[i] = qp[:, 7:]; self.dq_prev[i] = 0
        self.t[i] = 0; self.push_left[i] = 0; self.push[i] = 0; self.push_t[i] = r.integers(50, 250, k)
        self.ext[i] = r.random(k) < self.ext_frac; self.ext_q[i] = qp[:, 7 + 12:]; self.ext_goal[i] = G.Q0[12:]
        self.command(i)

    def command(self, i):
        k, r = len(i), self.rng
        hi, lo = np.array([1.1, .5, 1.2]) * self.level, np.array([-.6, -.5, -1.2]) * self.level
        c = r.uniform(lo, hi, (k, 3)); u = r.random(k)
        fast = r.random(k) < .25; c[fast, 0] = r.uniform(.6, 1.0, fast.sum()) * hi[0]
        only = np.full(k, -1); only[u < .56] = 2; only[u < .40] = 1; only[u < .26] = 0
        for a in range(3): m = (only >= 0) & (only != a); c[m, a] = 0
        c[u > .74] = 0
        self.want[i] = c; self.cmd_t[i] = r.integers(150, 350, k)

    def obs(self):
        b, r = self.b, self.rng
        self.h, self.g, self.v, self.feet = G.features(b.qpos[:, :3], b.qpos[:, 3:7], b.qvel[:, :3], b.sensor[:, 0:3], b.sensor[:, 3:6])
        self.s, self.c = self.clock.step(self.want, self.v, b.qvel[:, 5], self.feet)
        self.contact = (b.sensor[:, 6:8] > 5).astype(float)
        a = (self.g, b.qvel[:, 3:6], self.v, b.qpos[:, 2], self.clock.cmd, self.s, self.c, self.clock.on.astype(float), self.contact, self.feet, b.qpos[:, 7:], b.qvel[:, 6:], self.last)
        clean = G.observe(*a).astype(np.float32)
        z = r.standard_normal(clean.shape, dtype=np.float32) * NOISE * self.noise
        hv = np.concatenate([G.turn(b.sensor[:, 8:11], self.h), G.turn(b.sensor[:, 11:14], self.h)], 1)
        p = G.turn(self.push, self.h) / 200
        priv = np.concatenate([clean, self.clock.vf - self.clock.cmd, b.sensor[:, 6:8] / 300, hv, b.sensor[:, [2, 5]] * 10, p[:, :2], self.want, self.last2, self.priv0], 1)
        return clean + z, np.clip(priv, -20, 20).astype(np.float32)

    def step(self, act):
        n, b, r = self.n, self.b, self.rng
        act = np.clip(act.astype(float), -6, 6)
        ref = G.reference(self.s)
        tgt = np.clip(ref + act * G.SCALE, G.LO, G.HI)
        if self.ext.any():
            e = self.ext; self.ext_q[e] += np.clip(self.ext_goal[e] - self.ext_q[e], -.03, .03); tgt[e, 12:] = self.ext_q[e]
            f = e & (r.random(n) < .01); self.ext_goal[f] = (G.Q0[12:] + r.uniform(-1, 1, (f.sum(), 11)) * EXT)
        applied = (tgt - ref) / G.SCALE
        start = self.push_t <= 0
        if start.any():
            k = start.sum(); long = r.random(k) < .15; a = r.uniform(-np.pi, np.pi, k)
            f = np.where(long, r.uniform(5, 40, k), r.uniform(.1, 1, k) * self.fmax)
            self.push[start] = np.stack([f * np.cos(a), f * np.sin(a), 0 * a], 1)
            self.push_left[start] = np.where(long, r.integers(25, 100, k), 5); self.push_t[start] = r.integers(120, 320, k)
        self.push_t -= 1; self.push[self.push_left <= 0] = 0; self.push_left -= 1
        c = np.zeros((n, SUB, b.nc)); c[:, :, :G.NA] = tgt[:, None]
        for d in range(2): m = self.delay > d; c[m, d, :G.NA] = self.target[m]
        x = G.NA + 6 * b.torso; c[:, :, x:x + 3] = self.push[:, None]
        st, se = b.pool.rollout(b.models, b.data, b.state, c, control_spec=b.cspec, nstep=SUB, initial_warmstart=b.warm)
        b.state[:], b.sensor[:] = st[:, -1], se[:, -1]
        bad = ~np.isfinite(b.state).all(1) | (np.abs(b.qvel).max(1) > 100)
        if bad.any(): b.state[bad] = 0; b.state[bad, 4] = 1.0; b.sensor[bad] = 0
        self.t += 1; self.cmd_t -= 1
        # reward
        q, dq = b.qpos[:, 7:], b.qvel[:, 6:]
        h, g = G.heading(b.qpos[:, 3:7]); v = G.turn(b.qvel[:, :3], h); cmd = self.clock.cmd; vf = self.clock.vf
        tau = np.clip(G.KP * (tgt - q) - G.KD * dq, -G.TAU, G.TAU)
        contact = b.sensor[:, 6:8] > 5; on = self.clock.on
        zf = b.sensor[:, [2, 5]] - .036; u = np.stack([np.maximum(0, self.s), np.maximum(0, -self.s)], 1)
        want = np.where(on[:, None], u < .15, True); free = np.where(on[:, None], u < .3, False) & (u >= .0) & (u > .0)
        fv = b.sensor[:, 8:14].reshape(n, 2, 3); lf, rf = G.turn(b.sensor[:, 0:3], h), G.turn(b.sensor[:, 3:6], h)
        wid = lf[:, 1] - rf[:, 1]
        dev = q - G.Q0; gy = np.arctan2(g[:, 0], -g[:, 2])   # pelvis pitch, nose down positive
        pitch = gy[:, None] + q[:, [0, 6]] + q[:, [3, 9]] + q[:, [4, 10]]
        e1 = ((v[:, :2] - cmd[:, :2]) ** 2).sum(1); e2 = ((vf[:, :2] - cmd[:, :2]) ** 2).sum(1)
        y1, y2 = (b.qvel[:, 5] - cmd[:, 2]) ** 2, (vf[:, 2] - cmd[:, 2]) ** 2
        idle = ~on; own = ~self.ext
        z0 = .735
        T = dict(lin=np.exp(-e1 / .15), lin_f=np.exp(-e2 / .02), yaw=np.exp(-y1 / .2), yaw_f=np.exp(-y2 / .03), alive=np.ones(n),
                 tilt=(g[:, :2] ** 2).sum(1), height=(b.qpos[:, 2] - z0) ** 2, vz=b.qvel[:, 2] ** 2, wxy=(b.qvel[:, 3:5] ** 2).sum(1),
                 da=((applied - self.last) ** 2).sum(1), dda=((applied - 2 * self.last + self.last2) ** 2).sum(1), tau=(tau ** 2).sum(1),
                 acc=(((dq - self.dq_prev) / G.DT) ** 2).sum(1), phase=((contact == want) | free).sum(1) - 1.0,
                 swing=(((zf - .07 * u) ** 2) * (u > 0)).sum(1), slip=(contact * np.linalg.norm(fv[:, :, :2], axis=2)).sum(1),
                 hips=(dev[:, [1, 7]] ** 2).sum(1) + .4 * (dev[:, [2, 8]] ** 2).sum(1), waist=(dev[:, 12:15] ** 2).sum(1) * own, arms=(dev[:, 15:] ** 2).sum(1) * own,
                 width=np.maximum(0, .19 - wid) + .5 * np.maximum(0, wid - .36), flat=(pitch ** 2).sum(1),
                 still=(dev[:, :12] ** 2).sum(1) * idle, still_dq=(dq ** 2).sum(1) * idle, over=(np.maximum(0, np.abs(tau) / G.TAU - .8)).sum(1) * 10,
                 creep=np.minimum(.6, np.hypot(vf[:, 0], vf[:, 1]) + .4 * np.abs(vf[:, 2])) * (idle | (np.abs(self.want).sum(1) == 0)))
        rew = 0
        for k, x in T.items(): t = W[k] * x; rew = rew + t; self.sums[k] += t.mean()
        self.cnt += 1
        up = -g[:, 2]
        fell = bad | (b.qpos[:, 2] < .48) | (up < .6)
        rew = np.clip(rew, -3, 6) * G.DT - 2.0 * fell
        self.last2[:], self.last[:], self.target[:], self.dq_prev[:] = self.last, applied, tgt, dq
        late = (self.t >= 1000) & ~fell
        done = fell | late
        self.err = np.sqrt(e2), np.sqrt(y2)
        re = np.flatnonzero((self.cmd_t <= 0) & ~done); self.command(re)
        self.reset(np.flatnonzero(done))
        return rew.astype(np.float32), fell, late


NOISE = np.concatenate([np.full(3, .01), np.full(3, .03), np.full(3, .03), [.02], np.zeros(8), np.full(6, .01), np.full(23, .01), np.full(23, .03), np.zeros(23)]).astype(np.float32)
EXT = np.r_[.3, .1, .2, 1.3, .5, .6, .7, 1.3, .5, .6, .7]
PRIV_P, PRIV_S = G.blocks((G.OBS_P, G.OBS_S), ([0, 1, 2], [1, -1, -1]), ([1, 0], [1, 1]), G.FEET, ([1, 0], [1, 1]), ([0, 1], [1, -1]), ([0, 1, 2], [1, -1, -1]), G.J,
                          ([0, 1, 3, 2, 4, 5], [1, 1, 1, 1, 1, -1]))


def make_models(k, seed):
    rng = np.random.default_rng(seed); out, pr = [], np.zeros((k, 6))
    for j in range(k):
        m = fast_model(timestep=H); e = float(j > 0)
        torso = m.body("robot0_torso_link").id; hands = [i for i in range(m.nbody) if "wrist_yaw" in m.body(i).name]
        soles = [m.geom(f"robot0_g{i}_col").id for i in (6, 12)]
        fr = 1 + e * rng.uniform(-.5, .3); dm = e * rng.uniform(-2.5, 4); load = e * rng.uniform(0, .8, 2) * (rng.random() < .5); dc = e * rng.uniform(-.025, .025, 3)
        m.geom_friction[[m.geom("floor").id, *soles], 0] = fr
        m.body_mass[torso] += dm; m.body_mass[hands] += load; m.body_ipos[torso] += dc
        g = 1 + e * rng.uniform(-.12, .12, m.nu)
        m.actuator_gainprm[:, 0] *= g; m.actuator_biasprm[:, 1] *= g; m.actuator_biasprm[:, 2] *= 1 + e * rng.uniform(-.15, .15, m.nu)
        m.dof_armature[6:] *= 1 + e * rng.uniform(-.2, .3); m.dof_damping[6:] = .08 + e * rng.uniform(-.03, .22)
        mujoco.mj_setConst(m, mujoco.MjData(m))
        out.append(m); pr[j] = [fr - 1, dm / 4, *load, *(dc[:2] * 40)]
    return out, pr
