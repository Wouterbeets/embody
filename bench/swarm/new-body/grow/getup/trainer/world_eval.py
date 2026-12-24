"""Held-out trials in the judged world, 5 kinds, from a start file the trainer never saw.
python world_eval.py --body ../body --starts held.npz --n 40 [--seconds 10] [--out f.json]    success: the bench's rule (1 s held)"""
import argparse, json, os, sys
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
from multiprocessing import Pool
import numpy as np
sys.path.insert(0, "../kit/rig")
from common import RATED; from starts import KINDS, world
import mujoco

def run(a):
    body, row, kind, sec, senses, uid = a
    sys.path.insert(0, os.path.abspath(body))
    from servo import Servo
    w = world(row[71:80].reshape(3, 3)); mujoco.mj_resetData(w.m, w.d); w._reset(.2, (1, 0, 0, 0), 0.0)
    d = w.d; d.qpos[:7] = row[:7]; d.qpos[w.qa[:29]] = row[7:36]; d.qvel[:6] = row[36:42]; d.qvel[w.va[:29]] = row[42:71]
    mujoco.mj_forward(w.m, d); s = w.observe(); sv = Servo(); rig = None
    if senses:
        sys.path.insert(0, "/mnt/project-files/swarm/new-body/kit/kitchen"); from g1_senses import SenseRig
        rig = SenseRig(w.m, d, senses=tuple(senses.split(",")), seed=uid, out_dir=f"/dev/shm/ge{os.getpid()}")
    calm = 0; up = None; fast = 0.0
    for t in range(int(sec * 500)):
        if rig and up is None: s["senses"] = rig.step(w.tick)
        c = sv.tick(s)
        if c: w.command(c)
        s = w.step(); b = s["body"]; fast = max(fast, float((np.abs(s["motors"]["dq"][:29]) / RATED).max()))
        calm = calm + 1 if b["pelvis_pos"][2] > .66 and b["upright"] > .92 and b["valid"] else 0
        if calm == 500 and up is None: up = (t + 1) / 500
        if up and t > (up + 3) * 500: break
    return kind, up, w.invalid, up is not None and not w.fallen, w.falls, round(fast, 2)

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--body", default="../body"); p.add_argument("--starts", default="held.npz"); p.add_argument("--n", type=int, default=40)
    p.add_argument("--seconds", type=float, default=10); p.add_argument("--jobs", type=int, default=4); p.add_argument("--out"); p.add_argument("--senses", default=""); p.add_argument("--kinds", default=",".join(KINDS)); a = p.parse_args()
    S = np.load(a.starts)["s"]; jobs = [(a.body, r, k, a.seconds, a.senses, i) for k, v in KINDS.items() if k in a.kinds.split(",") for i, r in enumerate(S[S[:, -1] == v][:a.n])]
    with Pool(a.jobs) as P: res = P.map(run, jobs, chunksize=1)
    o = {}
    for k in a.kinds.split(","):
        u = [r[1] for r in res if r[0] == k]; g = [x for x in u if x]
        o[k] = {"ok": f"{len(g)}/{len(u)}", "kept_3s": f"{sum(r[3] for r in res if r[0] == k)}/{len(u)}", "never_sank": f"{sum(r[4] == 0 and r[1] is not None for r in res if r[0] == k)}/{len(u)}", "median_s": round(float(np.median(g)), 2) if g else None, "p90_s": round(float(np.quantile(g, .9)), 2) if g else None, "over_4s": sum(x > 4 for x in g), "peak_speed_median_max": [round(float(f([r[5] for r in res if r[0] == k])), 2) for f in (np.median, np.max)], "invalid_ticks": sum(r[2] for r in res if r[0] == k), "failed": [i for i, x in enumerate(u) if not x]}
        print(k, o[k])
    if a.out: json.dump(o, open(a.out, "w"), indent=1)
