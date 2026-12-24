"""Deterministic roll-out of a checkpoint in the batch: how it moves, how large its outputs are. python probe.py CKPT [assist]"""
import sys; sys.path.insert(0, "../kit/rig")
import numpy as np, torch
from batch import *; from common import *; from starts import HALF
c = torch.load(sys.argv[1], weights_only=False); asst = float(sys.argv[2]) if len(sys.argv) > 2 else 0
S = np.load("starts.npz")["s"]
def net(o):
    h = np.clip((o - c["mean"][:NOBS]) / np.sqrt(c["var"][:NOBS] + 1e-5), -8, 8)
    for i, (W, bb) in enumerate(c["plain"]):
        h = h @ W.T + bb
        if i < len(c["plain"]) - 1: h = np.where(h > 0, h, np.expm1(np.minimum(h, 0)))
    return h
DT = float(sys.argv[3]) if len(sys.argv) > 3 else .005
from selfcol import add_self_contact
b = Batch(200, threads=4, models=add_self_contact(train_model(timestep=DT))); last = np.zeros((200, 29)); up = np.zeros(200)
for i in range(200): b.set_state(i, S[i, :36], S[i, 36:71])
for k in range(200):
    q, v, s = b.qpos, b.qvel, b.sensor
    raw = net(observe(q[:, 2], q[:, 3:7], v[:, :3], v[:, 3:6], (s[:, 6:8] > 5) * 1., q[:, 7:], v[:, 6:], last)); last = np.clip(raw, -6, 6)
    u = 1 - 2 * (q[:, 4] ** 2 + q[:, 5] ** 2); up = np.where((q[:, 2] > .66) & (u > .92), up + 1, 0)
    if k % 12 == 0: print(k * 20, "ms z %.2f up %.2f |mu| mean %.2f p99 %.1f max %.1f | dq p99 %.1f max %.1f | foot z %.3f | standing %.2f" % (q[:, 2].mean(), u.mean(), abs(raw).mean(), np.quantile(abs(raw), .99), abs(raw).max(), np.quantile(abs(v[:, 6:]), .99), abs(v[:, 6:]).max(), (s[:, 2] + s[:, 5]).mean() / 2, (up > 0).mean()))
    b.push[:, 2] = 355 * asst * np.clip((.62 - q[:, 2]) / .2, 0, 1); b.step(np.clip(NOM + SCALE * last, LO, HI), round(.02 / DT))
print("held 1 s:", (up >= 50).mean(), " mean |action| by joint in the last step", abs(raw).mean(0).round(1))
