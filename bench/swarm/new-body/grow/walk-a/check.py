"""My quick judge: bench_loco's push and walk rules in the real World, but from reset_stand.  python check.py [--w walk.npz] [--push full] [--jobs 4]"""
import os
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
import argparse, json, math, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, HERE + "/rig"]
WALKS = [(.5, 0, 0), (1.0, 0, 0), (-.4, 0, 0), (0, .3, 0), (0, -.3, 0), (0, 0, .8), (0, 0, -.8), (.4, 0, .5), (0, 0, 0)]
MORE = [(-.5, 0, 0), (0, .4, 0), (0, -.4, 0), (0, 0, 1.0), (0, 0, -1.0), (.2, 0, 0), (0, .1, 0), (0, 0, .2), (.7, .2, -.4), (-.3, -.2, .5), (1.0, 0, .5), (.1, 0, 0)]


def run(j):
    path, kind, a = j
    from g1_world import World; from walk import Walk
    w = World(); s = w.reset_stand(yaw=a.get("yaw", 0)); sv = Walk(path); cost = []

    def go(sec, g=(0, 0, 0)):
        nonlocal s
        for _ in range(int(sec * 500)):
            t = time.perf_counter(); c = sv.tick(s, g); cost.append(time.perf_counter() - t); w.command(c); s = w.step()
    g = a.get("cmd", (0, 0, 0)); w.falls = 0
    if kind == "push":
        go(a.get("wait", 2.0), g); f, d = a["n"], math.radians(a["deg"]) + a.get("yaw", 0); q0 = w.d.qpos[:2].copy()
        w.push((f * math.cos(d), f * math.sin(d), 0)); go(.1, g); w.push((0, 0, 0)); go(4, g)
        r = dict(n=f, deg=a["deg"], ok=w.falls == 0 and w.d.qpos[2] > .5, moved=float(np.linalg.norm(w.d.qpos[:2] - q0)))
    else:
        go(2); go(2, g); v = []; p0 = w.d.qpos[:2].copy()
        for _ in range(a.get("n", 30)):
            go(.1, g); x, y = w.d.qvel[:2]; q = w.d.qpos[3:7]; h = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
            v.append((x * math.cos(h) + y * math.sin(h), y * math.cos(h) - x * math.sin(h), w.d.qvel[5]))
        got = np.mean(v, 0); err = float(np.hypot(*(got[:2] - g[:2])) + .3 * abs(got[2] - g[2]))
        r = dict(cmd=g, got=got.round(3).tolist(), err=round(err, 3), drift=round(float(np.linalg.norm(w.d.qpos[:2] - p0)), 3), falls=w.falls, ok=w.falls == 0 and err < .15)
    return dict(kind=kind, **r, wrist=round(float(w.d.qpos[2]), 3), invalid=w.invalid, ms=round(1e3 * float(np.mean(cost)), 3))


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--w", default=HERE + "/walk.npz"); a.add_argument("--full", action="store_true"); a.add_argument("--jobs", type=int, default=4); a.add_argument("--out"); a = a.parse_args()
    J = [(a.w, "walk", dict(cmd=c)) for c in WALKS]
    J += [(a.w, "push", dict(n=(150, 300, 450, 600)[i // 2], deg=(i % 4) * 90 + (i // 4) * 45)) for i in range(8)]
    if a.full:
        J += [(a.w, "walk2", dict(cmd=c)) for c in MORE] + [(a.w, "stand30", dict(cmd=(0, 0, 0), n=300))]
        J += [(a.w, "push%d" % f, dict(n=f, deg=d, wait=1.5 + .13 * k)) for f in (300, 400, 500, 600) for k, d in enumerate(range(0, 360, 45))]
        J = [(p, k if not k.startswith("push") else "push", x) for p, k, x in J]
        J += [(a.w, "push", dict(n=300, deg=d, cmd=c, wait=3 + .1 * k)) for c in ((.5, 0, 0), (0, .3, 0)) for k, d in enumerate(range(0, 360, 45))]
    from multiprocessing import get_context
    with get_context("spawn").Pool(a.jobs) as p: res = p.map(run, J, chunksize=1)
    for r in res:
        if r["kind"] != "push": print(json.dumps(r))
    tab = {}
    for (_, k, x), r in zip(J, res):
        if k == "push": tab.setdefault(("walking" if x.get("cmd") else "standing") + " %d N" % r["n"], []).append((r["deg"], bool(r["ok"])))
    for k, v in tab.items(): print(k, "%d/%d" % (sum(o for _, o in v), len(v)), "fell at", [d for d, o in v if not o])
    w = [r for r in res if r["kind"] == "walk"]; b = [r for r in res if r["kind"] == "push"][:8]
    print("SUMMARY walk %d/9 mean err %.3f | bench pushes %d/8 | falls while walking %d | ms %.3f" % (sum(r["ok"] for r in w), np.mean([r["err"] for r in w]), sum(r["ok"] for r in b), sum(r.get("falls", 0) for r in res), np.mean([r["ms"] for r in res])))
    if a.out: json.dump(res, open(a.out, "w"), indent=1)
