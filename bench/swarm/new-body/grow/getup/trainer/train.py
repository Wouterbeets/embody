"""PPO for getting up, on CPU.  python train.py --out runs/a [--init ckpt.pt] [--minutes 60] [--mix open,counter,fall,wedged,stand]

One iteration is N robots x T decisions in batch.Batch, then PPO on a network that is mirror symmetric by construction.
Everything a later reader needs (arguments, reward weights, curriculum, samples, minutes) goes into the checkpoint and log.
"""
import argparse, json, os, sys, time
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE"); os.environ.setdefault("KMP_BLOCKTIME", "0")
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kit/rig"))
from batch import Batch, train_model, SENSORS  # noqa
from common import *  # noqa
from truemodel import true_model
from selfcol import add_self_contact
from starts import HALF, PARK, KINDS  # noqa

p = argparse.ArgumentParser()
p.add_argument("--out", required=True); p.add_argument("--init"); p.add_argument("--minutes", type=float, default=60)
p.add_argument("--n", type=int, default=1024); p.add_argument("--T", type=int, default=24); p.add_argument("--seed", type=int, default=1)
p.add_argument("--mix", default="0.5,0,0,0,0.5"); p.add_argument("--assist", type=float, default=.9); p.add_argument("--starts", default="starts.npz")
p.add_argument("--gamma", type=float, default=.985); p.add_argument("--lam", type=float, default=.95); p.add_argument("--ent", type=float, default=.0005)
p.add_argument("--std", type=float, default=.5); p.add_argument("--w", default="{}")
p.add_argument("--lr", type=float, default=5e-4); p.add_argument("--kl", type=float, default=.015); p.add_argument("--selfcol", type=int, default=1); p.add_argument("--sense", type=int, default=0); p.add_argument("--iters", type=int, default=10**9); p.add_argument("--true", type=int, default=1); p.add_argument("--dt", type=float, default=.005); p.add_argument("--epochs", type=int, default=5)
p.add_argument("--len", type=float, default=3.0)
A = p.parse_args()
W = dict(height=1.0, up=.5, stand=2.0, pose=.6, still=.6, rate=-.004, dq=-.002, tau=-.05, wide=-.5, jump=-4.0, feet=.3, limit=-.5, push=0.0, sink=-20.0, flat=.8, over=.5, fast=-8.0)
W.update(json.loads(A.w))
MIX = np.array([float(x) for x in A.mix.split(",")]); MIX /= MIX.sum()
torch.manual_seed(A.seed); rng = np.random.default_rng(A.seed); torch.set_num_threads(4)
out = Path(A.out); out.mkdir(parents=True, exist_ok=True)


def models(k=16):
    """Variants of friction, mass and gains, shared out over the robots."""
    r = []
    for i in range(k):
        g = rng.uniform(.9, 1.1, 2) if i else (1, 1)
        m = (true_model if A.true else train_model)(kp=np.r_[KP, KP0[29:]] * g[0], kd=np.r_[KD, KD0[29:]] * g[1], floor_friction=rng.uniform(.6, 1.2) if i else 1.0, boxes=3, timestep=A.dt)
        for b in range(3):
            j = m.geom(f"box{b}").id
            m.geom_size[j] = HALF[b]; m.geom_rbound[j] = np.linalg.norm(HALF[b]); m.geom_aabb[j] = np.r_[0, 0, 0, HALF[b]]
        if i:
            s = rng.uniform(.93, 1.07); t = m.body("robot0_torso_link").id
            m.body_mass[1:] *= s; m.body_inertia[1:] *= s; m.body_mass[t] += rng.uniform(-1, 2)
        r.append(add_self_contact(m) if A.selfcol and not A.true else m)
    return [r[i % k] for i in range(A.n)]


