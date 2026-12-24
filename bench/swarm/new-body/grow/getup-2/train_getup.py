"""PPO for getting up, on CPU. python train_getup.py --out runs/a --seed 2 --minutes 60 [--init ckpt.pt] [--set key=value ...]"""
import argparse, json, math, os, sys, time
import numpy as np
import torch, torch.nn as nn
sys.path.insert(0, os.environ.get("RIG", "../kit/rig"))
from batch import Batch, SENSORS, train_model
from selfcol import add_self_contact
from g1_world import KP0, Q_INIT, QMAX, QMIN, TAU

CFG = dict(n=1024, horizon=24, episode=150, gamma=.985, lam=.95, epochs=4, minibatch=4096, lr=5e-4, kl=.012, ent=.003, std=.7,
           assist=250.0, assist_step=.96, p_fallen=.15, p_stand=.15, p_box=.4,
           w_head=1.0, w_height=1.0, w_feet=.5, w_stand=2.0, w_calm=1.0, w_pose=.5, w_rate=.004, w_tau=.02, w_dq=.02, w_limit=1.0, w_fast=.2, self_contact=1, kick=.4, lidar=0, gap=.32, blind=.3, p_front=0., w_sink=5., p_shove=0., shove=.7)
NOMINAL = Q_INIT[:29].copy()
SCALE = np.minimum(.5 * TAU[:29] / KP0[:29], .8); SCALE[[20, 21, 27, 28]] = .15
LO, HI = QMIN[:29] + .03, QMAX[:29] - .03
RATED = np.array([32, 20, 32, 20, 37, 37] * 2 + [32, 37, 37] + [37, 37, 37, 37, 37, 22, 22] * 2, float)   # rad/s, as remembered from the data sheet
OBS, PRIV = 99, 12


def body_frame(quat, v):
    w, u = quat[:, :1], -quat[:, 1:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def observe(qpos, qvel, touch, last):
    quat = qpos[:, 3:7]; g = body_frame(quat, np.tile([0., 0., -1.], (len(qpos), 1)))
    return np.concatenate([g, qvel[:, 3:6] * .25, body_frame(quat, qvel[:, :3]) * .5, qpos[:, 2:3], (touch > 5).astype(float),
                           qpos[:, 7:] - NOMINAL, qvel[:, 6:] * .05, last], 1).astype(np.float32)


RAYS = 12


def rays(quat, xy, boxes, far=1.5):
    """Lidar stand-in: closeness (0 clear, 1 touching) of box faces in 12 level directions around the pelvis, first one where the robot will face once up."""
    w, x, y, z = quat.T
    fx = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)], 1); fz = np.stack([2 * (x * z + w * y), 2 * (y * z - w * x)], 1)
    h = fx[:, :2] - fx[:, 2:] * fz; a = np.arctan2(h[:, 1], h[:, 0])[:, None] + np.arange(RAYS) * 2 * np.pi / RAYS
    d = np.stack([np.cos(a), np.sin(a)], -1); d = np.where(np.abs(d) < 1e-6, 1e-6, d); best = np.full(a.shape, far)
    for k in range(boxes.shape[1]):   # boxes: n x k x (x, y, half x, half y)
        c, s = boxes[:, k, None, :2] - xy[:, None], boxes[:, k, None, 2:]
        t1, t2 = (c - s) / d, (c + s) / d; near, out = np.minimum(t1, t2).max(-1), np.maximum(t1, t2).min(-1)
        best = np.where((out > 0) & (near < out), np.minimum(best, np.maximum(near, 0)), best)
    return 1 - best / far


