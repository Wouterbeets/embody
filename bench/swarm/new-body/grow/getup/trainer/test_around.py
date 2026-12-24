"""Clearances from the simulated lidar against the true ones, robot limp on the floor, then moving."""
import sys, os; os.environ["OMP_NUM_THREADS"] = "1"
sys.path[:0] = ["../kit/rig", "../body_s", "/mnt/project-files/swarm/new-body/kit/kitchen"]
import time, numpy as np, mujoco
from g1_senses import SenseRig; from around import Around; from common import *; from starts import *
S = np.load("held2.npz")["s"]; S = np.concatenate([S[S[:, -1] == k][:5] for k in (1, 3, 4)]); errs, cost, miss, ghost = [], [], 0, 0
for r in S:
    bx = r[71:80].reshape(3, 3); w = world(bx); w._reset(.2, (1, 0, 0, 0), 0.0); d = w.d
    d.qpos[:7], d.qpos[w.qa[:29]] = r[:7], r[7:36]; mujoco.mj_forward(w.m, d); s = w.observe()
    rig = SenseRig(w.m, d, senses=("tactile", "lidar"), out_dir=f"/dev/shm/t{os.getpid()}"); a = Around()
    for t in range(260):
        s["senses"] = rig.step(w.tick); c = time.perf_counter(); a.tick(s); cost.append(time.perf_counter() - c); s = w.step()
    q = d.qpos[None]; tr = rays(q[:, :2], heading(q[:, 3:7]), bx[None], HALF)[0]; m = a.clear(s); n = tr < 1.1
    miss += (n & ~(m < 1.3)).sum(); ghost += (~n & (m < 1.0)).sum(); k = n & (m < 1.3); errs += list((m - tr)[k])
e = np.array(errs); print("rays with furniture", len(e) + miss, "missed", miss, "ghosts", ghost, "error median %.3f p10 %.3f p90 %.3f" % (np.median(e), *np.quantile(e, [.1, .9])), "ms/tick mean %.3f max %.1f" % (1e3 * np.mean(cost), 1e3 * max(cost)))
