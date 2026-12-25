"""Fits what the network can't know about itself, on the kitchens kept for choosing (never the test ones): how far its claimed spreads are off, by class,
camera and with or without measured depth, and the score above which a find counts.  python fit.py eye.pt eye.npz [--n 900]"""
import argparse
import json

import numpy as np
import torch

from net import CLASSES, FOCAL, K, Net, extras
from train import Data, colours, decode, measure

ap = argparse.ArgumentParser()
ap.add_argument("pt")
ap.add_argument("npz")
ap.add_argument("--data", default="/root/w/data")
ap.add_argument("--wrist", help="other weights for the wrists, as given to export.py")
ap.add_argument("--n", type=int, default=900)
a = ap.parse_args()
net = Net()
net.load_state_dict(torch.load(a.pt)["net"])
net.eval()
nets = dict(head=net, wrist=net)
if a.wrist:
    nets["wrist"] = Net()
    nets["wrist"].load_state_dict(torch.load(a.wrist)["net"])
    nets["wrist"].eval()
data = Data(a.data, dev=True)
fix, thr = np.ones((2, 2, K, 2)), np.full((2, K), 0.3)
pool, table = [[[] for _ in range(K)] for _ in range(2)], {}
want = np.zeros((2, K))
for ki, kind in enumerate(("head", "wrist")):
    idx = np.random.default_rng(1).permutation(len(data.sets[kind]))[:a.n]
    for sensed in (1, 0):
        g, err = torch.Generator().manual_seed(1), [[] for _ in range(K)]
        for k in range(0, len(idx), 32):
            _, rgb, z, lab, up, high = data.batch(kind, idx[k:k + 32])
            sw, n = measure(kind, z, torch.full((len(z),), 10.0 * sensed), g)
            ex, ref = extras(sw, n, up, high, kind)
            with torch.no_grad(), torch.autocast("cpu", torch.bfloat16):
                h, r = nets[kind](colours(rgb, False), ex, kind)
            D, lab = decode(h.float(), r.float(), ref, kind, 0.1).numpy(), lab.numpy()
            reach = 1.6 if kind == "head" else 0.6
            for j in range(len(z)):
                d, l = D[D[:, 0] == j], lab[lab[:, 0] == j]
                for c in range(K):
                    dc, lc = d[d[:, 1] == c], l[l[:, 1] == c]
                    if sensed:
                        want[ki, c] += ((lc[:, 12] > 0) & (lc[:, 4] < reach)).sum()
                    for q in dc:
                        e = np.hypot(lc[:, 2] - q[3], lc[:, 3] - q[4])
                        i = int(e.argmin()) if len(e) else -1
                        good = i >= 0 and e[i] < 8
                        if sensed and (not good or lc[i, 12] > 0 and lc[i, 4] < reach):
                            pool[ki][c].append((q[2], good))
                        if good and lc[i, 12] > 0 and q[2] > 0.3 and lc[i, 4] < reach:
                            err[c].append((e[i] / q[6], abs(np.log(q[5] / lc[i, 4])) / q[7], e[i] * lc[i, 4] / FOCAL[kind], abs(q[5] - lc[i, 4])))
        for c in range(K):
            if len(err[c]) >= 15:
                E = np.array(err[c])
                fix[ki, sensed, c] = np.quantile(E[:, :2], 0.68, 0)
                table[f"{kind}/{'measured' if sensed else 'guessed'}/{CLASSES[c]}"] = dict(n=len(E), across_mm=round(1e3 * float(np.median(E[:, 2])), 1), along_mm=round(1e3 * float(np.median(E[:, 3])), 1))
for ki, kind in enumerate(("head", "wrist")):
    for c in range(K):
        p = np.array(sorted(pool[ki][c], reverse=True), float).reshape(-1, 2)
        if len(p) < 20 or want[ki, c] < 10:
            thr[ki, c] = thr[0, c]
            continue
        good = np.cumsum(p[:, 1])
        prec, rec = good / np.arange(1, len(p) + 1), good / want[ki, c]
        f = 5 * prec * rec / np.maximum(4 * prec + rec, 1e-9)              # a miss costs more than a false find: tracks weed those out
        thr[ki, c] = np.clip(p[int(f.argmax()), 0], 0.12, 0.45)
        j = int(np.sum(p[:, 0] >= thr[ki, c])) - 1
        table[f"score/{kind}/{CLASSES[c]}"] = dict(threshold=round(float(thr[ki, c]), 3), precision=round(float(prec[j]), 3), recall=round(float(min(1, rec[j])), 3))
w = dict(np.load(a.npz))
w["doubt"], w["threshold"] = np.clip(fix, 0.3, 6), thr
np.savez(a.npz, **w)
for k, v in table.items():
    print(k, json.dumps(v))
