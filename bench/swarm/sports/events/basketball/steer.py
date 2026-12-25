"""Steer a throw while it happens, from what was learned about where balls land.

A throw takes about 11 control steps. At most of them a small ensemble predicts the landing point from the state at that
moment and from a constant offset added to the policy's output until the next of them. Solving that for the hoop gives
the offset. The predictions get sharper towards the release, so each one corrects what the one before could not see.
Nothing here is simulated at run time.

    MODEL=h1hand_pos_basketball python steer.py shoot.npz bank.npz steer.npz --rounds 8 --throws 8000
"""
import argparse
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1] / "kit"), str(HERE)]
import numpy as np

HOOP = np.array([5.9, 0, 2.25])
AT = (0, 2, 4, 5, 6, 7, 8, 9, 10)      # steps of the throw at which the offset is chosen again
NT, UNIT, NO = 19, 0.05, 90
TOP = 2.52                 # height to aim the peak at


class Steer:
    """The ensembles without torch: predict, and solve for the smallest offset that lands in the hoop."""

    def __init__(self, path):
        z = np.load(path)
        self.nets = [[[(z[f"w{s}_{k}_{i}"], z[f"b{s}_{k}_{i}"]) for i in range(3)] for k in range(int(z["k"]))] for s in range(len(AT))]
        self.mu, self.sd = z["mu"], z["sd"]

    def predict(self, s, o, th):
        """Batched: landing (n, 3), its slope with the offset (n, 3, NT) and the ensemble's disagreement (n,)."""
        P, G = [], []
        x0 = np.concatenate([np.clip((o - self.mu[s]) / self.sd[s], -5, 5), th / UNIT], 1)
        for (w0, b0), (w1, b1), (w2, b2) in self.nets[s]:
            h0 = np.tanh(x0 @ w0.T + b0)
            h1 = np.tanh(h0 @ w1.T + b1)
            P.append(h1 @ w2.T + b2)
            G.append(((w2 * (1 - h1 ** 2)[:, None]) @ w1 * (1 - h0 ** 2)[:, None]) @ (w0[:, -NT:] / UNIT))
        return np.mean(P, 0), np.mean(G, 0), np.std(P, 0)[:, :2].max(1)

    def solve(self, s, o, limit=0.15, iters=6):
        """Offsets, predicted misses (m) and how far the ensemble disagrees (m), for one observation or a batch."""
        o, w = np.atleast_2d(np.asarray(o, float)), np.array([1, 1, 0.3])
        th = np.zeros((len(o), NT))
        for _ in range(iters):
            p, J, _ = self.predict(s, o, th)
            A = w[:, None] * J
            At = A.transpose(0, 2, 1)
            e = (A @ th[:, :, None])[:, :, 0] - w * (p - [0, 0, TOP])
            th = np.clip((At @ np.linalg.solve(A @ At + 2e-3 * np.eye(3), e[:, :, None]))[:, :, 0], -limit, limit)
        p, _, dev = self.predict(s, o, th)
        return th, np.hypot(p[:, 0], p[:, 1]), dev


