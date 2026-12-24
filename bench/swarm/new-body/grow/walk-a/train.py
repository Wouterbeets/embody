"""PPO on CPU with random mirroring.  python train.py --name run1 [--n 1024 --T 24 --minutes 60 --init ckpt.pt]"""
import argparse, json, os, time
import numpy as np, torch, torch.nn as nn
import env as E, gait as G
P = argparse.ArgumentParser()
for k, v in dict(name="x", n=1024, T=24, minutes=10.0, init="", seed=0, epochs=5, mb=4, lr=1e-3, ent=.004, std=.5, kl=.012, gamma=.99, lam=.95, level=.4, fmax=50.0, fcap=500.0, ext=0.0, hid="256,128,128", W="", lrmax=3e-3, std_end=0.0, mirror=1).items(): P.add_argument("--" + k, type=type(v), default=v)
A = P.parse_args(); torch.manual_seed(A.seed); torch.set_num_threads(4)
os.makedirs("runs", exist_ok=True); base = f"runs/{A.name}"
if A.W: E.W.update(json.loads(A.W))


def net(i, o, hid, g):
    L, s = [], [i, *hid]
    for a, b in zip(s, s[1:]): l = nn.Linear(a, b); nn.init.orthogonal_(l.weight, 2 ** .5); nn.init.zeros_(l.bias); L += [l, nn.ELU()]
    l = nn.Linear(s[-1], o); nn.init.orthogonal_(l.weight, g); nn.init.zeros_(l.bias); return nn.Sequential(*L, l)


class Norm:
    def __init__(s, n): s.m, s.v, s.c = torch.zeros(n), torch.ones(n), 1e-4
    def add(s, x):
        m, v, c = x.mean(0), x.var(0), len(x); d = m - s.m; t = s.c + c
        s.m, s.v, s.c = s.m + d * c / t, (s.v * s.c + v * c + d * d * s.c * c / t) / t, min(t, 2e7)
    def __call__(s, x): return ((x - s.m) / (s.v.sqrt() + .01)).clamp(-8, 8)


hid = [int(x) for x in A.hid.split(",")]; NP = len(E.PRIV_P)
pi_raw, vf, logstd = net(G.NO, G.NA, hid, .01), net(NP, 1, [256, 256, 128], 1.0), nn.Parameter(torch.full((G.NA,), float(np.log(A.std))))
no, npv = Norm(G.NO), Norm(NP); state = dict(samples=0, minutes=0.0)
env = E.Env(A.n, seed=A.seed); env.level, env.fmax, env.ext_frac = A.level, A.fmax, A.ext
if A.init:
    c = torch.load(A.init, weights_only=False); pi_raw.load_state_dict(c["pi"]); vf.load_state_dict(c["vf"]); logstd.data[:] = c["logstd"]; no.__dict__.update(c["no"]); npv.__dict__.update(c["npv"]); state = c["state"]
    env.level, env.fmax = max(A.level, c["cur"][0]), min(A.fcap, max(A.fmax, c["cur"][1]))
params = [*pi_raw.parameters(), logstd, *vf.parameters()]; opt = torch.optim.Adam(params, A.lr); lr = A.lr
MP, MS, VP, VS, AP, AS = (torch.as_tensor(x) for x in (G.OBS_P, G.OBS_S.astype(np.float32), E.PRIV_P, E.PRIV_S.astype(np.float32), G.JP, G.JS.astype(np.float32)))
mir = lambda x, p, s: x[:, p] * s


def pi(o):
    """Exactly symmetric: the mean of the net's answer and the mirror of its answer to the mirrored robot."""
    y = pi_raw(torch.cat([no(o), no(mir(o, MP, MS))])); k = len(o); return (y[:k] + mir(y[k:], AP, AS)) / 2


def save(path):
    torch.save(dict(pi=pi_raw.state_dict(), vf=vf.state_dict(), logstd=logstd.data, no=no.__dict__, npv=npv.__dict__, state=state, cur=(env.level, env.fmax), args=vars(A), W=E.W), path)
    w = {}
    for k, l in enumerate(x for x in pi_raw if isinstance(x, nn.Linear)): w[f"w{k}"], w[f"b{k}"] = l.weight.detach().numpy(), l.bias.detach().numpy()
    np.savez(path.replace(".pt", ".npz"), mean=no.m.numpy(), std=no.v.sqrt().numpy() + .01, **w)