class Env:
    def __init__(self, c, seed):
        self.c, self.rng = c, np.random.default_rng(seed); n = c["n"]
        m = train_model(boxes=2); m = add_self_contact(m) if c['self_contact'] else m; ids = [m.geom(f"box{k}").id for k in range(2)]
        m.geom_size[ids[0]], m.geom_size[ids[1]] = [1.2, .3, .45], [.3, 1.2, .45]
        for i in ids: m.geom_rbound[i] = np.linalg.norm(m.geom_size[i]); m.geom_aabb[i, 3:] = m.geom_size[i]
        assert m.nmocap == 4   # two unused hand targets come first, then the two boxes
        models = []
        import copy
        for k in range(16):
            x = copy.copy(m); x.geom_friction[x.geom("floor").id, 0] = self.rng.uniform(.6, 1.2)
            x.body_mass[:] *= self.rng.uniform(.95, 1.05); x.dof_armature[6:] *= self.rng.uniform(.9, 1.1); models.append(x)
        self.b = Batch(n, 4, [models[i % 16] for i in range(n)])
        z = np.load("starts.npz"); self.pool = {k: z[k] for k in z}
        self.last = np.zeros((n, 29)); self.t = np.zeros(n, int); self.kind = np.zeros(n, int); self.box = np.zeros(n, bool); self.help = np.zeros(n)
        f = np.load("starts_front.npz"); self.front_s, self.front_b = f["s"], f["b"]; self.front = np.zeros(n, bool); self.rose = np.zeros(n, bool); self.sunk = np.zeros(n, int)
        self.assist = c["assist"]; self.calm = np.zeros(n, int); self.first = np.full(n, 999)
        self.seen = np.zeros((n, RAYS)); self.nolidar = np.zeros(n, bool); self.k = 0
        self.stats = []; self.reset(np.arange(n)); self.t[:] = self.rng.integers(0, c["episode"], n)

    def reset(self, ids):
        c, r, n = self.c, self.rng, len(ids)
        if not n: return
        u = r.random(n); kind = np.where(u < c["p_stand"], 2, np.where(u < c["p_stand"] + c["p_fallen"], 1, 0))
        self.rose[ids] = False; self.sunk[ids] = 0; self.front[ids] = (kind == 0) & (r.random(n) < c["p_front"])
        for i, k in zip(ids, kind):
            if self.front[i]:
                j = r.integers(len(self.front_s)); s = self.front_s[j]; self.box[i] = True
                self.b.set_state(i, s[:36], s[36:]); self.b.qpos[i, 2] += .01
                self.b.boxes[i, 6:] = [50, 0, 0, *self.front_b[j], .45]; continue
            if k == 2:
                s = np.zeros(71); bend = r.uniform(0, 1) ** 2 * 1.2; q = NOMINAL.copy()
                q[[0, 6]] -= bend; q[[3, 9]] += 1.7 * bend; q[[4, 10]] -= .5 * bend; q = np.clip(q + r.normal(0, .08, 29), LO, HI)
                tilt = r.normal(0, .08, 2); s[3:7] = [1, *(tilt / 2), 0]; s[3:7] /= np.linalg.norm(s[3:7])
                th, kn = q[0], q[3]; s[2] = .10 + .33 * math.cos(th) + .32 * math.cos(th + kn) + .03
                s[7:36] = q; s[36:42] = r.normal(0, .3, 6); s[42:] = r.normal(0, .3, 29)
            else:
                p = self.pool["fallen" if k else "supine"]; s = p[r.integers(len(p))].copy(); s[2] += .01
                s[:2] = 0
            # turn about the vertical, except beside a box, where the robot stays square to it
            box = k != 2 and r.random() < c["p_box"]; self.box[i] = box
            pos = np.array([[50., 0, 0], [60., 0, 0]])
            if box:
                a = r.normal(0, .12)
                m = r.integers(5)
                if m in (0, 1, 3, 4): pos[0] = [r.uniform(-.4, .9), r.choice([-1, 1]) * (.3 + r.uniform(c["gap"], .62)), .45]
                if m == 2 or m == 3: pos[1] = [r.choice([-.3 - r.uniform(.68, .9), .3 + r.uniform(.98, 1.25)]), 0, .45]
            else: a = r.uniform(-np.pi, np.pi)
            if k != 0 and box: a = r.uniform(-np.pi, np.pi)
            ca, sa = math.cos(a / 2), math.sin(a / 2); w, x, y, z = s[3:7]
            s[3:7] = [ca * w - sa * z, ca * x - sa * y, ca * y + sa * x, ca * z + sa * w]
            vx, vy = s[36:38].copy(); s[36:38] = [math.cos(a) * vx - math.sin(a) * vy, math.sin(a) * vx + math.cos(a) * vy]
            self.b.set_state(i, s[:36], s[36:]); self.b.boxes[i, 6:] = pos.reshape(-1)
        self.b.sensor[ids] = 0; self.last[ids] = 0; self.t[ids] = 0; self.kind[ids] = kind; self.calm[ids] = 0; self.first[ids] = 999
        self.nolidar[ids] = r.random(n) < c["blind"]; self.seen[ids] = self.scan(ids)
        self.help[ids] = np.where(r.random(n) < .25, 0, r.uniform(.5, 1, n)) * self.assist * (kind != 2)

    def scan(self, ids):
        b = self.b; bx = np.concatenate([b.boxes[ids, 6:].reshape(-1, 2, 3)[:, :, :2], np.tile([[1.2, .3], [.3, 1.2]], (len(ids), 1, 1))], 2)
        return rays(b.qpos[ids, 3:7], b.qpos[ids, :2], bx) * ~self.nolidar[ids, None]

    def obs(self):
        b = self.b; o = observe(b.qpos, b.qvel, b.sensor[:, 6:8], self.last)
        rel = b.boxes[:, 6:].reshape(-1, 2, 3)[:, :, :2] - b.qpos[:, None, :2]
        yaw = np.arctan2(2 * (b.qpos[:, 3] * b.qpos[:, 6] + b.qpos[:, 4] * b.qpos[:, 5]), 1 - 2 * (b.qpos[:, 5] ** 2 + b.qpos[:, 6] ** 2))
        feet = np.concatenate([b.sensor[:, 0:3] - b.qpos[:, :3], b.sensor[:, 3:6] - b.qpos[:, :3]], 1) * (b.sensor[:, 2:3] != 0)
        p = np.concatenate([np.clip(rel, -3, 3).reshape(-1, 4) , np.sin(yaw)[:, None], np.cos(yaw)[:, None], self.help[:, None] / 250, self.t[:, None] / self.c["episode"],
                            feet[:, [0, 1, 3, 4]]], 1)
        if self.c["lidar"]: s = self.seen.astype(np.float32); return np.concatenate([o, s], 1), np.concatenate([o, p, s], 1).astype(np.float32)
        return o, np.concatenate([o, p], 1).astype(np.float32)

    def step(self, a):
        c, b = self.c, self.b
        a = np.clip(a, -8, 8); q = NOMINAL + SCALE * a; tgt = np.clip(q, LO, HI)
        over = np.abs(q - tgt).sum(1)
        b.push[:] = 0; b.push[:, 2] = self.help * np.clip((.75 - b.qpos[:, 2]) / .2, 0, 1)
        hit = np.flatnonzero((self.calm > 5) & (self.rng.random(c["n"]) < .01))   # small knocks while standing
        if len(hit) and c["kick"]: b.qvel[hit, :2] += self.rng.normal(0, c["kick"], (len(hit), 2)); b.qvel[hit, 3:6] += self.rng.normal(0, c["kick"], (len(hit), 3))
        if c["p_shove"]:   # just risen and still drifting, mostly backwards, as after a push-off from a cabinet
            hit = np.flatnonzero((self.calm == 2) & (self.rng.random(c["n"]) < c["p_shove"]))
            yaw = np.arctan2(2 * (b.qpos[hit, 3] * b.qpos[hit, 6] + b.qpos[hit, 4] * b.qpos[hit, 5]), 1 - 2 * (b.qpos[hit, 5] ** 2 + b.qpos[hit, 6] ** 2))
            way = yaw + np.pi + np.where(self.rng.random(len(hit)) < .7, self.rng.normal(0, .3, len(hit)), self.rng.uniform(-np.pi, np.pi, len(hit)))
            b.qvel[hit, :2] += self.rng.uniform(.1, c["shove"], len(hit))[:, None] * np.stack([np.cos(way), np.sin(way)], 1)
        bad = b.step(tgt); self.t += 1
        p, v, z = b.qpos, b.qvel, b.qpos[:, 2]
        up = 1 - 2 * (p[:, 4] ** 2 + p[:, 5] ** 2)
        tau = np.clip(KP0[:29] * (tgt - p[:, 7:]), -TAU[:29], TAU[:29]) / TAU[:29]
        h = np.clip((z - .08) / .62, 0, 1); head = np.clip((z + .45 * up - .1) / 1.05, 0, 1)
        mid = (b.sensor[:, 0:2] + b.sensor[:, 3:5]) / 2; off = ((mid - p[:, :2]) ** 2).sum(1); touch = (b.sensor[:, 6:8] > 5).all(1)
        stand = (z > .67) & (up > .93); self.calm = np.where(stand, self.calm + 1, 0)
        self.first = np.where((self.calm == 1), self.t, self.first)
        speed = (v[:, :2] ** 2).sum(1) + .25 * (v[:, 3:6] ** 2).sum(1) + .5 * v[:, 2] ** 2
        r = (c["w_height"] * h * np.clip(up, 0, 1) + c["w_head"] * head + c["w_feet"] * np.exp(-off / .06) * (.2 + h)
             + stand * (c["w_stand"] + c["w_calm"] * np.exp(-speed) * (.5 + .5 * touch) + c["w_pose"] * np.exp(-1.5 * ((p[:, 7:] - NOMINAL) ** 2).mean(1) * 10))
             - c["w_rate"] * ((a - self.last) ** 2).sum(1) - c["w_tau"] * (tau ** 2).sum(1)
             - c["w_dq"] * np.maximum(np.abs(v[:, 6:]) - .8 * RATED, 0).sum(1) - c["w_limit"] * np.minimum(over, 2) * .2
             - c["w_fast"] * np.maximum(np.abs(v[:, 2]) - 2.5, 0) - 2 * np.maximum(z - .82, 0)) * .1
        sink = self.rose & (z < .46); self.rose = (self.rose | (z > .5)) & ~sink; self.sunk += sink   # up once, then down again: a scored fall in the kitchen
        r -= c["w_sink"] * sink
        r[bad] = -1
        self.last = a.copy(); self.k += 1
        if self.c["lidar"] and self.k % 5 == 0: self.seen = self.scan(np.arange(c["n"]))   # 10 frames a second
        done = bad | (self.t >= c["episode"])
        return r.astype(np.float32), bad, done

    def finish(self, done):
        ids = np.flatnonzero(done)
        for i in ids: self.stats.append((self.kind[i], self.box[i], self.help[i] < 1, self.calm[i] >= 25, self.first[i] if self.calm[i] >= 25 else np.nan, self.front[i], self.sunk[i] == 0 and self.calm[i] >= 25))
        self.reset(ids)


