"""Stop after walking: 3 s of each walk command, then zero for 10 s, three phases each. Planted: neither sole moves more than 5 mm from then on. python judge_stop.py [npz]"""
import argparse, json, math, os, sys
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.environ.get("RIG", "/root/w/kit/rig")]
from multiprocessing import get_context
import numpy as np
from judge import WALKS


def run(job):
    path, i, k = job
    from g1_world import World
    from walk import Walk
    w = World(); s = w.reset_stand(); v = Walk(path); F, L = [], []
    for _ in range(int(500 * (3 + .11 * k))): w.command(v.tick(s, WALKS[i])); s = w.step()
    for _ in range(5000): w.command(v.tick(s, (0, 0, 0))); s = w.step(); L.append(not v.s_.stand[0]); F.append(np.r_[w.d.xpos[w.track[2]], w.d.xpos[w.track[3]]])
    F = np.array(F); L = np.array(L); e = F - F[-1]; far = np.maximum(np.linalg.norm(e[:, :3], axis=1), np.linalg.norm(e[:, 3:], axis=1)) > .005
    t = (np.flatnonzero(far)[-1] + 1) / 500 if far.any() else 0.0
    return dict(cmd=WALKS[i], k=k, planted_s=round(t, 2), still=bool(t < 5), last_step_s=round((np.flatnonzero(L)[-1] + 1) / 500 if any(L) else 0., 2), falls=w.falls, speed_end=round(float(np.linalg.norm(w.d.qvel[:2])), 4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("npz", nargs="?", default=HERE + "/walk.npz"); p.add_argument("--jobs", type=int, default=4); p.add_argument("--out"); a = p.parse_args()
    with get_context("spawn").Pool(a.jobs) as P: R = P.map(run, [(os.path.abspath(a.npz), i, k) for i in range(8) for k in range(3)], chunksize=1)
    for r in R: print(json.dumps(r))
    t = [r["planted_s"] for r in R if r["still"]]; S = dict(n=len(R), stops=len(t), within_half_s=int(sum(x <= .5 for x in t)), within_1s=int(sum(x <= 1 for x in t)), last_step_median=float(np.median([r['last_step_s'] for r in R])), last_step_max=max(r['last_step_s'] for r in R), median_s=float(np.median(t)) if t else None, falls=sum(r["falls"] for r in R))
    print("SUMMARY", json.dumps(S))
    if a.out: json.dump(dict(summary=S, trials=R), open(a.out, "w"), indent=1)
