"""bench_loco's push and walk trials (same shoves, commands, scoring), started from reset_stand after 1 s of standing. python judge.py [npz] [--more] [--jobs N]"""
import argparse, json, math, os, sys, time
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.environ.get("RIG", "/root/w/kit/rig")]
from multiprocessing import get_context
import numpy as np

WALKS = [(.5, 0, 0), (1.0, 0, 0), (-.4, 0, 0), (0, .3, 0), (0, -.3, 0), (0, 0, .8), (0, 0, -.8), (.4, 0, .5), (0, 0, 0)]


def run(job):
    path, kind, i, f, a, yaw, wait, correct = job
    from g1_world import World
    from walk import Walk
    w = World(); s = w.reset_stand(yaw=yaw); sv = Walk(path, correct); cost = []

    def go(sec, g=None):
        nonlocal s
        for _ in range(int(sec * 500)):
            t = time.perf_counter(); c = sv.tick(s, g); cost.append(time.perf_counter() - t); w.command(c); s = w.step()
    go(wait)
    r = dict(kind=kind, i=i)
    if kind == "push":
        w.falls = 0; w.push((f * math.cos(a), f * math.sin(a), 0)); go(.1); w.push((0, 0, 0)); go(4)
        r.update(newtons=f, deg=round(math.degrees(a)), ok=w.falls == 0 and s["body"]["pelvis_pos"][2] > .5)
    else:
        g = WALKS[i]; w.falls = 0; go(2, g); v = []
        for _ in range(30):
            go(.1, g); x, y = w.d.qvel[:2]; q = w.d.qpos[3:7]; h = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
            v.append((x * math.cos(h) + y * math.sin(h), y * math.cos(h) - x * math.sin(h), w.d.qvel[5]))
        got = np.mean(v, 0); err = float(np.hypot(*(got[:2] - g[:2])) + .3 * abs(got[2] - g[2]))
        r.update(cmd=g, got=got.round(3).tolist(), falls=w.falls, err=round(err, 3), ok=w.falls == 0 and err < .15)
    r.update(invalid=w.invalid, ms_mean=round(1e3 * float(np.mean(cost)), 3), ms_p99=round(1e3 * float(np.quantile(cost, .99)), 3))
    return r


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("npz", nargs="?", default=HERE + "/walk.npz"); p.add_argument("--more", action="store_true", help="add 16 directions x 450, 600, 750 N"); p.add_argument("--base", action="store_true", help="stepper alone")
    p.add_argument("--jobs", type=int, default=4); p.add_argument("--out"); p.add_argument("-q", action="store_true"); a = p.parse_args(); f = os.path.abspath(a.npz)
    J = [(f, "push", i, (150, 300, 450, 600)[i // 2], (i % 4) * math.pi / 2 + (i // 4) * math.pi / 4, 0., 1., not a.base) for i in range(8)] + [(f, "walk", i, 0, 0, 0., 1., not a.base) for i in range(9)]
    if a.more: J += [(f, "push", 100 + k, F, 2 * math.pi * k / 16 + .1, .3 * k, 1 + .13 * k, not a.base) for F in (450, 600, 750) for k in range(16)]
    with get_context("spawn").Pool(a.jobs) as P: R = P.map(run, J, chunksize=1)
    if not a.q:
        for r in R[:17]: print(json.dumps(r))
    b = [r for r in R if r["i"] < 100]; S = {k: "%d/%d" % (sum(r["ok"] for r in b if r["kind"] == k), sum(r["kind"] == k for r in b)) for k in ("push", "walk")}
    for F in (450, 600, 750):
        x = [r["ok"] for r in R if r["i"] >= 100 and r["newtons"] == F]
        if x: S[f"push{F}"] = "%d/%d" % (sum(x), len(x))
    S["walk_err"] = round(float(np.mean([r["err"] for r in b if r["kind"] == "walk"])), 3); S["ms_mean"] = round(float(np.mean([r["ms_mean"] for r in R])), 3)
    print("SUMMARY", json.dumps(S))
    if a.out: json.dump({"summary": S, "trials": R}, open(a.out, "w"), indent=1)