log = open(base + ".log", "a"); t0 = time.time(); it = 0; m0 = state["minutes"]; saved = m0
o, p = env.obs(); o, p = torch.from_numpy(o), torch.from_numpy(p); no.add(o); npv.add(p)
n, T = A.n, A.T
while time.time() - t0 < A.minutes * 60:
    cap = float(np.log(A.std + (A.std_end - A.std) * min(1, (time.time() - t0) / 60 / (.7 * A.minutes)))) if A.std_end else 0.0
    ts = time.time(); O, V, U, LP, R, D, L, MU = [], [], [], [], [], [], [], []; errs = []; falls = 0
    std = logstd.detach().exp()
    with torch.no_grad():
        for t in range(T):
            mu = pi(o); a = mu + std * torch.randn_like(mu); v = vf(npv(p))[:, 0]
            r, fell, late = env.step(a.numpy()); r = torch.from_numpy(r) + A.gamma * v * torch.from_numpy(late)
            O.append(o); V.append(p); U.append(a); MU.append(mu); R.append(r); D.append(torch.from_numpy(fell | late)); L.append(v)
            errs.append([x.mean() for x in env.err]); falls += fell.sum()
            o, p = env.obs(); o, p = torch.from_numpy(o), torch.from_numpy(p)
        last = vf(npv(p))[:, 0]; adv = []; g = 0
        for t in reversed(range(T)):
            nv = last if t == T - 1 else L[t + 1]; nd = (~D[t]).float()
            g = R[t] + A.gamma * nv * nd - L[t] + A.gamma * A.lam * nd * g; adv.append(g)
        adv = torch.stack(adv[::-1]).flatten(); val = torch.stack(L).flatten(); ret = adv + val
        O, V, U, MU = (torch.cat(x) for x in (O, V, U, MU))
        adv = ((adv - adv.mean()) / (adv.std() + 1e-6)).clamp(-6, 6)
        xv, xv2 = npv(V), npv(mir(V, VP, VS))
        lp0 = -(((U - MU) / std) ** 2).sum(1) / 2 - std.log().sum()
    ts2 = time.time(); N = n * T; B = N // A.mb; kls = []
    for e in range(A.epochs):
        perm = torch.randperm(N)
        flip = torch.rand(N) < .5
        for k in range(A.mb):
            i = perm[k * B:(k + 1) * B]
            bo, bv, bu, bm = O[i], torch.where(flip[i][:, None], xv2[i], xv[i]), U[i], MU[i]
            s = logstd.exp(); mu = pi(bo); lp = -(((bu - mu) / s) ** 2).sum(1) / 2 - logstd.sum(); ratio = (lp - lp0[i]).clamp(-10, 10).exp(); ad = adv[i]
            loss = -torch.minimum(ratio * ad, ratio.clamp(.8, 1.2) * ad).mean() + ((vf(bv)[:, 0] - ret[i]) ** 2).mean() - A.ent * logstd.sum()
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(params, 1.0); opt.step(); logstd.data.clamp_(-3, cap)
            with torch.no_grad(): kl = (logstd - std.log() + (std ** 2 + (mu - bm) ** 2) / (2 * logstd.exp() ** 2) - .5).sum(1).mean().item()
            kls.append(kl)
            if kl > 2 * A.kl: lr = max(lr / 1.3, 1e-5)
            elif kl < A.kl / 2: lr = min(lr * 1.3, A.lrmax)
            for gr in opt.param_groups: gr["lr"] = lr
    no.add(O); npv.add(V)
    it += 1; state["samples"] += N; state["minutes"] = m0 + (time.time() - t0) / 60
    er = np.mean(errs, 0); fpm = falls / (N * G.DT / 60)   # falls per robot-minute
    fp = locals().get("fp", fpm) * .9 + .1 * fpm; es = locals().get("es", er) * .9 + .1 * er
    if fp < 5.0 and es[0] < .16: env.level = min(1.0, env.level + .01)
    if fp < 3.5: env.fmax = min(A.fcap, env.fmax + 4)
    elif fp > 6: env.fmax = max(50, env.fmax - 2)
    if it % 10 == 0:
        c = max(1, env.cnt); d = dict(clock=time.strftime("%H:%M:%S"), it=it, M=round(state["samples"] / 1e6, 2), min=round(state["minutes"], 1), rew=round(float(torch.stack(R).mean()) / G.DT, 3), falls_min=round(float(fp), 2), ev=round(float(es[0]), 3), ew=round(float(es[1]), 3),
                 level=round(env.level, 2), fmax=env.fmax, std=round(float(std.mean()), 3), lr=round(lr, 5), kl=round(float(np.mean(kls)), 4), sim_s=round(ts2 - ts, 2), fit_s=round(time.time() - ts2, 2), terms={k: round(float(v) / c, 3) for k, v in env.sums.items()})
        env.sums = {k: 0.0 for k in env.sums}; env.cnt = 0
        log.write(json.dumps(d) + "\n"); log.flush(); save(base + ".pt")
        if state["minutes"] - saved > 10: saved = state["minutes"]; save(f"{base}_{int(saved)}m.pt")
save(base + ".pt")
