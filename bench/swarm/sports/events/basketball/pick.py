"""Pick the moment to throw: the chance that a throw started now goes in, learned from throws that did and did not.

    MODEL=h1hand_pos_basketball python pick.py shoot.npz bank.npz steer.npz pick.npz --throws 40000
"""
import argparse
import multiprocessing as mp
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

from steer import NO, throw


class Pick:
    """The ensemble without torch: observation at the first step of a throw to the chance of a basket."""

    def __init__(self, path):
        z = np.load(path)
        self.nets = [[(z[f"w{k}_{i}"], z[f"b{k}_{i}"]) for i in range(3)] for k in range(int(z["k"]))]
        self.mu, self.sd, self.good = z["mu"], z["sd"], z["good"]       # good: chances at the 0, 1, .. 100% best moments

    def chance(self, o):
        x, out = np.clip((np.atleast_2d(o) - self.mu) / self.sd, -5, 5), 0
        for (w0, b0), (w1, b1), (w2, b2) in self.nets:
            out = out + np.tanh(np.tanh(x @ w0.T + b0) @ w1.T + b1) @ w2.T + b2
        return 1 / (1 + np.exp(-out[:, 0] / len(self.nets)))


def fit(X, y, out, members=5, epochs=12):
    import torch
    torch.set_num_threads(4)
    mu, sd = X.mean(0), X.std(0) + 1e-3
    Z = torch.tensor(np.clip((X - mu) / sd, -5, 5), dtype=torch.float32)
    Y = torch.tensor(y, dtype=torch.float32)
    hold = torch.arange(len(Y)) % 5 == 0
    idx, save = torch.nonzero(~hold)[:, 0], {"mu": mu, "sd": sd, "k": members}
    for k in range(members):
        torch.manual_seed(k)
        net = torch.nn.Sequential(torch.nn.Linear(NO, 64), torch.nn.Tanh(), torch.nn.Dropout(0.2), torch.nn.Linear(64, 64), torch.nn.Tanh(), torch.nn.Linear(64, 1))
        steps = epochs * (len(idx) // 256 + 1)
        opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=0.1)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=steps)
        for _ in range(steps):
            j = idx[torch.randint(len(idx), (256,))]
            loss = torch.nn.functional.binary_cross_entropy_with_logits(net(Z[j])[:, 0], Y[j])
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        for i, l in enumerate((net[0], net[3], net[5])):
            save[f"w{k}_{i}"], save[f"b{k}_{i}"] = l.weight.detach().numpy().astype(float), l.bias.detach().numpy().astype(float)
    np.savez(out, good=np.zeros(101), **save)
    hold = hold.numpy()
    p, t = Pick(out).chance(X[hold]), y[hold]
    np.savez(out, good=np.percentile(p, np.arange(101)), **save)
    order = np.argsort(p)
    print(f"held-out {len(t)}: all {t.mean():.3f}; by predicted chance, lowest to highest tenth:",
          " ".join(f"{t[q].mean():.2f}" for q in np.array_split(order, 10)), f"; best 3% {t[order[-max(1, len(t) // 33):]].mean():.2f}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    for name in ("shoot", "bank", "steer", "out"):
        ap.add_argument(name)
    ap.add_argument("--throws", type=int, default=40000)
    a = ap.parse_args()
    jobs = [(a.shoot, a.bank, a.steer, a.throws // 64, 3 * 10 ** 8 + s, 0.0, {}) for s in range(64)]
    with mp.get_context("spawn").Pool(4) as p:
        D = np.concatenate(p.map(throw, jobs, chunksize=1))
    np.savez_compressed(a.out.replace(".npz", "_throws.npz"), X=D[:, :NO], y=D[:, -1])
    fit(D[:, :NO], D[:, -1], a.out)


if __name__ == "__main__":
    main()