class Sym(nn.Module):
    """A plain MLP whose weights are tied so that mirroring the input mirrors the output, exactly.

    Hidden units come in pairs that swap under the mirror: W = [[A, B], [B, A]]. Same cost as an untied network of that width.
    (Learning from mirrored samples instead blew up: their old probabilities are tiny once the policy is lopsided.)
    """
    H = (256, 256, 128)

    def __init__(self, op, os_, out_p=None, out_s=None, gain=1.0):
        super().__init__()
        self.ip, self.is_, self.op, self.os_ = op, os_, out_p, out_s
        par = lambda o, i, g=1.0: nn.Parameter(torch.randn(o, i) * g / i ** .5)
        self.A = nn.ParameterList([par(self.H[0] // 2, len(op))] + [par(o // 2, i) for i, o in zip(self.H, self.H[1:])])
        self.b = nn.ParameterList([nn.Parameter(torch.zeros(o // 2)) for o in self.H])
        n = 1 if out_p is None else len(out_p)
        self.G, self.c = par(n, self.H[-1] // 2, gain), nn.Parameter(torch.zeros(n))

    def layers(self):
        """Expanded (W, b) pairs of the equivalent plain network."""
        r, A = [], self.A[0]
        r.append((torch.cat([A, (A * self.is_)[:, self.inv()]]), self.b[0].repeat(2)))
        for A, b in zip(list(self.A)[1:], list(self.b)[1:]):
            h = A.shape[1] // 2
            r.append((torch.cat([A, torch.cat([A[:, h:], A[:, :h]], 1)]), b.repeat(2)))
        if self.op is None: r.append((torch.cat([self.G, self.G], 1), self.c))
        else: r.append((torch.cat([self.G, self.G[self.op] * self.os_[:, None]], 1), (self.c + self.c[self.op] * self.os_) / 2))
        return r

    def inv(self): return torch.argsort(self.ip)

    def forward(self, x):
        L = self.layers()
        for i, (W, b) in enumerate(L):
            x = nn.functional.linear(x, W, b)
            if i < len(L) - 1: x = nn.functional.elu(x)
        return x


NX = NEXT if A.sense else 0
NC = NOBS + 6 + NX   # layout: posture, critic's own six, senses; critic also sees assist level, time standing, foot offsets
COP = np.r_[OP, NOBS, NOBS + 1, NOBS + 4, NOBS + 5, NOBS + 2, NOBS + 3]; COS = np.r_[OS, 1, 1, 1, -1, 1, -1]
if A.sense: COP, COS = np.r_[COP, NOBS + 6 + EP], np.r_[COS, np.ones(NX)]
AI = np.r_[:NOBS, NOBS + 6:NC]   # what the policy sees
POP, POS = (np.r_[OP, NOBS + EP], np.r_[OS, np.ones(NX)]) if A.sense else (OP, OS)
OPt, OSt, COPt, COSt, JPt, JSt = (torch.as_tensor(x) if x.dtype.kind == "i" else torch.as_tensor(x, dtype=torch.float32) for x in (POP, POS, COP, COS, JP, JS))
pi, vf = Sym(OPt, OSt, JPt, JSt, .02), Sym(COPt, COSt)
even = lambda x: (x + x[JPt]) / 2   # left and right share a noise level
logstd = nn.Parameter(torch.full((29,), float(np.log(A.std))))
opt = torch.optim.Adam([{"params": [*pi.parameters(), logstd], "lr": A.lr}, {"params": list(vf.parameters()), "lr": 1e-3}])   # only the policy rate adapts
mean, var, count = np.zeros(NC), np.ones(NC), 1e-4
assist, samples, minutes0 = A.assist, 0, 0.0
if A.init:
    c = torch.load(A.init, weights_only=False)
    mean, var, count = c["mean"], c["var"], c["count"]
    if len(mean) < NC:   # a blind checkpoint learns to look: the new inputs start with zero weight
        assert A.sense; mean, var = np.r_[mean, np.zeros(NX)], np.r_[var, ESCALE ** 2]; count = 1e9
        for d in (c["pi"], c["vf"]): d["A.0"] = torch.cat([d["A.0"], torch.zeros(len(d["A.0"]), NX)], 1)
        for d in (c["pi"], c["vf"]): [d.pop(k) for k in list(d) if k not in pi.state_dict()]
    pi.load_state_dict(c["pi"]); vf.load_state_dict(c["vf"])
    logstd.data = c["logstd"].clone().clamp(min=float(np.log(.25))); samples, minutes0 = c["samples"], c["minutes"]
norm = lambda x, k: torch.as_tensor(np.clip((x - mean[k]) / np.sqrt(var[k] + 1e-5), -8, 8), dtype=torch.float32)
CI = np.arange(NC)

S = np.load(HERE / A.starts)["s"]; pools = [S[S[:, -1] == k] for k in range(5)]
b = Batch(A.n, threads=4, models=models())
last, t, streak, kind, helped = np.zeros((A.n, 29)), np.zeros(A.n, int), np.zeros(A.n, int), np.zeros(A.n, int), np.zeros(A.n)
upt, maxlen = np.full(A.n, -1), int(A.len * 50)
eyes, hands, wake, bias = np.zeros(A.n, bool), np.zeros(A.n, bool), np.zeros(A.n, int), np.zeros(A.n)   # which senses work this episode, first lidar frame, range error
blindspot = np.zeros((A.n, 12), bool)   # headings the lidar has not covered: a third are missed when lying down (test_around.py)
long, rose, sank = np.zeros(A.n, bool), np.zeros(A.n, bool), np.zeros(A.n, bool)   # long: watch the stand to the end of the episode
LEG = [0, 3, 6, 9]


def reset(ids):
    ks = rng.choice(6, len(ids), p=MIX)
    for i, k in zip(ids, ks):
        kind[i] = k; b.boxes[i, -9:] = PARK.ravel()
        if k < 5:
            s = pools[k][rng.integers(len(pools[k]))]
            b.set_state(i, s[:36], s[36:71]); b.boxes[i, -9:] = s[71:80]
            helped[i] = rng.random() < (.7 if A.init is None else .5 * (k in (2, 3)))   # later stages lift only the hard kinds
        else:   # part-way up: a crouch anywhere from deep to standing, leaning and moving
            c = rng.uniform(0, 1) ** 1.5; q = NOM.copy()
            q[[0, 6]] -= 1.6 * c; q[[3, 9]] += 1.7 * c; q[[4, 10]] = np.maximum(q[[4, 10]] - .4 * c, -.8)
            q = np.clip(q + rng.normal(0, .12, 29), LO, HI); tilt = rng.normal(0, .12 + .2 * c); yaw = rng.uniform(-np.pi, np.pi)
            quat = np.array([np.cos(yaw / 2) * np.cos(tilt / 2), -np.sin(yaw / 2) * np.sin(tilt / 2), np.cos(yaw / 2) * np.sin(tilt / 2), np.sin(yaw / 2) * np.cos(tilt / 2)])
            z = .74 - .42 * c + rng.uniform(0, .04)
            b.set_state(i, np.r_[0, 0, z, quat, q], np.r_[rng.normal(0, .4, 3), rng.normal(0, .6, 3), rng.normal(0, 1, 29)]); helped[i] = 0
    long[ids] = (rng.random(len(ids)) < .7) | (kind[ids] == 5); rose[ids] = sank[ids] = False
    last[ids], t[ids], streak[ids], upt[ids] = 0, 0, 0, -1
    b.sensor[ids] = 0
    blindspot[ids] = rng.random((len(ids), 12)) < rng.uniform(0, .5, (len(ids), 1))
    eyes[ids], hands[ids], wake[ids], bias[ids] = rng.random(len(ids)) < .7, rng.random(len(ids)) < .6, rng.integers(0, 2, len(ids)) * 7, rng.normal(0, .01, len(ids))


def look():
    q, v, s = b.qpos, b.qvel, b.sensor
    o = observe(q[:, 2], q[:, 3:7], v[:, :3], v[:, 3:6], (s[:, 6:8] > 5).astype(float), q[:, 7:], v[:, 6:], last)
    yaw = np.arctan2(2 * (q[:, 3] * q[:, 6] + q[:, 4] * q[:, 5]), 1 - 2 * (q[:, 5] ** 2 + q[:, 6] ** 2)); c, sn = np.cos(yaw), np.sin(yaw)
    f = []
    for k in (0, 3):
        d = np.where((np.abs(s[:, k:k + 3]).sum(1) > 0)[:, None], s[:, k:k + 2] - q[:, :2], 0)
        f += [c * d[:, 0] + sn * d[:, 1], c * d[:, 1] - sn * d[:, 0]]
    ex = []
    if A.sense:
        d = rays(q[:, :2], heading(q[:, 3:7]), b.boxes[:, -9:].reshape(-1, 3, 3), HALF)
        on = eyes & (t >= wake); feel = s[:, 14:22].reshape(-1, 2, 4).sum(2) > .5
        d = np.where(blindspot, np.inf, d)
        ex = [around(np.maximum(d + rng.normal(0, .02, d.shape) + bias[:, None], 0), on.astype(float), feel.astype(float), hands.astype(float))]
    return o, np.concatenate([o, (helped * assist)[:, None], np.minimum(streak, 50)[:, None] / 50, np.stack(f, 1), *ex], 1)


def reward(act, prev, target, bad):
    q, v, s = b.qpos, b.qvel, b.sensor
    z = q[:, 2]; up = 1 - 2 * (q[:, 4] ** 2 + q[:, 5] ** 2)
    ok = (z > .67) & (up > .93); streak[:] = np.where(ok, streak + 1, 0)
    load = s[:, 6] + s[:, 7]
    r = W["height"] * np.clip((z - .08) / .62, 0, 1) + W["up"] * (up + 1) / 2 + W["stand"] * ok
    r += W["pose"] * ok * np.exp(-1.5 * ((q[:, 7:] - NOM) ** 2).sum(1)) + W["still"] * ok * np.exp(-2 * (v[:, :3] ** 2).sum(1) - .5 * (v[:, 3:6] ** 2).sum(1))
    r += W["feet"] * (load > 100) * np.clip(up, 0, 1)
    lift = np.maximum(s[:, 2] - .025, 0) + np.maximum(s[:, 5] - .025, 0)   # the sensor sits 1.8 cm up when the sole is flat
    off = np.hypot((s[:, 0] + s[:, 3]) / 2 - q[:, 0], (s[:, 1] + s[:, 4]) / 2 - q[:, 1])
    r += ok * (W["flat"] * np.exp(-lift / .03) + W["over"] * np.exp(-(off / .1) ** 2))
    r += W["rate"] * ((act - prev) ** 2).sum(1) + W["dq"] * (np.maximum(np.abs(v[:, 6:]) - 6, 0) ** 2).sum(1) * .5
    r += W["fast"] * (np.maximum(np.abs(v[:, 6:]) / RATED - .7, 0) ** 2).sum(1)
    tq = np.clip(KP * (target - q[:, 7:]) - KD * v[:, 6:], -TAU[:29], TAU[:29]) / TAU[:29]
    r += W["tau"] * (tq ** 2).sum(1)
    r += W["limit"] * (np.maximum(LO + .05 - q[:, 7:], 0) + np.maximum(q[:, 7:] - HI + .05, 0)).sum(1)
    fy = look_fy()
    r += W["wide"] * (np.maximum(.17 - fy, 0) * 5 + np.maximum(fy - .5, 0) * 2) + W["jump"] * np.maximum(z - .80, 0)
    f = rose & ((z < .45) | (up < .45)); r[f] += W["sink"]; sank[f] = True; rose[f] = False; rose[(z > .5) & (up > .6)] = True   # sinking back after rising
    r[bad] = -5
    return r, ok


def look_fy():
    q, s = b.qpos, b.sensor
    yaw = np.arctan2(2 * (q[:, 3] * q[:, 6] + q[:, 4] * q[:, 5]), 1 - 2 * (q[:, 5] ** 2 + q[:, 6] ** 2)); d = s[:, 0:3] - s[:, 3:6]
    return np.cos(yaw) * d[:, 1] - np.sin(yaw) * d[:, 0]


reset(np.arange(A.n)); t[:] = rng.integers(0, maxlen, A.n)
o, co = look(); T0, it, lr, peak = time.time(), 0, A.lr, 0.0
hist = {k: [] for k in range(6)}; log = (out / "log.jsonl").open("a")
(out / "args.json").write_text(json.dumps({"args": vars(A), "reward": W}, indent=1))


def save(name):
    torch.save(dict(plain=[(W_.detach().numpy(), b_.detach().numpy()) for W_, b_ in pi.layers()], pi=pi.state_dict(), vf=vf.state_dict(), logstd=logstd.data, mean=mean, var=var, count=count, samples=samples,
                    minutes=minutes0 + (time.time() - T0) / 60, args=vars(A), reward=W, assist=assist), out / name)


while (time.time() - T0) / 60 < A.minutes and it < A.iters and not (out / "STOP").exists():
    t1 = time.time(); O, C, U, LP, R, D, V, VN = ([] for _ in range(8))
    ls0 = even(logstd).detach(); std = ls0.exp()
    for _ in range(A.T):
        with torch.no_grad():
            mu = pi(norm(co[:, AI], AI)); a = mu + std * torch.randn_like(mu); v = vf(norm(co, CI))[:, 0]
            lp = (-.5 * ((a - mu) / std) ** 2 - ls0).sum(1)
        act = np.clip(a.numpy().astype(float), -6, 6); target = np.clip(NOM + SCALE * act, LO, HI)
        low = np.clip((.62 - b.qpos[:, 2]) / .2, 0, 1); b.push[:] = 0; b.push[:, 2] = 355 * assist * helped * low
        if W["push"]:
            k = (kind == 5) & (rng.random(A.n) < .02); b.push[k, :2] += rng.normal(0, W["push"], (k.sum(), 2)) * 5
        bad = b.step(target, round(.02 / A.dt)); r, ok = reward(act, last, target, bad); peak += float((np.abs(b.qvel[:, 6:]) > RATED).any(1).mean()) * 100 / A.T / 10; last[:] = act; t[:] += 1
        upt[(upt < 0) & (streak >= 25)] = t[(upt < 0) & (streak >= 25)] - 25
        done = bad | (t >= maxlen) | ((streak >= 60) & ~long)
        o2, co2 = look()
        with torch.no_grad(): vn = vf(norm(co2, CI))[:, 0].numpy()   # bootstraps across time limits
        O.append(o); C.append(co); U.append(a); LP.append(lp); R.append(r); V.append(v.numpy()); VN.append(np.where(bad, 0, vn)); D.append(done)
        ids = np.flatnonzero(done)
        if len(ids):
            for i in ids: hist[kind[i]].append((upt[i] if upt[i] >= 0 else np.nan, helped[i], sank[i]))
            reset(ids); o2, co2 = look()
        o, co = o2, co2
    t2 = time.time()
    adv, g = np.zeros((A.T, A.n)), 0
    for k in range(A.T - 1, -1, -1):
        delta = R[k] + A.gamma * VN[k] - V[k]; g = delta + A.gamma * A.lam * (1 - D[k]) * g; adv[k] = g
    ret = torch.as_tensor(adv + np.array(V), dtype=torch.float32).reshape(-1); adv = torch.as_tensor(adv, dtype=torch.float32).reshape(-1)
    Oa, Ca, Ua, LPa = norm(np.concatenate(C)[:, AI], AI), norm(np.concatenate(C), CI), torch.cat(U), torch.cat(LP)
    adv = (adv - adv.mean()) / (adv.std() + 1e-6)
    with torch.no_grad(): mu0 = pi(Oa); std0 = std.clone()
    kls, N = [], len(Oa); opt.param_groups[0]["lr"] = lr
    for ep in range(A.epochs):
        order = torch.randperm(N)
        if kls and np.mean(kls[-4:]) > 2.5 * A.kl: break
        for idx in order.chunk(4):
            mu = pi(Oa[idx]); ls = even(logstd); s_ = ls.exp(); lp = (-.5 * ((Ua[idx] - mu) / s_) ** 2 - ls).sum(1)
            with torch.no_grad():
                kl = (ls - ls0 + (std0 ** 2 + (mu0[idx] - mu) ** 2) / (2 * s_ ** 2) - .5).sum(1).mean().item(); kls.append(kl)
            ratio = (lp - LPa[idx]).clamp(-10, 10).exp(); ad = adv[idx]
            loss = -torch.min(ratio * ad, ratio.clamp(.8, 1.2) * ad).mean() + .5 * ((vf(Ca[idx])[:, 0] - ret[idx]) ** 2).mean() * .02 - A.ent * logstd.sum()
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_([*pi.parameters(), logstd], 1.0); nn.utils.clip_grad_norm_(vf.parameters(), 1.0); opt.step()
            logstd.data.clamp_(float(np.log(.08)), 0.3)
    last_kl = float(np.mean(kls[-4:]))   # the rate moves once per iteration, by the divergence of the last epoch
    lr = max(2e-5, lr / 1.3) if last_kl > 1.5 * A.kl else min(1.5e-3, lr * 1.1) if last_kl < A.kl / 1.5 else lr
    if count < 3e7:   # normaliser follows the data, slower and slower
        x = np.concatenate(C); m2, v2, n2 = x.mean(0), x.var(0), len(x); d = m2 - mean; tot = count + n2
        mean, var, count = mean + d * n2 / tot, (var * count + v2 * n2 + d * d * count * n2 / tot) / tot, tot
        mean, var = (mean + mean[COP] * COS) / 2, (var + var[COP]) / 2
    samples += A.T * A.n; it += 1
    if it % 10 == 0:
        e = {"it": it, "over_rated": round(peak, 3), "min": round(minutes0 + (time.time() - T0) / 60, 1), "M": round(samples / 1e6, 2), "r": round(float(np.mean(R)), 3), "std": round(float(std.mean()), 3), "lr": round(lr, 5), "kl": round(last_kl, 4), "assist": round(assist, 3), "sim_s": round(t2 - t1, 2), "ppo_s": round(time.time() - t2, 2)}
        for name, k in [*KINDS.items(), ("stand", 5)]:
            h = np.array(hist[k][-600:])
            if len(h):
                for tag, sel in (("", h[:, 1] == 0), ("+", h[:, 1] == 1)):
                    if sel.any(): e[name + tag] = [round(float(np.isfinite(h[sel, 0]).mean()), 2), round(float(np.nanmedian(h[sel, 0])) / 50, 2) if np.isfinite(h[sel, 0]).any() else None, round(float(h[sel, 2].mean()), 2)]
        h = np.array([x for k in range(5) for x in hist[k][-300:]])
        if len(h) > 100 and assist > 0:
            ok_ = np.isfinite(h[h[:, 1] == 1, 0]).mean() if (h[:, 1] == 1).any() else 0
            assist = max(0.0, assist - .03) if ok_ > .75 else assist
            if ok_ > .75 and assist < .04: assist = 0.0
        print(json.dumps(e), flush=True); log.write(json.dumps(e) + "\n"); log.flush()
        peak = 0.0; hist = {k: v[-600:] for k, v in hist.items()}
    if it % 50 == 0: save("last.pt")
    if it % 500 == 0: save(f"it{it}.pt")
save("last.pt")