def throw(job):
    """Rows: per stage the observation and the offset used, then landing x, y (relative to the hoop), peak, scored on paper."""
    shoot, bank, path, n, seed, noise, over = job
    import stages
    from ppo import Policy
    K = 16
    e = type("T", (stages.Shoot,), {"FAST": False, "BANK": bank, "CUT": True, "AS_IS": True, "MODEL": os.environ.get("MODEL", "h1_pos_basketball"), **over})(K, seed)
    pi, steer, rng = Policy(shoot), Steer(path) if path else None, np.random.default_rng(seed)
    S, Th, now = np.zeros((K, len(AT), NO)), np.zeros((K, len(AT), NT)), np.zeros((K, 20))
    loud = noise * rng.random(K)
    rows, started = [], 0
    quota = np.full(K, n // K)
    while quota.max() > 0:
        o = e.obs()
        for i in range(K):
            if e.t[i] in AT:
                s = AT.index(e.t[i])
                now[i, :NT] = (steer.solve(s, o[i])[0][0] if steer else 0) + rng.normal(0, loud[i], NT) if noise else (steer.solve(s, o[i])[0][0] if steer else 0)
                S[i, s], Th[i, s] = o[i], now[i, :NT]
        e.step(pi(o) + now)
        dead = e.reward()[1]
        for i in np.flatnonzero(dead | (e.t > 40)):
            p, v = e.bp[i], e.bv[i]
            disc = v[2] ** 2 + 2 * 9.81 * (p[2] - HOOP[2])
            land = [np.nan, np.nan, p[2] + max(v[2], 0) ** 2 / 19.62, 0]
            if e.paid[i] and disc > 0:
                t = (v[2] + np.sqrt(disc)) / 9.81
                land = [p[0] + v[0] * t - HOOP[0], p[1] + v[1] * t, p[2] + v[2] ** 2 / 19.62, stages.flight(p[None], v[None], 0.002)[0]]
            if quota[i] > 0:           # a fixed number per body, so quick throws are not counted more often
                rows.append(np.concatenate([S[i].ravel(), Th[i].ravel(), land]))
                quota[i] -= 1
            e.reset(i); now[i], S[i], Th[i], loud[i] = 0, 0, 0, noise * rng.random()
    return np.array(rows, np.float32)


def fit(D, out, members=3, epochs=30):
    import torch
    torch.set_num_threads(4)
    D = D[np.isfinite(D[:, -4])]
    ns = len(AT)
    S, Th, Y = D[:, :ns * NO].reshape(-1, ns, NO), D[:, ns * NO:ns * (NO + NT)].reshape(-1, ns, NT), D[:, -4:-1]
    mu, sd = S.mean(0), S.std(0) + 1e-3
    n = len(D); hold = torch.arange(n) % 10 == 0
    Y = torch.tensor(np.clip(Y, [-1, -1, 1.5], [1, 1, 3.5]), dtype=torch.float32)
    save, errs = {"mu": mu, "sd": sd, "k": members}, []
    idx = torch.nonzero(~hold)[:, 0]
    for s in range(ns):
        X = torch.tensor(np.concatenate([np.clip((S[:, s] - mu[s]) / sd[s], -5, 5), Th[:, s] / UNIT], 1), dtype=torch.float32)
        P = 0
        for k in range(members):
            torch.manual_seed(10 * s + k)
            net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], 128), torch.nn.Tanh(), torch.nn.Linear(128, 128), torch.nn.Tanh(), torch.nn.Linear(128, 3))
            net[4].bias.data[:] = Y.mean(0)
            opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=3e-2)
            steps = max(1500, epochs * (len(idx) // 512 + 1))
            sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=steps)
            for _ in range(steps):
                j = idx[torch.randint(len(idx), (512,))]
                err = net(X[j]) - Y[j]
                loss = torch.nn.functional.smooth_l1_loss(err, torch.zeros_like(err), beta=0.05)
                opt.zero_grad(); loss.backward(); opt.step(); sched.step()
            with torch.no_grad():
                P = P + net(X[hold]) / members
            for i, l in enumerate((net[0], net[2], net[4])):
                save[f"w{s}_{k}_{i}"], save[f"b{s}_{k}_{i}"] = l.weight.detach().numpy().astype(float), l.bias.detach().numpy().astype(float)
        errs.append(round(torch.linalg.norm((P - Y[hold])[:, :2], dim=1).median().item(), 3))
    np.savez(out, **save)
    return errs


def report(tag, D):
    m = np.hypot(D[:, -4], D[:, -3])
    print(f"{tag} throws {len(D)} in {D[:, -1].mean():.3f} miss 10/25/50/75% {np.nanpercentile(m, [10, 25, 50, 75]).round(3)} "
          f"bias {np.nanmedian(D[:, -4:-1], 0).round(3)} lost {np.isnan(m).mean():.3f}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shoot"); ap.add_argument("bank"); ap.add_argument("out")
    ap.add_argument("--rounds", type=int, default=8); ap.add_argument("--throws", type=int, default=8000)
    ap.add_argument("--noise", type=float, default=0.06); ap.add_argument("--keep", type=int, default=5, help="rounds of data to fit on")
    ap.add_argument("--start", help="steering to use in the first round")
    ap.add_argument("--data", help="file (.npy) with throws of earlier rounds: read if it exists, and kept up to date")
    a = ap.parse_args()
    parts, path = [np.load(a.data)] if a.data and os.path.exists(a.data) else [], a.start
    for r in range(a.rounds):
        t, seed = time.time(), int(time.time()) % 10 ** 6 * 100
        jobs = [(a.shoot, a.bank, path, a.throws // 16, seed + s, a.noise, {}) for s in range(16)]
        clean = [(a.shoot, a.bank, path, 64, seed + 50 + s, 0.0, {}) for s in range(16)]
        with mp.get_context("spawn").Pool(4) as p:
            new = np.concatenate(p.map(throw, jobs, chunksize=1))
            report(f"round {r} without noise:", np.concatenate(p.map(throw, clean, chunksize=1)))
        parts = (parts + [new])[-a.keep:]
        t1 = time.time()
        if a.data:
            np.save(a.data, np.concatenate(parts))
        err = fit(np.concatenate(parts), a.out)
        path = a.out
        print(f"   {len(new)} noisy throws in {t1 - t:.0f} s; held-out landing error by step {dict(zip(AT, err))}, fit {time.time() - t1:.0f} s", flush=True)
    with mp.get_context("spawn").Pool(4) as p:
        report("final without noise:", np.concatenate(p.map(throw, [(a.shoot, a.bank, path, 128, 7 * 10 ** 8 + s, 0.0, {}) for s in range(16)])))


if __name__ == "__main__":
    main()
