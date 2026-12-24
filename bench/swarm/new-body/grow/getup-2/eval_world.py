"""Fresh trials in the judged world, never used for training or the bench.  python eval_world.py BODY [--per 40] [--jobs 2] [--seed 90000]

open     supine, any heading, nudged            counter  supine, one or two random boxes 0.32 to 0.62 m off
wedged   supine, box 0.23 to 0.32 m off the side, often a second one   fallen   limp drops from random poses, open floor
front    supine, counter front 0.70 to 0.90 m ahead of the pelvis, soles at or near it
Success is the bench's (1 s of calm within 10 s; 20 s beside furniture), then 3 more seconds without a fall ("kept"). "clean" also means it never sank back after first rising.
"""
import argparse, json, math, os, sys, tempfile
from multiprocessing import get_context
import numpy as np
RIG = os.environ.get("RIG", os.path.abspath("../kit/rig")); sys.path.insert(0, RIG)
RATED = np.array([32, 20, 32, 20, 37, 37] * 2 + [32, 37, 37] + [37, 37, 37, 37, 37, 22, 22] * 2, float)   # rad/s, G1 data sheet values as I remember them


def scene(kind, rng):
    if kind in ("open", "fallen"): return []
    if kind == "front": return [(.3 + rng.uniform(.70, .90), rng.uniform(-1.3, 1.3), .45, .3, 1.2, .45)]
    lo, hi = (.32, .62) if kind == "counter" else (.23, .32)
    side = rng.choice([-1, 1]); two = rng.random() < .5; b = []
    b.append((rng.uniform(-.3, .8), side * (.3 + rng.uniform(lo, hi)), .45, 1.2, .3, .45))
    if two:
        w = rng.integers(3)
        if w == 0: b.append((rng.uniform(-.3, .8), -side * (.3 + rng.uniform(.4, .7)), .45, 1.2, .3, .45))
        if w == 1: b.append((-.3 - rng.uniform(.68, .9), 0, .45, .3, 1.2, .45))
        if w == 2: b.append((.3 + rng.uniform(.98, 1.25), 0, .45, .3, 1.2, .45))
    return b


def run(job):
    body, kind, seed, lidar = job
    from g1_world import World, build_model, Q_INIT, QMIN, QMAX
    os.environ["SELF_HOME"] = tempfile.mkdtemp(); body = os.path.abspath(body); sys.path.insert(0, body)
    from servo import Servo
    rng = np.random.default_rng(seed); boxes = scene(kind, rng); w = World(build_model(boxes))
    if kind == "fallen":
        quat = rng.normal(size=4); quat /= np.linalg.norm(quat); q = Q_INIT.copy(); q[:29] += rng.normal(0, .5, 29)
        w._reset(rng.uniform(.5, .9), quat, np.clip(q, QMIN, QMAX)); w.kd[:] = 1.0
        for _ in range(600): s = w.step()
    else:
        s = w.reset_floor(yaw=rng.uniform(-math.pi, math.pi) if not boxes else rng.normal(0, .04))
        w.d.qvel[w.va[:29]] = rng.normal(0, 2, 29) if not boxes else rng.normal(0, 1, 29)
        for _ in range(int(rng.integers(50, 300))): s = w.step()
    w.invalid = w.falls = 0; n0, calm, up, sv, fast, mir = w.tick, 0, None, Servo(), 0.0, False
    late = ring = None
    from train_getup import rays
    flat = np.array([[[b[0], b[1], b[3], b[4]] for b in boxes]]) if boxes else np.zeros((1, 0, 4))

    def look():
        nonlocal late, ring
        if lidar and w.tick % 50 == 0 or (lidar and late is None):
            late, ring = ring, rays(w.d.qpos[None, 3:7], w.d.qpos[None, :2], flat)[0].tolist()
        if late: s["around"] = late
    limit = 20 if boxes else 10
    while (w.tick - n0) < limit * 500 and up is None:
        look(); w.command(sv.tick(s)); s = w.step(); b = s["body"]
        calm = calm + 1 if b["pelvis_pos"][2] > .66 and b["upright"] > .92 and b["valid"] else 0
        fast = max(fast, float((np.abs(s["motors"]["dq"][:29]) / RATED).max())); mir |= getattr(sv.getup, "mirrored", False)
        if calm == 500: up = (w.tick - n0) / 500
    before, w.falls = w.falls, 0
    if up is not None:
        for _ in range(1500): look(); w.command(sv.tick(s)); s = w.step()
    return dict(kind=kind, seed=seed, up_s=up, kept=up is not None and w.falls == 0, falls_after=w.falls, clean=up is not None and before + w.falls == 0, invalid=w.invalid, peak_speed=round(fast, 2), mirrored=bool(mir), done=bool(sv.getup.done(s)), boxes=np.round(boxes, 2).tolist())


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("body"); a.add_argument("--per", type=int, default=40); a.add_argument("--jobs", type=int, default=2)
    a.add_argument("--seed", type=int, default=90000); a.add_argument("--kinds", default="open,counter,wedged,front,fallen"); a.add_argument("--lidar", action="store_true", help="give the body a perfect 10 Hz obstacle ring, one frame late"); a.add_argument("--out"); a = a.parse_args()
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ[k] = "1"
    kinds = a.kinds.split(","); jobs = [(a.body, k, a.seed + 1000 * j + i, a.lidar) for i in range(a.per) for j, k in enumerate(kinds)]
    with get_context("spawn").Pool(a.jobs) as p: res = p.map(run, jobs, chunksize=2)
    for k in kinds:
        r = [x for x in res if x["kind"] == k]; u = [x["up_s"] for x in r if x["up_s"]]
        print(f"{k:8} up {len(u)}/{len(r)} kept {sum(x['kept'] for x in r)}/{len(r)} clean {sum(x['clean'] for x in r)}/{len(r)}  time median {np.median(u) if u else 0:.2f} p90 {np.quantile(u,.9) if u else 0:.2f} max {max(u, default=0):.2f}  first try (<2.5 s) {sum(t < 2.5 for t in u)}  mirrored {sum(x['mirrored'] for x in r)}  invalid {sum(x['invalid'] for x in r)}  peak speed/rated median {np.median([x['peak_speed'] for x in r]):.2f} max {max(x['peak_speed'] for x in r):.2f}")
    if a.out: json.dump(res, open(a.out, "w"), indent=1)
