"""Off-policy walking trainer for a small CPU: soft actor-critic with averaged distributional critics (after FastSAC, arXiv 2512.01996).

    python train.py --out runs/a --minutes 120 [--init runs/a/last.pt] [--entropy 0] [--smooth .05]
"""
import argparse, json, os, time
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE"); os.environ.setdefault("GOMP_SPINCOUNT", "2000")
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from env import AP, AS, Env, N_ACT, N_OBS, N_PRIV, OP, OS, PP, PS

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--minutes", type=float, default=60); ap.add_argument("--init")
ap.add_argument("--n", type=int, default=1024); ap.add_argument("--batch", type=int, default=4096); ap.add_argument("--updates", type=int, default=2)
ap.add_argument("--entropy", type=float, default=0.); ap.add_argument("--smooth", type=float, default=.05); ap.add_argument("--fmax", type=float, default=800)
ap.add_argument("--gamma", type=float, default=.98); ap.add_argument("--lr", type=float, default=3e-4); ap.add_argument("--buffer", type=int, default=1500)
ap.add_argument("--tau", type=float, default=.05); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--rscale", type=float, default=.06)
ap.add_argument("--level", type=float)
if __name__ == "__main__":
    A = ap.parse_args()
ATOMS, VMIN, VMAX = 101, -4., 20.


def mlp(i, hs, o):
    l = []
    for h in hs: l += [nn.Linear(i, h), nn.LayerNorm(h), nn.SiLU()]; i = h
    return nn.Sequential(*l, nn.Linear(i, o))


class Norm(nn.Module):
    def __init__(self, n):
        super().__init__()
        for k, v in (("mean", torch.zeros(n)), ("var", torch.ones(n)), ("count", torch.tensor(1e-2))): self.register_buffer(k, v)

    def update(self, x):
        m, v, n = x.mean(0), x.var(0, unbiased=False), min(len(x), 1e9)
        d, tot = m - self.mean, self.count + n
        self.var = (self.var * self.count + v * n + d ** 2 * self.count * n / tot) / tot
        self.mean = self.mean + d * n / tot; self.count = torch.clamp(tot, max=2e7)

    def forward(self, x): return ((x - self.mean) / (self.var.sqrt() + 1e-2)).clamp(-8, 8)


