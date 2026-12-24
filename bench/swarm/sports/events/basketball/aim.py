"""Learn to aim from where balls land.

The learned throw is repeatable: the same start gives the same landing point. So one constant offset on the policy's
output (19 numbers, held for the whole throw) moves the landing point smoothly. This file throws many balls with
random offsets, fits a small ensemble  (state at the start, offset) -> landing point,  and at run time solves it for the
offset that lands in the hoop. Later rounds throw with the solved offset plus noise, so data gathers around the hoop.

    python aim.py shoot.npz bank_carry.npz aim.npz --rounds 6 --throws 6000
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
NT = 19


class Aim:
    """The ensemble without torch: predict, and solve for the offset by damped Gauss-Newton."""

    def __init__(self, path):
        z = np.load(path)
        self.mu, self.sd = z["mu"], z["sd"]
        self.nets = [[(z[f"w{k}_{i}"], z[f"b{k}_{i}"]) for i in range(3)] for k in range(int(z["k"]))]

    def one(self, net, s, th):
        x = np.concatenate([(s - self.mu) / self.sd, th / 0.15])
        J = np.zeros((len(x), NT)); J[-NT:] = np.eye(NT) / 0.15
        for i, (w, b) in enumerate(net):
            x, J = w @ x + b, w @ J
            if i < 2:
                t = np.tanh(x); x, J = t, (1 - t * t)[:, None] * J
        return x, J

    def predict(self, s, th):
        out = [self.one(n, s, th) for n in self.nets]
        P = np.array([o[0] for o in out])
        return P.mean(0), np.mean([o[1] for o in out], 0), float(np.linalg.norm(P[:, :2].std(0)))

    def solve(self, s, top=2.62, limit=0.35, iters=12):
        """Offset, predicted miss and the ensemble's disagreement."""
        th, w = np.zeros(NT), np.array([1, 1, 0.3])
        for _ in range(iters):
            p, J, dev = self.predict(s, th)
            e = w * (p - [0, 0, top])
            A = w[:, None] * J
            # smallest total offset that brings the prediction to the target
            th = np.clip(A.T @ np.linalg.solve(A @ A.T + 1e-3 * np.eye(3), A @ th - e), -limit, limit)
        p, _, dev = self.predict(s, th)
        return th, float(np.hypot(p[0], p[1])), dev


def throw(job):
    """n throws: rows of start observation, offset, landing x, y (relative to the hoop) and apex, scored on paper."""
    shoot, bank, aim, n, seed, noise, over = job
    import stages
    from ppo import Policy
    e = type("T", (stages.Shoot,), {"FAST": False, "BANK": bank, "CUT": True, "AS_IS": True, **over})(16, seed)
    pi, solver, rng = Policy(shoot), Aim(aim) if aim else None, np.random.default_rng(seed)
    start, th = e.obs(), np.zeros((16, 20))
    said = np.full(16, np.nan)

    def fresh(i, o):
        start[i] = o
        th[i, :NT], said[i] = (solver.solve(o)[:2] if solver else (0, np.nan))
        th[i, :NT] += rng.normal(0, noise * rng.random(), NT)

    for i in range(16):
        fresh(i, start[i])
    rows = []
    while len(rows) < n:
        e.step(pi(e.obs()) + th)
        dead = e.reward()[1]
        late = e.t > 40
        for i in np.flatnonzero(dead | late):
            p, v = e.bp[i], e.bv[i]
            disc = v[2] ** 2 + 2 * 9.81 * (p[2] - HOOP[2])
            if e.paid[i] and disc > 0:
                t = (v[2] + np.sqrt(disc)) / 9.81
                goal = stages.flight(p[None], v[None], 0.002)[0]
                rows.append(np.r_[start[i], th[i, :NT], p[0] + v[0] * t - HOOP[0], p[1] + v[1] * t, p[2] + v[2] ** 2 / 19.62, goal, said[i]])
            else:
                rows.append(np.r_[start[i], th[i, :NT], np.nan, np.nan, 0, 0, said[i]])
            e.reset(i)
        for i in np.flatnonzero(dead | late):
            fresh(i, e.obs()[i])
    return np.array(rows)