class Norm:
    def __init__(self, n): self.m, self.v, self.k = np.zeros(n), np.ones(n), 1e-3
    def add(self, x):
        x = x.reshape(-1, x.shape[-1]); m, v, k = x.mean(0), x.var(0), len(x); d = m - self.m; t = self.k + k
        self.v = (self.v * self.k + v * k + d ** 2 * self.k * k / t) / t; self.m = self.m + d * k / t; self.k = min(t, 2e7)
    def __call__(self, x): return np.clip((x - self.m) / np.sqrt(self.v + 1e-4), -8, 8).astype(np.float32)


def mlp(i, o, hidden=(256, 256, 128), gain=1.0):
    L, last = [], i
    for h in hidden: L += [nn.Linear(last, h), nn.ELU()]; last = h
    L.append(nn.Linear(last, o)); net = nn.Sequential(*L)
    with torch.no_grad(): net[-1].weight *= gain; net[-1].bias *= 0
    return net


def main():
    A = argparse.ArgumentParser(); A.add_argument("--out", required=True); A.add_argument("--seed", type=int, default=2); A.add_argument("--minutes", type=float, default=60)
    A.add_argument("--msteps", type=float, default=1e9); A.add_argument("--init"); A.add_argument("--set", nargs="*", default=[]); A = A.parse_args()
    c = dict(CFG)
    for s in A.set: k, v = s.split("="); assert k in c, k; c[k] = type(c[k])(float(v))
    os.makedirs(A.out, exist_ok=True); json.dump(c, open(f"{A.out}/config.json", "w"), indent=1)
    torch.manual_seed(A.seed); torch.set_num_threads(4)
    extra = RAYS if c['lidar'] else 0
    env = Env(c, A.seed); pi, vf = mlp(OBS + extra, 29, gain=.05), mlp(OBS + PRIV + extra, 1); logstd = nn.Parameter(torch.full((29,), math.log(c["std"])))
    no, nv = Norm(OBS + extra), Norm(OBS + PRIV + extra); lr, samples, it = c["lr"], 0, 0
    if A.init:
        k = torch.load(A.init, weights_only=False)
        for net, norm, size in (("pi", "no", OBS + extra), ("vf", "nv", OBS + PRIV + extra)):   # new senses start with no influence
            w = k[net]["0.weight"]; new = size - w.shape[1]
            if new: k[net]["0.weight"] = torch.cat([w, torch.zeros(len(w), new)], 1); k[norm]["m"] = np.r_[k[norm]["m"], np.zeros(new)]; k[norm]["v"] = np.r_[k[norm]["v"], np.full(new, .1)]
        pi.load_state_dict(k["pi"]); vf.load_state_dict(k["vf"]); no.__dict__.update(k["no"]); nv.__dict__.update(k["nv"])
        logstd.data[:] = k["logstd"]; samples = k["samples"]; lr = 2e-4
        env.assist = c["assist"] if any(s.startswith("assist=") for s in A.set) else k["assist"]
        if any(s.startswith("std=") for s in A.set): logstd.data[:] = math.log(c["std"])
        env.reset(np.arange(c["n"])); env.t[:] = env.rng.integers(0, c["episode"], c["n"])
    params = [*pi.parameters(), *vf.parameters(), logstd]; opt = torch.optim.Adam(params, lr=lr)
    T, n, t0 = c["horizon"], c["n"], time.time(); log = open(f"{A.out}/log.txt", "a", buffering=1); lastsave = 0
    begin = samples
    while time.time() - t0 < A.minutes * 60 and samples - begin < A.msteps * 1e6:
        O, P, U, L, R, V, D = [], [], [], [], [], [], []
        ts = time.time(); std = logstd.exp().detach()
        with torch.no_grad():
            for _ in range(T):
                o, p = env.obs()
                if it == 0 and not A.init: no.add(o); nv.add(p)
                O.append(o); P.append(p)
                mu = pi(torch.from_numpy(no(o))); a = mu + std * torch.randn_like(mu)
                U.append(a.numpy()); L.append((-.5 * ((a - mu) / std) ** 2 - std.log()).sum(1).numpy()); V.append(vf(torch.from_numpy(nv(p)))[:, 0].numpy())
                r, bad, done = env.step(a.numpy())
                if done.any():      # running out of time is not failure: bootstrap from the value of the last state
                    _, p2 = env.obs(); tail = done & ~bad
                    if tail.any(): r[tail] += c["gamma"] * vf(torch.from_numpy(nv(p2[tail])))[:, 0].numpy()
                    env.finish(done)
                R.append(r); D.append(done)
            _, p = env.obs(); nxt = vf(torch.from_numpy(nv(p)))[:, 0].numpy()
        adv, g = np.zeros((T, n), np.float32), 0
        for k in reversed(range(T)):
            live = 1 - D[k]; delta = R[k] + c["gamma"] * nxt * live - V[k]; g = delta + c["gamma"] * c["lam"] * live * g; adv[k] = g; nxt = V[k]
        O, P = np.concatenate(O), np.concatenate(P); ret = torch.from_numpy(adv.reshape(-1) + np.concatenate(V)); adv = torch.from_numpy(adv.reshape(-1).copy())
        X, Y, U, L = torch.from_numpy(no(O)), torch.from_numpy(nv(P)), torch.from_numpy(np.concatenate(U)), torch.from_numpy(np.concatenate(L)); ts1 = time.time()
        with torch.no_grad(): mu0 = pi(X)
        adv = (adv - adv.mean()) / (adv.std() + 1e-6); kl = 0; stop = False
        for e in range(c["epochs"]):
            for i in torch.randperm(len(X)).split(c["minibatch"]):
                mu, sd = pi(X[i]), logstd.exp(); lp = (-.5 * ((U[i] - mu) / sd) ** 2 - logstd).sum(1); ratio = (lp - L[i]).exp()
                loss = -torch.min(ratio * adv[i], ratio.clamp(.8, 1.2) * adv[i]).mean() + .5 * ((vf(Y[i])[:, 0] - ret[i]) ** 2).mean() - c["ent"] * logstd.sum()
                opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(params, 1.0); opt.step()
                with torch.no_grad(): kl = float((((mu - mu0[i]) / std) ** 2).sum(1).mean() / 2)
                if kl > 4 * c["kl"]: stop = True; break
            if stop: break
        lr = float(np.clip(lr / 1.3 if kl > 1.6 * c["kl"] else lr * 1.15 if kl < .7 * c["kl"] else lr, 3e-5, 1.5e-3))
        for q in opt.param_groups: q["lr"] = lr
        with torch.no_grad(): logstd.clamp_(math.log(.08), math.log(1.2))
        no.add(O); nv.add(P); samples += len(O); it += 1
        if it % 10 == 0:
            s = np.array(env.stats[-4000:], float); env.stats = env.stats[-4000:] if len(env.stats) > 4000 else env.stats
            f = lambda m, k: float(np.nanmean(s[m, k])) if m.any() else float("nan")
            sup, fal, free = s[:, 0] == 0, s[:, 0] == 1, s[:, 2] == 1; bx = s[:, 1] == 1
            up = f(sup, 3)
            if up > .6: env.assist *= c["assist_step"]; env.assist = env.assist if env.assist > 5 else 0.
            log.write(f"{time.strftime('%H:%M:%S')} it {it} M {samples/1e6:.2f} rew {np.mean(R):.3f} supine {up:.2f} free {f(sup&free&~bx,3):.2f} box {f(sup&free&bx,3):.2f} front {f(free&(s[:,5]==1),3):.2f} clean {f(free&(s[:,5]==1),6):.2f} allclean {f(sup&free,6):.2f} fallen {f(fal,3):.2f} stand {f(s[:,0]==2,3):.2f} "
                      f"t_up {np.nanmedian(s[sup&free,4])*.02 if (sup&free).any() else 0:.2f} assist {env.assist:.0f} std {float(logstd.exp().mean()):.2f} kl {kl:.3f} lr {lr:.1e} s/it {ts1-ts:.1f}+{time.time()-ts1:.1f}\n")
            env.stats = env.stats[-2000:]
        last_one = samples - begin >= A.msteps * 1e6 or time.time() - t0 >= A.minutes * 60
        if last_one or time.time() - lastsave > 120:
            lastsave = time.time(); k = dict(pi=pi.state_dict(), vf=vf.state_dict(), no=no.__dict__, nv=nv.__dict__, logstd=logstd.detach().clone(), samples=samples, assist=env.assist, cfg=c, minutes=(time.time() - t0) / 60)
            torch.save(k, f"{A.out}/last.tmp"); os.replace(f"{A.out}/last.tmp", f"{A.out}/last.pt")
            if it % 5 == 0 or True: torch.save(k, f"{A.out}/ck_{int((time.time()-t0)//600):03d}.pt")
    torch.save(k, f"{A.out}/final.pt")


if __name__ == "__main__": main()
