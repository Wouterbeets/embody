"""PPO for a few CPU cores: one physics process per core, one small network, resumable.

    python kit/ppo.py events/run/event.py --out runs/run1 --hours 2 [--init other/policy.pt] [--set KEY=VALUE ...]
"""
import argparse
import importlib.util
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))


def load(path, overrides=()):
    """path/to/event.py, or path/to/event.py:ClassName when one file holds several events."""
    path, _, name = str(path).partition(":")
    spec = importlib.util.spec_from_file_location("event_" + Path(path).parent.name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).resolve().parent))
    spec.loader.exec_module(mod)
    cls = getattr(mod, name) if name else mod.Train if hasattr(mod, "Train") else mod.Body
    for kv in overrides:
        k, v = kv.split("=", 1)
        setattr(cls, k, json.loads(v))
    return cls


def shared(shape, dtype=np.float32):
    raw = mp.RawArray("b", int(np.prod(shape)) * np.dtype(dtype).itemsize)
    return np.frombuffer(raw, dtype).reshape(shape)


def worker(path, overrides, lo, hi, seed, buf, weights, pipe):
    """Rolls out whole batches with its own copy of the network, so the cores only meet once per iteration."""
    ev = load(path, overrides)(hi - lo, seed)
    obs, act, logp, rew, done, cut, last = (b[:, lo:hi] for b in buf)
    ep_r, ep_o, T = np.zeros(ev.k), np.zeros(ev.k), len(act)
    ev.t[:] = ev.rng.integers(0, ev.HORIZON // 2, ev.k)        # spread the resets out
    o = ev.obs()
    pipe.send(None)
    while True:
        ev.progress = pipe.recv()
        pi, sd, log = Policy.of([w.copy() for w in weights[:-1]]), np.exp(weights[-1]), []
        for t in range(T):
            obs[t] = o
            eps = ev.rng.standard_normal(act[t].shape, np.float32)
            act[t] = pi(o) + sd * eps
            logp[t] = (-0.5 * eps ** 2 - weights[-1]).sum(1)
            ev.step(act[t])
            r, dead, info = ev.reward()
            late = ev.t >= ev.HORIZON
            ep_r += r
            ep_o += info.pop("official", 0)
            rew[t], done[t], cut[t] = r, dead, late & ~dead
            o = ev.obs()
            over = np.flatnonzero(dead | late)
            if len(over):
                last[t] = o
            for i in over:
                log.append({"ret": float(ep_r[i]), "official": float(ep_o[i]), "len": int(ev.t[i]),
                            **{k: float(v[i]) for k, v in info.items()}})
                ep_r[i] = ep_o[i] = 0
                ev.reset(i)
            if len(over):
                o = ev.obs()
        obs[T] = o
        pipe.send(log)


def main():
    import torch
    from torch import nn
    ap = argparse.ArgumentParser()
    ap.add_argument("event"); ap.add_argument("--out", required=True)
    ap.add_argument("--init"); ap.add_argument("--hours", type=float, default=1); ap.add_argument("--cores", type=int, default=os.cpu_count())
    ap.add_argument("--envs", type=int, default=256); ap.add_argument("--steps", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=5); ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--kl", type=float, default=0.012); ap.add_argument("--ent", type=float, default=0.002)
    ap.add_argument("--gamma", type=float, default=0.985); ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--std", type=float, default=0.5); ap.add_argument("--warm", type=int, default=0, help="first iterations train the critic only"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--lrmin", type=float, default=3e-5); ap.add_argument("--set", nargs="*", default=[])
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    torch.set_num_threads(a.cores)
    probe = load(a.event, a.set)(1, 0)
    no, na, E = probe.nobs, probe.nact, a.envs
    T, sizes, frozen = a.steps, (no, *getattr(probe, "HIDDEN", (256, 256, 128)), na), getattr(probe, "FREEZE_NORM", False)
    buf = [shared((T + 1, E, no)), shared((T, E, na)), *(shared((T, E)) for _ in range(4)), shared((T, E, no))]
    weights = [shared((no,)), shared((no,))] + [shared(s) for i, o in zip(sizes, sizes[1:]) for s in ((o, i), (o,))] + [shared((na,))]
    pipes, edges = [], np.linspace(0, E, a.cores + 1).astype(int)
    for c in range(a.cores):
        here, there = mp.Pipe()
        mp.Process(target=worker, args=(a.event, a.set, edges[c], edges[c + 1], a.seed * 1000 + c + 1, buf, weights, there), daemon=True).start()
        pipes.append(here)
    [p.recv() for p in pipes]

    def net(out, gain, hidden=sizes[1:-1]):
        layers, n = [], no
        for h in hidden:
            layers += [nn.Linear(n, h), nn.ELU()]; n = h
        layers.append(nn.Linear(n, out))
        layers[-1].weight.data.mul_(gain); layers[-1].bias.data.zero_()
        return nn.Sequential(*layers)

    class AC(nn.Module):
        def __init__(self):
            super().__init__()
            self.pi, self.vf = net(na, 0.05), net(1, 1.0, getattr(probe, "CRITIC", sizes[1:-1]))
            self.logstd = nn.Parameter(torch.full((na,), float(np.log(a.std))))
            for n, v in (("mean", torch.zeros(no)), ("var", torch.ones(no)), ("count", torch.tensor(1e-4)),
                         ("rvar", torch.tensor(1.0)), ("steps", torch.tensor(0.0))):
                self.register_buffer(n, v)

        def norm(self, o):
            return ((o - self.mean) / (self.var + 1e-6).sqrt()).clamp(-8, 8)

    ac, lr = AC(), a.lr
    if a.init:
        old, new = warm(a.init, torch), ac.state_dict()
        for k, v in old.items():                     # inputs may have been appended since: old inputs keep their weights
            if new[k].shape == v.shape:
                new[k] = v
            elif v.dim() == 2 and k.endswith("0.weight"):
                new[k].zero_(); new[k][:, :v.shape[1]] = v
            elif v.dim() == 1:
                new[k][:len(v)] = v
        new["steps"] = torch.tensor(0.0)
        ac.load_state_dict(new)
        if a.std != 0.5:
            ac.logstd.data.fill_(float(np.log(a.std)))
    # after --warm the policy moves slowly; the critic keeps its own, faster rate so that it can follow
    actor = [*ac.pi.parameters(), ac.logstd] if a.warm else list(ac.parameters())
    opt, critic = torch.optim.Adam(actor, lr), torch.optim.Adam(ac.vf.parameters(), 5e-4)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log, T, best, t0, it = (out / "train.jsonl").open("a"), T, -1e9, time.time(), 0
    recent = []
    whole, A, L, R, D, C, last = (torch.from_numpy(b) for b in buf)
    O = whole[:T]
    lin = [l for l in ac.pi if hasattr(l, "weight")]
    while time.time() - t0 < a.hours * 3600:
        progress = float((time.time() - t0) / (a.hours * 3600))
        t1 = time.time()
        with torch.no_grad():
            for w, p in zip(weights, [ac.mean, (ac.var + 1e-6).sqrt(), *(x for l in lin for x in (l.weight, l.bias)), ac.logstd]):
                w[:] = p.numpy()
            [p.send(progress) for p in pipes]
            for p in pipes:
                recent += p.recv()
            V = ac.vf(ac.norm(whole.reshape(-1, no)))[:, 0].reshape(T + 1, E)
            V, vn = V[:T], V[T]
            Vlast, late = torch.zeros(T, E), C > 0
            if late.any():
                Vlast[late] = ac.vf(ac.norm(last[late]))[:, 0]
            scale = ac.rvar.sqrt()
            adv, g = torch.zeros(T, E), torch.zeros(E)
            for t in reversed(range(T)):
                nxt = torch.where(C[t] > 0, Vlast[t], vn if t == T - 1 else V[t + 1])
                delta = R[t] / scale + a.gamma * nxt * (1 - D[t]) - V[t]
                g = delta + a.gamma * a.lam * (1 - D[t]) * (1 - C[t]) * g
                adv[t] = g
            ret = adv + V
            fo = O.reshape(-1, no)
            n = fo.shape[0]; d = fo.mean(0) - ac.mean; tot = ac.count + n
            var = (ac.var * ac.count + fo.var(0) * n + d ** 2 * ac.count * n / tot) / tot
            old_norm = (ac.mean.clone(), ac.var.clone())
        fa, fl, fadv, fret = A.reshape(-1, na), L.reshape(-1), adv.reshape(-1), ret.reshape(-1)
        fit = float(1 - (fret - V.reshape(-1)).var() / (fret.var() + 1e-8))              # how much of the returns the critic explains
        fadv = (fadv - fadv.mean()) / (fadv.std() + 1e-8)
        fn, kls = ac.norm(fo), []
        with torch.no_grad():
            mu0, ls0 = ac.pi(fn), ac.logstd.clone()
        t2 = time.time()
        if a.warm and it == a.warm:                      # the critic's idle KL drove the rate to its ceiling; hand over gently
            lr, opt = 2e-5, torch.optim.Adam(actor, 2e-5)
        for _ in range(a.epochs):
            if it >= a.warm and lr <= a.lrmin and kls and np.mean(kls[-3:]) > 2 * a.kl:
                break                                        # the rate cannot go lower: stop early instead
            for idx in torch.randperm(n).split(a.batch):
                mu, ls = ac.pi(fn[idx]), ac.logstd
                lp = (-0.5 * ((fa[idx] - mu) / ls.exp()) ** 2 - ls).sum(1)
                ratio = (lp - fl[idx]).exp()
                loss_pi = -torch.min(ratio * fadv[idx], ratio.clamp(0.8, 1.2) * fadv[idx]).mean()
                loss_v = (ac.vf(fn[idx])[:, 0] - fret[idx]).pow(2).mean()
                loss = 0.5 * loss_v if it < a.warm else loss_pi + 0.5 * loss_v - a.ent * ls.sum() + 1e-3 * mu.pow(2).mean()
                opt.zero_grad(); critic.zero_grad(); loss.backward()
                nn.utils.clip_grad_norm_(actor, 1.0)
                if it >= a.warm:
                    opt.step()
                if a.warm:
                    nn.utils.clip_grad_norm_(ac.vf.parameters(), 1.0); critic.step()
                with torch.no_grad():
                    kl = (ls - ls0 + (ls0.exp() ** 2 + (mu0[idx] - mu) ** 2) / (2 * ls.exp() ** 2) - 0.5).sum(1).mean().item()
                kls.append(kl)
                lr = 3e-4 if it < a.warm else max(lr / 1.5, a.lrmin) if kl > 2 * a.kl else min(lr * 1.5, 1e-3) if kl < a.kl / 2 else lr
                for gr in opt.param_groups:
                    gr["lr"] = lr
        ac.logstd.data.clamp_(np.log(0.05), np.log(1.0))
        if not frozen and (it < 200 or it % 5 == 0):
            ac.mean.copy_(ac.mean + d * n / tot); ac.var.copy_(var); ac.count.copy_(torch.clamp(tot, max=5e6))
        if it < 5:
            ac.rvar.copy_(torch.maximum(R.var() * 20 + 1e-6, (R.mean() / (1 - a.gamma) / 10) ** 2 if a.warm else R.new_zeros(())))
        ac.steps += n
        it += 1
        recent = recent[-100:]
        if it % 10 == 0 and recent:
            keys = recent[-1].keys()
            row = {"it": it, "min": round((time.time() - t0) / 60, 1), "Msteps": round(float(ac.steps) / 1e6, 2),
                   "sps": int(n / (time.time() - t1)), "sim": round((t2 - t1) / (time.time() - t1), 2),
                   "std": round(float(ac.logstd.exp().mean()), 3), "lr": round(lr, 6), "kl": round(float(np.mean(kls)), 4), "fit": round(fit, 2),
                   **{k: round(float(np.mean([r.get(k, 0) for r in recent])), 3) for k in keys}}
            print(json.dumps(row), flush=True); log.write(json.dumps(row) + "\n"); log.flush()
            torch.save(ac.state_dict(), out / "policy.pt")
            export(ac, out / "policy.npz")
            if row["official"] > best and len(recent) >= 50:
                best = row["official"]
                torch.save(ac.state_dict(), out / "best.pt"); export(ac, out / "best.npz")
    [p.send("stop") for p in pipes]


