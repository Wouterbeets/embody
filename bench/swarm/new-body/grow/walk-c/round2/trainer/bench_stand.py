"""The rig's own push and walk trials, unchanged except that they begin in World.reset_stand() instead of on the floor,
plus a wider shove test.  python bench_stand.py [--body DIR] [--extra 40] [--force 600] [--out FILE]"""
import argparse, json, math, os, sys
from multiprocessing import get_context
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); RIG = os.environ.get("G1_RIG", os.path.join(HERE, "../kit/rig")); sys.path.insert(0, RIG)
import bench_loco


def official(job):
    import g1_world
    g1_world.World.reset_floor = lambda s, yaw=0., settle=0, xy=(0, 0): s.reset_stand(yaw, xy)
    return bench_loco.run(job)


def shove(job):
    """One shove in a random direction and at a random moment, standing (even) or walking (odd)."""
    body, force, i = job
    import g1_world
    sys.path.insert(0, body); os.chdir(body)
    from servo import Servo
    r = np.random.default_rng(i); w = g1_world.World(); s = w.reset_stand(r.uniform(-3, 3)); sv = Servo(); a = r.uniform(0, 2 * math.pi)
    vel = [0., 0., 0.] if i % 2 == 0 else [r.uniform(-.4, 1), r.uniform(-.3, .3), r.uniform(-.8, .8)]
    t0 = 1000 + int(r.integers(0, 350))
    for t in range(t0 + 2050):
        if t == t0: w.falls = 0; w.push((force * math.cos(a), force * math.sin(a), 0))
        if t == t0 + 50: w.push((0, 0, 0))
        s["goal"] = {"vel": vel}; w.command(sv.tick(s)); s = w.step()
    return {"kind": "shove_stand" if i % 2 == 0 else "shove_walk", "i": i, "newtons": force, "deg": round(math.degrees(a)), "ok": w.falls == 0 and s["body"]["pelvis_pos"][2] > .5}


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--body", default=HERE); a.add_argument("--extra", type=int, default=40); a.add_argument("--first", type=int, default=0); a.add_argument("--force", type=float, default=600); a.add_argument("--only"); a.add_argument("--out"); a.add_argument("--jobs", type=int, default=4); a = a.parse_args()
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ[k] = "1"
    B = os.path.abspath(a.body)
    with get_context("spawn").Pool(a.jobs) as p:
        r1 = p.map_async(official, [(B, *t) for t in bench_loco.trials(["push", "walk"]) if not a.only], chunksize=1); r2 = p.map_async(shove, [(B, a.force, i) for i in range(a.first, a.first + a.extra) if not a.only or (i % 2 == 1) == (a.only == "walk")], chunksize=1)
        res = r1.get() + r2.get()
    for r in res:
        if r["kind"] == "walk" or (r["kind"] == "push"): print(json.dumps({k: v for k, v in r.items() if k not in ("drift", "invalid", "tick_ms_p99")}))
    s = {k: "%d/%d" % (sum(r["ok"] for r in res if r["kind"] == k), sum(r["kind"] == k for r in res)) for k in dict.fromkeys(r["kind"] for r in res)}
    print("SUMMARY", json.dumps(s))
    if a.out: json.dump({"summary": s, "start": "reset_stand", "trials": res}, open(a.out, "w"), indent=1)
