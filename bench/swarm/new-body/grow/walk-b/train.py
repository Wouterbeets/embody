"""PPO on corrections to the stepper. python train.py OUT --minutes M [--init ckpt] [--n 1024]"""
import argparse, json, os, time
import numpy as np, torch, torch.nn as nn
from env import *

ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--minutes", type=float, default=60); ap.add_argument("--init"); ap.add_argument("--n", type=int, default=1024)
ap.add_argument("--steps", type=int, default=24); ap.add_argument("--par", default="tuned.json"); ap.add_argument("--lr", type=float, default=5e-4); ap.add_argument("--std", type=float, default=.35)
ap.add_argument("--ent", type=float, default=.002); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--push", type=float, default=1.0); ap.add_argument("--slack", type=float, default=0); ap.add_argument("--kl", type=float, default=.012)


def net(i, o, h=(256, 256, 128)):
    L = []
    for a in h: L += [nn.Linear(i, a), nn.ELU()]; i = a
    return nn.Sequential(*L, nn.Linear(i, o))


def widen(c, D, DP):
    """Give an older checkpoint the inputs added at the end of the observation, with zero weight."""
    old = len(c["nm"][0]); k = D - old
    if not k: return
    w = c["pi"]["0.weight"]; c["pi"]["0.weight"] = torch.cat([w, torch.zeros(len(w), k)], 1)
    w = c["vf"]["0.weight"]; c["vf"]["0.weight"] = torch.cat([w[:, :old], torch.zeros(len(w), k), w[:, old:]], 1)
    c["nm"] = (np.r_[c["nm"][0], np.zeros(k)], np.r_[c["nm"][1], np.ones(k)], c["nm"][2])


class Norm:
    def __init__(s, d): s.m, s.v, s.k = np.zeros(d), np.ones(d), 1e-4
    def add(s, x):
        m, v, k = x.mean(0), x.var(0), len(x); t = s.k + k; dl = m - s.m
        s.v = (s.v * s.k + v * k + dl ** 2 * s.k * k / t) / t; s.m = s.m + dl * k / t; s.k = min(t, 3e7)
    def __call__(s, x): return np.clip((x - s.m) / np.sqrt(s.v + 1e-4), -8, 8).astype(np.float32)


