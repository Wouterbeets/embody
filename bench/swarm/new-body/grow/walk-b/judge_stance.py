"""Precise stances in the judged world: N random goals 0.05 to 2 m away, then a 15 N pull on one wrist for 3 s.
Errors are of the true soles (from the simulator), judged 1 s after the walk says it is placed, and again under the pull. python judge_stance.py [npz] [-n 32]"""
import argparse, json, math, os, sys
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.environ.get("RIG", "/root/w/kit/rig")]
from multiprocessing import get_context
import numpy as np


def run(job):
    path, i, newtons = job
    from g1_world import World
    from walk import Walk
    from stepper import SOLE
    r = np.random.default_rng(100 + i); w = World(); y0 = r.uniform(-3, 3); s = w.reset_stand(yaw=y0); v = Walk(path)
    d = [.08, .25, .7, 2.0][i % 4] * r.uniform(.6, 1); a = r.uniform(-np.pi, np.pi) if i % 4 < 3 else r.uniform(-.5, .5)
    g = [d * math.cos(y0 + a), d * math.sin(y0 + a), y0 + r.uniform(-.6, .6)]

    def feet():
        X, Y = [], []
        for b in w.track[2:]:
            R = w.d.xmat[b].reshape(3, 3); X.append((w.d.xpos[b] + R @ SOLE)[:2]); Y.append(math.atan2(R[1, 0], R[0, 0]))
        return np.array(X), np.array(Y)

    def err():
        X, Y = feet(); n = np.array([-math.sin(g[2]), math.cos(g[2])]) * v.s_.p["stance_w"] / 2
        e = np.linalg.norm(X - np.array([g[:2] + n, g[:2] - n]), axis=1).max()
        return 100 * e, math.degrees(np.abs((Y - g[2] + np.pi) % (2 * np.pi) - np.pi).max()), 100 * np.linalg.norm(X.mean(0) - g[:2])
    for _ in range(500): w.command(v.tick(s)); s = w.step()
    n = 0; t = 0; t0 = None
    while t < 7500 and n < 500:
        w.command(v.tick(s, stance=g)); s = w.step(); t += 1; n = n + 1 if v.placed else 0
        if n == 1: t0 = t
    out = dict(i=i, dist=round(d, 2), placed=n == 500, s=round((t0 or t) / 500, 2), falls=w.falls); e = err(); out.update(cm=round(e[0], 2), deg=round(e[1], 2), mid_cm=round(e[2], 2))
    X0, _ = feet(); b = w.m.body(("robot0_left_wrist_yaw_link", "robot0_right_wrist_yaw_link")[i % 2]).id; a = 2 * math.pi * (i * 5 % 8) / 8
    w.d.xfrc_applied[b, :2] = newtons * math.cos(a), newtons * math.sin(a); steps = 0
    for _ in range(1500): w.command(v.tick(s, stance=g)); s = w.step(); steps += not v.s_.stand[0]
    X1, _ = feet(); e = err(); out.update(pull_moved_cm=round(100 * float(np.linalg.norm(X1 - X0, axis=1).max()), 2), stepped=steps > 0, pull_cm=round(e[0], 2), pull_deg=round(e[1], 2), falls=w.falls)
    out["ok"] = bool(out["placed"] and out["cm"] < 1 and out["deg"] < 1 and not w.falls); out["held"] = bool(not out["stepped"] and out["pull_moved_cm"] < 1 and not w.falls)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("npz", nargs="?", default=HERE + "/walk.npz"); p.add_argument("-n", type=int, default=32); p.add_argument("--jobs", type=int, default=4); p.add_argument("--newtons", type=float, default=15); p.add_argument("--out"); a = p.parse_args()
    with get_context("spawn").Pool(a.jobs) as P: R = P.map(run, [(os.path.abspath(a.npz), i, a.newtons) for i in range(a.n)], chunksize=1)
    for r in R: print(json.dumps(r))
    q = [r for r in R if r["placed"]]; med = lambda k: round(float(np.median([r[k] for r in q])), 2) if q else None
    S = dict(placed=len(q), ok=sum(r["ok"] for r in R), held=sum(r["held"] for r in R), n=len(R), falls=sum(r["falls"] > 0 for r in R), med_cm=med("cm"), max_cm=max([r["cm"] for r in q], default=None), med_deg=med("deg"), max_deg=max([r["deg"] for r in q], default=None), med_s=med("s"), pull_moved=med("pull_moved_cm"))
    print("SUMMARY", json.dumps(S))
    if a.out: json.dump(dict(summary=S, trials=R), open(a.out, "w"), indent=1)