def fit(D, out, members=4, epochs=40, init=None):
    import torch
    torch.set_num_threads(4)
    ok = np.isfinite(D[:, -5])
    D = D[ok]
    no = D.shape[1] - 5 - NT
    S, Th, Y = D[:, :no], D[:, no:no + NT], D[:, no + NT:no + NT + 3]
    mu, sd = S.mean(0), S.std(0) + 1e-3
    X = torch.tensor(np.concatenate([(S - mu) / sd, Th / 0.15], 1), dtype=torch.float32)
    Y = torch.tensor(np.clip(Y, -2, 4), dtype=torch.float32)
    n = len(X); hold = torch.arange(n) % 10 == 0
    save, errs = {"mu": mu, "sd": sd, "k": members}, []
    near = 1 / (0.15 + torch.linalg.norm(Y[:, :2], dim=1))            # accuracy matters most close to the hoop
    for k in range(members):
        torch.manual_seed(k)
        net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], 192), torch.nn.Tanh(), torch.nn.Linear(192, 192), torch.nn.Tanh(), torch.nn.Linear(192, 3))
        opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-3)
        idx = torch.nonzero(~hold)[:, 0]
        steps = epochs * (len(idx) // 512 + 1)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=steps)
        for s in range(steps):
            j = idx[torch.randint(len(idx), (512,))]
            err = net(X[j]) - Y[j]
            loss = (near[j, None] * torch.nn.functional.smooth_l1_loss(err, torch.zeros_like(err), beta=0.05, reduction="none")).mean()
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        with torch.no_grad():
            errs.append(torch.linalg.norm((net(X[hold]) - Y[hold])[:, :2], dim=1).median().item())
        for i, l in enumerate((net[0], net[2], net[4])):
            save[f"w{k}_{i}"], save[f"b{k}_{i}"] = l.weight.detach().numpy().astype(float), l.bias.detach().numpy().astype(float)
    np.savez(out, **save)
    return np.round(errs, 4).tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shoot"); ap.add_argument("bank"); ap.add_argument("out")
    ap.add_argument("--rounds", type=int, default=6); ap.add_argument("--throws", type=int, default=6000)
    ap.add_argument("--data"); ap.add_argument("--resume", action="store_true"); ap.add_argument("--cores", type=int, default=4)
    ap.add_argument("--near", type=float, nargs=2)
    a = ap.parse_args()
    over = {"NEAR": a.near[0], "FAR": a.near[1]} if a.near else {}
    data = Path(a.data or a.out.replace(".npz", "_data.npy"))
    D = np.load(data) if a.resume and data.exists() else None
    for r in range(a.rounds):
        t = time.time()
        aim = a.out if D is not None else None
        chunk = a.throws // (4 * a.cores)
        with mp.get_context("spawn").Pool(a.cores) as p:
            new = np.concatenate(p.map(throw, [(a.shoot, a.bank, aim, chunk, int(time.time()) % 10 ** 6 * 100 + s, 0.2 if aim is None else 0.08, over)
                                               for s in range(4 * a.cores)], chunksize=1))
        miss = np.hypot(new[:, -5], new[:, -4])
        D = new if D is None else np.concatenate([D, new])
        np.save(data, D)
        t1 = time.time()
        err = fit(D, a.out)
        print(f"round {r} throws {len(D)} lost {np.isnan(miss).mean():.3f} miss 25/50/75% {np.nanpercentile(miss, [25, 50, 75]).round(3)} "
              f"in {new[:, -2].mean():.3f} | model error {err} | {t1 - t:.0f}+{time.time() - t1:.0f} s", flush=True)
    with mp.get_context("spawn").Pool(a.cores) as p:
        new = np.concatenate(p.map(throw, [(a.shoot, a.bank, a.out, 60, 5 * 10 ** 8 + s, 0.0, over) for s in range(8)]))
    miss = np.hypot(new[:, -5], new[:, -4])
    print("no noise:", len(new), "throws, in", new[:, -2].mean().round(3), "miss 25/50/75/90%", np.nanpercentile(miss, [25, 50, 75, 90]).round(3), "lost", np.isnan(miss).mean().round(3))


if __name__ == "__main__":
    main()