class Actor(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm, self.net = Norm(N_OBS), mlp(N_OBS, (512, 256, 128), 2 * N_ACT)
        with torch.no_grad(): self.net[-1].weight.mul_(.01); self.net[-1].bias.zero_()

    def forward(self, o):
        with torch.autocast("cpu", torch.bfloat16): h = self.net(self.norm(o))
        m, s = h.float().chunk(2, -1)
        return m, -5 + 2.5 * (torch.tanh(s) + 1)             # std from 0.007 to 1

    def sample(self, o):
        m, ls = self(o); e = torch.randn_like(m); u = m + ls.exp() * e
        lp = (-.5 * e ** 2 - ls - .9189 - 2 * (np.log(2) - u - F.softplus(-2 * u))).sum(-1)
        return torch.tanh(u), lp


class Critic(nn.Module):
    def __init__(self):
        super().__init__()
        self.q = nn.ModuleList(mlp(N_PRIV + N_ACT, (512, 256, 128), ATOMS) for _ in range(2))

    def forward(self, p, a):
        x = torch.cat([p, a], -1)
        with torch.autocast("cpu", torch.bfloat16): return [q(x) for q in self.q]


def main():
    torch.set_num_threads(4); torch.manual_seed(A.seed); os.makedirs(A.out, exist_ok=True)
    env = Env(A.n, seed=A.seed, smooth=A.smooth, fmax=A.fmax)
    if A.level: env.level[:] = A.level
    actor, critic, target, pn = Actor(), Critic(), Critic(), Norm(N_PRIV)
    log_alpha = torch.tensor(np.log(.001), dtype=torch.float32, requires_grad=True); samples0 = 0; min0 = 0.
    opt = lambda ps, lr=A.lr: torch.optim.Adam(ps, lr=lr, betas=(.9, .95), weight_decay=0, foreach=True)
    oa, oc, ol = opt(actor.net.parameters()), opt(critic.parameters()), opt([log_alpha])
    if A.init:
        c = torch.load(A.init, weights_only=True); actor.load_state_dict(c["actor"]); critic.load_state_dict(c["critic"]); pn.load_state_dict(c["pn"])
        log_alpha.data.fill_(c["log_alpha"]); samples0, min0 = c["samples"], c["minutes"]
        if not A.level: env.level[:] = c["level"]
        for o, k in ((oa, "oa"), (oc, "oc")):
            o.load_state_dict(c[k])
            for g in o.param_groups: g["lr"] = A.lr
    target.load_state_dict(critic.state_dict())
    slow = Actor(); slow.load_state_dict(actor.state_dict())  # average of the last few minutes of actors; this one is shipped
    z = torch.linspace(VMIN, VMAX, ATOMS); dz = z[1] - z[0]
    T, n = A.buffer, A.n; cap = T * n
    B = {k: torch.zeros((cap, d)) for k, d in (("o", N_OBS), ("p", N_PRIV), ("a", N_ACT), ("o2", N_OBS), ("p2", N_PRIV))}
    R, D = torch.zeros(cap), torch.zeros(cap)
    OPt, PPt, APt = (torch.as_tensor(x.copy()) for x in (OP, PP, AP)); OSt, PSt, ASt = (torch.as_tensor(x) for x in (OS, PS, AS))
    mo, mp, ma = (lambda x: x[:, OPt] * OSt), (lambda x: x[:, PPt] * PSt), (lambda x: x[:, APt] * ASt)
    both = lambda x, m: torch.cat([x, m(x)])
    t0 = last = time.time(); it = 0; L = {}; tp = tl = 0.
    log = open(f"{A.out}/log.jsonl", "a"); log.write(json.dumps({"args": vars(A)}) + "\n")
    idx = torch.arange(n)
    while time.time() - t0 < A.minutes * 60 and not os.path.exists(f"{A.out}/stop"):
        t1 = time.time()
        o, p = torch.from_numpy(env.o), torch.from_numpy(env.p)
        actor.norm.update(both(o, mo)); pn.update(both(p, mp))
        with torch.no_grad(): a = actor.sample(o)[0]
        o2, p2, r, fell, _ = env.step(a.numpy())
        s = (it % T) * n
        for k, x in (("o", o), ("p", p), ("a", a), ("o2", torch.from_numpy(o2)), ("p2", torch.from_numpy(p2))): B[k][s:s + n] = x
        R[s:s + n] = torch.from_numpy(r) * A.rscale; D[s:s + n] = torch.from_numpy(fell.astype(np.float32))
        it += 1; t2 = time.time(); tp += t2 - t1
        if it < (100 if A.init else 20): continue
        for u in range(A.updates):
            j = torch.randint(min(it, T) * n, (A.batch // 2,))
            bo, bp, ba, bo2, bp2 = (both(B[k][j], m) for k, m in (("o", mo), ("p", mp), ("a", ma), ("o2", mo), ("p2", mp)))
            br, bd = R[j].repeat(2), D[j].repeat(2); bp, bp2 = pn(bp), pn(bp2); alpha = log_alpha.exp().detach()
            with torch.no_grad():
                a2, lp2 = actor.sample(bo2)
                prob = sum(F.softmax(q.float(), -1) for q in target(bp2, a2)) / 2
                tz = (br[:, None] + A.gamma * (1 - bd[:, None]) * (z - alpha * lp2[:, None])).clamp(VMIN, VMAX)
                b = (tz - VMIN) / dz; lo = b.floor().clamp(max=ATOMS - 2); w = b - lo; lo = lo.long()
                proj = torch.zeros_like(prob).scatter_add_(1, lo, prob * (1 - w)).scatter_add_(1, lo + 1, prob * w)
            lc = sum(-(proj * F.log_softmax(q.float(), -1)).sum(-1).mean() for q in critic(bp, ba))
            oc.zero_grad(); lc.backward(); nn.utils.clip_grad_norm_(critic.parameters(), 10.); oc.step()
            with torch.no_grad(): torch._foreach_lerp_(list(target.parameters()), list(critic.parameters()), A.tau)
            if (it * A.updates + u) % 2 == 0:
                for x in critic.parameters(): x.requires_grad_(False)
                h = slice(None) if A.batch <= 4096 else slice(None, None, 2)
                an, lp = actor.sample(bo[h]); q = sum((F.softmax(q.float(), -1) * z).sum(-1) for q in critic(bp[h], an)) / 2
                la = (alpha * lp - q).mean()
                oa.zero_grad(); la.backward(); nn.utils.clip_grad_norm_(actor.net.parameters(), 10.); oa.step()
                with torch.no_grad(): torch._foreach_lerp_(list(slow.net.parameters()), list(actor.net.parameters()), .001)
                for x in critic.parameters(): x.requires_grad_(True)
                ll = -(log_alpha.exp() * (lp.detach().mean() + A.entropy)); ol.zero_grad(); ll.backward(); ol.step()
                L = {"q": q.mean().item(), "lc": lc.item() / 2, "ent": -lp.mean().item(), "alpha": alpha.item()}
        tl += time.time() - t2
        if time.time() - last > 60:
            last = time.time(); mins = min0 + (last - t0) / 60
            row = {"min": round(mins, 1), "samples_M": round((samples0 + it * n) / 1e6, 2), "sim_s": round(tp / it, 3), "learn_s": round(tl / it, 3)}
            row.update({k: round(float(v), 4) for k, v in (*L.items(), *env.stats.items())}); log.write(json.dumps(row) + "\n"); log.flush()
            c = {"actor": actor.state_dict(), "critic": critic.state_dict(), "pn": pn.state_dict(), "log_alpha": log_alpha.item(), "samples": samples0 + it * n,
                 "minutes": mins, "level": env.level.mean().item(), "oa": oa.state_dict(), "oc": oc.state_dict()}
            slow.norm.load_state_dict(actor.norm.state_dict()); c["slow"] = slow.state_dict()
            torch.save(c, f"{A.out}/tmp.pt"); os.replace(f"{A.out}/tmp.pt", f"{A.out}/last.pt")
            if int(mins) % 10 == 0: torch.save({"actor": slow.state_dict()}, f"{A.out}/actor_{int(mins):04d}.pt")


if __name__ == "__main__": main()