def warm(path, torch):
    """A saved policy.pt, or an exported policy.npz (then the value network starts fresh)."""
    if not str(path).endswith(".npz"):
        return torch.load(path)
    z = np.load(path)
    old = {k: torch.from_numpy(z[k]).float() for k in ("mean", "var")}
    old["count"] = torch.tensor(1e5)
    for i in range(sum(k[0] == "w" for k in z.files)):
        old[f"pi.{2 * i}.weight"], old[f"pi.{2 * i}.bias"] = torch.from_numpy(z[f"w{i}"]), torch.from_numpy(z[f"b{i}"])
    return old


def export(ac, path):
    lin = [l for l in ac.pi if hasattr(l, "weight")]
    np.savez(path, mean=ac.mean.numpy(), var=ac.var.numpy(),
             **{f"w{i}": l.weight.detach().numpy() for i, l in enumerate(lin)}, **{f"b{i}": l.bias.detach().numpy() for i, l in enumerate(lin)})


class Policy:
    """The trained network without torch."""

    def __init__(self, path):
        z = np.load(path)
        self.mean, self.sd = z["mean"], np.sqrt(z["var"] + 1e-6)
        self.layers = [(z[f"w{i}"].T, z[f"b{i}"]) for i in range(sum(k[0] == "w" for k in z.files))]

    @classmethod
    def of(cls, arrays):
        self = cls.__new__(cls)
        self.mean, self.sd, *rest = arrays
        self.layers = [(w.T, b) for w, b in zip(rest[::2], rest[1::2])]
        return self

    def __call__(self, obs):
        x = np.clip((obs - self.mean) / self.sd, -8, 8)
        for i, (w, b) in enumerate(self.layers):
            x = x @ w + b
            if i < len(self.layers) - 1:
                x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
        return x


if __name__ == "__main__":
    mp.set_start_method("fork")
    main()
