"""Walking and shoves in the judged world while a stand-in reach moves waist and arms.
python bench_arms.py --body DIR [--first 0] [--n 60] [--force 600] [--out FILE]
arm_stand, arm_walk: one shove, as in bench_stand.shove.   arm_track: 6 s of a random command without a shove; error over the last 4 s as in bench_loco."""
import argparse, json, math, os, sys
from multiprocessing import get_context
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); RIG = os.environ.get("G1_RIG", os.path.join(HERE, "../kit/rig")); sys.path.insert(0, RIG)
REST = np.array([0, 0, 0, .2, .2, 0, .6, .2, -.2, 0, .6])
LO = np.array([-.6, -.15, -.15, -2.0, -.05, -.6, -.6, -2.0, -1.2, -.6, -.6]); HI = np.array([.6, .15, .40, .8, 1.2, .6, 1.5, .8, .05, .6, 1.5])


def run(job):
    body, force, kind, i = job
    from g1_world import World
    os.chdir(body); sys.path.insert(0, body)
    from walk import Walk
    r = np.random.default_rng(i); w = World(); s = w.reset_stand(r.uniform(-3, 3)); walk = Walk(); arms, goal, left = REST.copy(), REST.copy(), 0
    vel = [0., 0., 0.] if kind == "arm_stand" else [r.uniform(-.4, 1), r.uniform(-.3, .3), r.uniform(-.8, .8)]
    a, t0, V = r.uniform(0, 2 * math.pi), 1500 + int(r.integers(0, 350)), []
    end = 3500 if kind == "arm_track" else t0 + 2050
    for t in range(end):
        if t == 500: w.falls = 0
        if t >= 250 and t % 10 == 0:
            left -= 1
            if left <= 0: goal = np.where(r.random(11) < .3, REST, r.uniform(LO, HI)); left = int(r.integers(25, 150))
            arms = arms + np.clip(goal - arms, -.03, .03)
        if kind != "arm_track":
            if t == t0: w.push((force * math.cos(a), force * math.sin(a), 0))
            if t == t0 + 50: w.push((0, 0, 0))
        w.command(walk.tick(s, vel, arms)); s = w.step()
        if t >= 1500:
            x, y = w.d.qvel[:2]; q = w.d.qpos[3:7]; h = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
            V.append((x * math.cos(h) + y * math.sin(h), y * math.cos(h) - x * math.sin(h), w.d.qvel[5]))
    up = w.falls == 0 and s["body"]["pelvis_pos"][2] > .5
    g = np.mean(V, 0); err = float(np.hypot(*(g[:2] - vel[:2])) + .3 * abs(g[2] - vel[2]))
    return {"kind": kind, "i": i, "ok": up and (kind != "arm_track" or err < .15), "up": up, "err": round(err, 3)}


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--body", required=True); a.add_argument("--first", type=int, default=0); a.add_argument("--n", type=int, default=60)
    a.add_argument("--force", type=float, default=600); a.add_argument("--jobs", type=int, default=4); a.add_argument("--out"); a = a.parse_args()
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ[k] = "1"
    kinds = ("arm_stand", "arm_walk", "arm_track")
    with get_context("spawn").Pool(a.jobs) as p: res = p.map(run, [(os.path.abspath(a.body), a.force, k, i) for i in range(a.first, a.first + a.n) for k in kinds], chunksize=2)
    s = {k: "%d/%d" % (sum(r["ok"] for r in res if r["kind"] == k), a.n) for k in kinds}
    s["track_falls"] = sum(not r["up"] for r in res if r["kind"] == "arm_track"); s["track_err"] = round(float(np.mean([r["err"] for r in res if r["kind"] == "arm_track" and r["up"]] or [9])), 3)
    print("SUMMARY", json.dumps(s))
    if a.out: json.dump({"summary": s, "trials": res}, open(a.out, "w"), indent=1)
