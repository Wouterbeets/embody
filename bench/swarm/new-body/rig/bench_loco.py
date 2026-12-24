"""Fixed locomotion trials in the judged world.  python bench_loco.py --body DIR [--only getup,counter,front,push,walk] [--jobs 4] [--out FILE]

getup    12 starts flat on the back, turned and nudged. Success: pelvis over 0.66 m and upright over 0.92 for 1 s, within 10 s.
counter   8 starts beside a counter or in a corner. Same rule, 20 s.
front    12 starts with a counter front 0.72 to 0.86 m ahead of the pelvis, so the soles touch it, as in most real kitchens. 20 s, and
          no fall after first rising, because in a kitchen that costs a scored fall.
push      8 shoves of 0.1 s at chest height while standing, 150 to 600 N from eight sides. Success: never fallen for 4 s.
walk      9 commands of 5 s from standing. Reports speed reached in the last 3 s, and falls.
Every trial starts on the floor and first has to stand up, as in the kitchen.
"""
import argparse, json, math, os, sys, tempfile, time
from multiprocessing import get_context
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

COUNTERS = [[(.5, .75, .45, 1.2, .3, .45)], [(.5, -.75, .45, 1.2, .3, .45)], [(-1.0, 0, .45, .3, 1.2, .45)], [(1.35, 0, .45, .3, 1.2, .45)],
            [(.5, .7, .45, 1.2, .3, .45), (-1.0, 0, .45, .3, 1.2, .45)], [(.5, -.7, .45, 1.2, .3, .45), (1.35, 0, .45, .3, 1.2, .45)],
            [(.5, .8, .45, 1.2, .3, .45), (.5, -.8, .45, 1.2, .3, .45)], [(.3, .62, .45, .4, .2, .45)]]
FRONTS = [(.72 + .14 * (k % 6) / 5, (0, .35)[k // 6]) for k in range(12)]   # metres ahead, sideways shift of the counter
WALKS = [(.5, 0, 0), (1.0, 0, 0), (-.4, 0, 0), (0, .3, 0), (0, -.3, 0), (0, 0, .8), (0, 0, -.8), (.4, 0, .5), (0, 0, 0)]


def trials(only):
    t = [("getup", i) for i in range(12)] + [("counter", i) for i in range(8)] + [("front", i) for i in range(12)] + [("push", i) for i in range(8)] + [("walk", i) for i in range(9)]
    return [x for x in t if x[0] in only]


def run(job):
    body, kind, i = job
    from g1_world import World, build_model
    import mujoco
    os.environ["SELF_HOME"] = tempfile.mkdtemp(); os.environ["G1_SPEC"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spec.json")
    os.chdir(body); sys.path.insert(0, body)
    from servo import Servo
    rng = np.random.default_rng(1000 + i)
    w = World(build_model(COUNTERS[i] if kind == "counter" else [(FRONTS[i][0] + .3, FRONTS[i][1] * 3, .45, .3, 1.2, .45)] if kind == "front" else ()))
    s = w.reset_floor(yaw=0.0 if kind in ("counter", "front") else i * math.pi / 6)
    if kind == "getup" and i:
        w.d.qvel[w.va[:29]] = rng.normal(0, 2.0, 29)
        for _ in range(250): s = w.step()
    sv, cost, calm, up_at = Servo(), [], 0, None
    n0 = w.tick

    def go(seconds, goal=None, stop=None):
        nonlocal s, calm, up_at
        for _ in range(int(seconds * 500)):
            if goal is not None: s["goal"] = {"vel": list(goal)}
            t = time.perf_counter(); c = sv.tick(s); cost.append(time.perf_counter() - t)
            if c: w.command(c)
            s = w.step()
            b = s["body"]
            calm = calm + 1 if b["pelvis_pos"][2] > .66 and b["upright"] > .92 and b["valid"] else 0
            if up_at is None and calm == 500: up_at = (w.tick - n0) / 500
            if stop and stop(): break
    go(20 if kind in ("counter", "front") else 10, stop=lambda: up_at is not None)
    r = {"kind": kind, "i": i, "up_s": up_at, "ok": up_at is not None}
    if kind == "front": go(3); r.update(gap=round(FRONTS[i][0], 3), falls=w.falls, ok=up_at is not None and w.falls == 0)
    if kind in ("push", "walk") and up_at is None: r["ok"] = False
    elif kind == "push":
        f, a = (150, 300, 450, 600)[i // 2], (i % 4) * math.pi / 2 + (i // 4) * math.pi / 4
        w.falls = 0; w.push((f * math.cos(a), f * math.sin(a), 0)); go(.1); w.push((0, 0, 0)); go(4)
        r.update(newtons=f, deg=round(math.degrees(a)), ok=w.falls == 0 and s["body"]["pelvis_pos"][2] > .5)
    elif kind == "walk":
        g = WALKS[i]; w.falls = 0; go(2, g); v = []
        p0 = w.d.qpos[:2].copy()
        for _ in range(30):
            go(.1, g); x, y = w.d.qvel[:2]; q = w.d.qpos[3:7]
            h = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
            v.append((x * math.cos(h) + y * math.sin(h), y * math.cos(h) - x * math.sin(h), w.d.qvel[5]))
        got = np.mean(v, 0)
        err = float(np.hypot(*(got[:2] - g[:2])) + .3 * abs(got[2] - g[2]))
        r.update(cmd=g, got=got.round(3).tolist(), drift=round(float(np.linalg.norm(w.d.qpos[:2] - p0)), 3), falls=w.falls, err=round(err, 3), ok=w.falls == 0 and err < .15)
    r.update(invalid=w.invalid, tick_ms_p50=round(1e3 * float(np.median(cost)), 3), tick_ms_p99=round(1e3 * float(np.quantile(cost, .99)), 3))
    return r


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--body", required=True); a.add_argument("--only", default="getup,counter,front,push,walk")
    a.add_argument("--jobs", type=int, default=4); a.add_argument("--out"); a = a.parse_args()
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ[k] = "1"
    jobs = [(os.path.abspath(a.body), *t) for t in trials(a.only.split(","))]
    with get_context("spawn").Pool(a.jobs, maxtasksperchild=1) as p: res = p.map(run, jobs, chunksize=1)
    for r in res: print(json.dumps(r))
    s = {k: "%d/%d" % (sum(r["ok"] for r in res if r["kind"] == k), sum(r["kind"] == k for r in res)) for k in dict.fromkeys(r["kind"] for r in res)}
    ups = [r["up_s"] for r in res if r["up_s"]]; s["median_up_s"] = round(float(np.median(ups)), 2) if ups else None
    print("SUMMARY", json.dumps(s))
    if a.out: json.dump({"summary": s, "trials": res}, open(a.out, "w"), indent=1)