if __name__ == "__main__":
    a = ap.parse_args(); torch.manual_seed(a.seed); torch.set_num_threads(4); os.makedirs(a.out, exist_ok=True)
    par = json.load(open(a.par)); par = par[1] if isinstance(par, list) else par
    env = Env(a.n, seed=a.seed, **par); obs = env.obs(); D, DP = obs.shape[1], env.priv.shape[1]
    pi, vf = net(D, NA), net(D + DP, 1); logstd = nn.Parameter(torch.full((NA,), float(np.log(a.std))))
    with torch.no_grad(): pi[-1].weight *= .01; pi[-1].bias *= 0
    nm, np_ = Norm(D), Norm(DP); samples = 0; prior = 0.0
    if a.init:
        c = torch.load(a.init, weights_only=False); widen(c, D, DP); pi.load_state_dict(c["pi"]); vf.load_state_dict(c["vf"]); logstd.data = c["logstd"].clamp(max=float(np.log(a.std))); nm, np_ = Norm(D), Norm(DP)
        nm.m, nm.v, nm.k = c["nm"]; np_.m, np_.v, np_.k = c["np"]; samples, prior = c["samples"], c["minutes"]; env.s.slack = a.slack or max(1.0, c.get("slack", 4.0))
        env.push_max[:] = a.push * c["push_max"][np.arange(a.n) % len(c["push_max"])]
    else: nm.add(obs); np_.add(env.priv)
    params = [*pi.parameters(), *vf.parameters(), logstd]; opt = torch.optim.Adam(params, lr=a.lr, eps=1e-5); lr = a.lr
    gam, lam = .99, .95; T, n = a.steps, a.n; t0 = time.time(); it = 0; log = open(a.out + "/log.jsonl", "a"); acc = {}; falls = 0; saved = 0
    def save(name):
        torch.save(dict(pi=pi.state_dict(), vf=vf.state_dict(), logstd=logstd.data, nm=(nm.m, nm.v, nm.k), np=(np_.m, np_.v, np_.k), par=par, samples=samples, minutes=prior + (time.time() - t0) / 60, push_max=env.push_max, slack=env.s.slack, args=vars(a)), a.out + "/tmp"); os.replace(a.out + "/tmp", f"{a.out}/{name}.pt")
    while (time.time() - t0) / 60 < a.minutes:
        O = np.empty((T, n, D), np.float32); Pv = np.empty((T, n, DP), np.float32); A = torch.empty(T, n, NA); LP = torch.empty(T, n); V = torch.empty(T + 1, n); Rw = np.empty((T, n), np.float32); Dn = np.empty((T, n), np.float32); tr = 0; std = logstd.exp().detach()
        raw, rawp = [], []; errs = []
        with torch.no_grad():
            for t in range(T):
                raw.append(obs); rawp.append(env.priv)
                O[t], Pv[t] = nm(obs), np_(env.priv); o = torch.from_numpy(O[t]); mu = pi(o); act = mu + std * torch.randn_like(mu)
                A[t] = act; LP[t] = (-.5 * ((act - mu) / std) ** 2 - std.log()).sum(1); V[t] = vf(torch.cat([o, torch.from_numpy(Pv[t])], 1))[:, 0]
                r, fell, to = env.step(act.numpy())
                if to.any(): r = r + gam * V[t].numpy() * to            # a time limit is not a failure
                Rw[t], Dn[t] = r, fell | to; falls += fell.sum(); errs.append(np.abs(env.cmdf[~fell]).mean(0))
                for k, v in env.rew.items(): acc[k] = acc.get(k, 0) + float(v.mean())
                env.reset(np.flatnonzero(fell | to)); obs = env.obs()
            V[T] = vf(torch.cat([torch.from_numpy(nm(obs)), torch.from_numpy(np_(env.priv))], 1))[:, 0]
        samples += T * n; nm_old = nm
        adv = torch.empty(T, n); g = torch.zeros(n); R = torch.from_numpy(Rw); N = 1 - torch.from_numpy(Dn)
        for t in reversed(range(T)): g = R[t] + gam * N[t] * V[t + 1] - V[t] + gam * lam * N[t] * g; adv[t] = g
        ret = (adv + V[:T]).reshape(-1); adv = adv.reshape(-1); adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        fo, fp, fa, fl, fv = torch.from_numpy(O.reshape(-1, D)), torch.from_numpy(Pv.reshape(-1, DP)), A.reshape(-1, NA), LP.reshape(-1), V[:T].reshape(-1)
        B = T * n; mb = B // 4; kls = []
        for ep in range(5):
            idx = torch.randperm(B)
            for k in range(4):
                j = idx[k * mb:(k + 1) * mb]; o = fo[j]; mu = pi(o); sd = logstd.exp(); lp = (-.5 * ((fa[j] - mu) / sd) ** 2 - logstd).sum(1)
                lr_ = lp - fl[j]; ra = lr_.exp(); v = vf(torch.cat([o, fp[j]], 1))[:, 0]
                vc = fv[j] + (v - fv[j]).clamp(-.3, .3)
                loss = -torch.min(ra * adv[j], ra.clamp(.8, 1.2) * adv[j]).mean() + .5 * torch.max((v - ret[j]) ** 2, (vc - ret[j]) ** 2).mean() - a.ent * logstd.sum()
                opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(params, 1.0); opt.step()
                with torch.no_grad(): logstd.clamp_(np.log(.08), np.log(.8)); kls.append(float((ra - 1 - lr_).mean()))
            kl = np.mean(kls[-4:])
            if kl > 2.0 * a.kl: break
        lr = float(np.clip(lr * (1 / 1.3 if kl > 1.5 * a.kl else 1.3 if kl < a.kl / 1.5 else 1), 3e-5, 1.5e-3))
        for gq in opt.param_groups: gq["lr"] = lr
        nm.add(np.concatenate(raw)); np_.add(np.concatenate(rawp)); it += 1
        env.s.slack = float(np.clip(env.s.slack * (.985 if env.s.placed[env.s.has].mean() > .3 else 1.01), 1, 5))
        if it % 20 == 0:
            m = (time.time() - t0) / 60; e = np.mean(errs, 0)
            d = dict(min=round(prior + m, 1), M=round(samples / 1e6, 2), falls_per_min=round(falls / (20 * T * n * .02 / 60), 2), err=e.round(3).tolist(), push=round(float(env.push_max.mean())), push90=round(float(np.quantile(env.push_max, .9))), std=round(float(std.mean()), 3), lr=round(lr, 6), kl=round(float(kl), 4), r={k: round(v / 20 / T, 3) for k, v in acc.items()})
            d["slack"] = round(env.s.slack, 2); d["placed"] = round(float(env.s.placed[env.s.has].mean()), 3); d["land_cm"] = round(100 * float(np.median(np.hypot(*env.s.land[env.s.tries > 0].T[:2]))) if (env.s.tries > 0).any() else -1, 2)
            print(json.dumps(d), flush=True); log.write(json.dumps(d) + "\n"); log.flush(); acc = {}; falls = 0; save("last")
            if m - saved > 15: saved = m; save("m%04d" % (prior + m))
    save("last")
