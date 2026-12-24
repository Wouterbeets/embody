"""Same start, same policy, both simulators, side by side; the world's own contacts name the cause.  python gap.py BODY [kind] [count]"""
import sys, os; os.environ["OMP_NUM_THREADS"] = "1"; sys.path.insert(0, "../kit/rig"); sys.path.insert(0, os.path.abspath(sys.argv[1]))
from collections import Counter
import mujoco, numpy as np
from batch import Batch, train_model; from common import *; from starts import KINDS, HALF, world; from selfcol import add_self_contact; from truemodel import true_model; from getup import GetUp
kind = sys.argv[2] if len(sys.argv) > 2 else "open"; S = np.load("held.npz")["s"]; S = S[S[:, -1] == KINDS[kind]][:int(sys.argv[3]) if len(sys.argv) > 3 else 12]
N = len(S); TRUE = '--true' in sys.argv; m = true_model() if TRUE else train_model(boxes=3, timestep=.005)
for k in range(3): j = m.geom(f"box{k}").id; m.geom_size[j] = HALF[k]; m.geom_rbound[j] = np.linalg.norm(HALF[k]); m.geom_aabb[j] = np.r_[0, 0, 0, HALF[k]]
b = Batch(N, threads=2, models=m if TRUE else add_self_contact(m)); g = GetUp()
for i, s in enumerate(S): b.set_state(i, s[:36], s[36:71]); b.boxes[i, -9:] = s[71:80]
last = np.zeros((N, 29)); B, W, tg = [], [], []
for k in range(75):
    q, v, s = b.qpos, b.qvel, b.sensor; o = observe(q[:, 2], q[:, 3:7], v[:, :3], v[:, 3:6], (s[:, 6:8] > 5) * 1., q[:, 7:], v[:, 6:], last)
    B.append(q.copy()); last = np.clip(np.stack([g.policy(x) for x in o]), -6, 6); b.step(np.clip(NOM + SCALE * last, LO, HI), 4)
short = lambda i: w.m.body(w.m.geom_bodyid[i]).name.replace("robot0_", "").replace("gripper0_", "").replace("_link", "")
tot, wr = Counter(), np.zeros(6)
for i, r in enumerate(S):
    w = world(r[71:80].reshape(3, 3)); w._reset(.2, (1, 0, 0, 0), 0.0); d = w.d
    d.qpos[:7], d.qpos[w.qa[:29]], d.qvel[:6], d.qvel[w.va[:29]] = r[:7], r[7:36], r[36:42], r[42:71]
    mujoco.mj_forward(w.m, d); s = w.observe(); c = GetUp(); tr = []
    for k in range(75):
        tr.append(np.r_[d.qpos[:7], d.qpos[w.qa[:29]]])
        for _ in range(10):
            w.command(c.tick(s)); s = w.step()
            if k < 40:
                for j in range(d.ncon):
                    a, e = d.contact[j].geom1, d.contact[j].geom2
                    if w.m.geom_bodyid[a] and w.m.geom_bodyid[e]:
                        mujoco.mj_contactForce(w.m, d, j, wr); tot[tuple(sorted((short(a), short(e))))] += wr[0] * .002 / N
    W.append(tr)
B, W = np.array(B).transpose(1, 0, 2), np.array(W); up = lambda q: 1 - 2 * (q[..., 4] ** 2 + q[..., 5] ** 2)
for k in range(0, 75, 5): print("%4d ms | batch z %.2f up %.2f | world z %.2f up %.2f | joint gap mean %.2f max at %d (%.2f) | xy batch %s world %s" % (k * 20, B[:, k, 2].mean(), up(B[:, k]).mean(), W[:, k, 2].mean(), up(W[:, k]).mean(), abs(B - W)[:, k, 7:].mean(), abs(B - W)[:, k, 7:].mean(0).argmax(), abs(B - W)[:, k, 7:].mean(0).max(), B[:, k, :2].mean(0).round(2), W[:, k, :2].mean(0).round(2)))
print("self-contact in the world, newton seconds per trial in the first 0.8 s:", [(k, round(v, 1)) for k, v in tot.most_common(14)])
