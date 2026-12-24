"""Score a throwing event with the betting loop.

    ~/tv/bin/python referee.py distance --seeds 1000:1010 --out results/distance.json --video 1000
    events: distance, javelin (overhand), javelin_under (one throw a seed), aim (six throws a seed)
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import argparse
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "kit")]
from aim import targets
from body import Body
from embody import Loop
from swing import SECTOR, load

TICK = 20                               # one decision every 20 ms
SPEED, ANGLE, NEAR = .5, 5., dict(distance=1.0, aim=.25, javelin=1.0, javelin_under=1.0)


def film(T, frames, target):
    m, d = T.m, T.d
    R = mujoco.Renderer(m, 540, 960)
    cam = mujoco.MjvCamera(); cam.elevation = -9
    look, trail = [None], []

    def shot(out):
        # side on, close to the robot until the release, then wide enough for robot and object, still once it has landed
        far = 0.0 if not out.out else max(0.0, d.qpos[T.g.oq] if not out.landed else out.land[0])
        want = np.array([-.2 + .5 * far, 2.6 + 1.02 * far, 115 - 1.2 * min(far, 15)])
        look[0] = want if look[0] is None else look[0] + .12 * (want - look[0])
        cam.lookat[:] = [look[0][0], 0, .85 + .05 * look[0][1]]; cam.distance, cam.azimuth = look[0][1:]
        R.update_scene(d, cam)
        s = R.scene; s.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0
        marks = [(mujoco.mjtGeom.mjGEOM_BOX, [.015, 3, .002], [0, 0, .002], [1, 1, 1, 1])]
        if target is not None:
            marks += [(mujoco.mjtGeom.mjGEOM_CYLINDER, [r, .002, 0], [*target, h], c) for r, h, c in
                      ((.5, .002, [1, 1, 1, 1]), (.25, .004, [.85, .2, .2, 1]), (.1, .006, [1, 1, 1, 1]))]
        else:
            marks += [(mujoco.mjtGeom.mjGEOM_BOX, [.02 if k % 5 else .05, k * SECTOR, .002], [k, 0, .002], [1, 1, 1, .8]) for k in range(1, 31)]
        if out.out:                     # drawn on the film only: the path of the object, thick enough to see from far away
            if not out.landed: trail.append(d.qpos[T.g.oq:T.g.oq + 3].copy())
            marks += [(mujoco.mjtGeom.mjGEOM_SPHERE, [.0035 * look[0][1]] * 3, q, [1, .85, .1, 1]) for q in trail]
        for ty, size, pos, c in marks:
            if s.ngeom < s.maxgeom:
                mujoco.mjv_initGeom(s.geoms[s.ngeom], ty, np.array(size, float), np.array(pos, float), np.eye(3).ravel(), np.array(c, float))
                s.ngeom += 1
        frames.append(R.render())
    return shot


def episode(a):
    event, seed, video = a
    kind = "javelin" if event.startswith("jav") else "ball"
    T, f = load(event, HERE); body = Body(T, event, f); g, d = T.g, T.d
    goals = targets(np.random.default_rng(seed)) if event == "aim" else [None]
    throws, bets, wakes, frames = [], [], [], []
    loop = Loop()
    for n, goal in enumerate(goals):
        target = None if goal is None else np.array([goal[0] * math.cos(goal[1]), goal[0] * math.sin(goal[1])])
        x, kw = body.plan(target)
        want, state, count = body.want, {}, [0]
        shot = film(T, frames, target) if video else None

        def facts(out, t):
            w, a, b, c = d.qpos[g.root + 3:g.root + 7]
            f = dict(subject=f"{seed}.{n}", phase="ready", up=bool(1 - 2 * (a * a + b * b) > .7 and d.qpos[g.root + 2] > .5))
            if t >= .75: f["phase"] = "swing"
            if body.hand is not None:
                p, v = body.hand
                f.update(phase="flight", speed_ok=bool(abs(np.linalg.norm(v) - want["speed"]) < SPEED),
                         angle_ok=bool(abs(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))) - want["angle"]) < ANGLE))
            if out.landed:
                f.update(phase="down", near=bool(np.linalg.norm(np.array(out.land[:2]) - state["call"]) < NEAR[event]),
                         still=bool(t > out.t_land + 1.9))
            return f

        def propose(s):
            if s["phase"] == "ready":
                return {"wind": dict(act="wind", expect={"phase": "swing", "up": True}, within=40)}
            if s["phase"] == "swing":
                return {"release": dict(act="release", expect={"phase": "flight", "speed_ok": True, "angle_ok": True}, within=60)}
            if s["phase"] == "flight":
                return {"land": dict(act="watch", expect={"phase": "down", "near": True}, until={"phase": "down"}, within=150)}
            return None if s["still"] else {"stand": dict(act="stand", expect={"still": True, "up": True}, within=110)}

        def hook(_, t, out):
            i = count[0]; count[0] += 1
            body.watch(t, out.rel)
            if body.hand is not None and "call" not in state:
                state["call"] = target if target is not None else body.predict()
            if i % TICK == 0:
                s = facts(out, t); k = loop.tick(s, propose)
                if k["result"]:
                    row = dict(throw=n, t=round(t, 2), **k["result"]); bets.append(row)
                    if not k["result"]["kept"]:
                        p, v = body.hand if body.hand else (np.zeros(3), np.zeros(3))
                        wakes.append(dict(seed=seed, **row, facts=s, want={q: np.round(z, 2).tolist() for q, z in want.items()},
                                          release_v=np.round(v, 2).tolist(), call=np.round(state.get("call", [0, 0]), 2).tolist(),
                                          landed=np.round(out.land[:2], 2).tolist() if out.landed else None))
            if shot and i % 25 == 0: shot(out)

        r = T.play(x, seed=seed, throw=n, end=6, hook=hook, after=2.0, **kw)
        L = r["land"] if r["land"] is not None else np.array([0., 0., 0.])
        row = dict(landed=np.round(L[:2], 3).tolist(), foul=bool(r["foul"]), fall=bool(r["fall"]), toe=round(float(r["line"]), 3), overspeed=round(float(r["overspeed"]), 3),
                   release=dict(t=round(float(r["out"][0]), 3), v=np.round(r["out"][2], 2).tolist(), speed=round(float(np.linalg.norm(r["out"][2])), 2),
                                height=round(float(r["out"][1][2]), 2)) if r["out"] else None,
                   called=np.round(state.get("call", [0, 0]), 3).tolist())
        ok = r["land"] is not None and r["overspeed"] <= 1.05 and not r["foul"] and not r["fall"]
        if target is None:
            ok = ok and abs(L[1]) <= SECTOR * L[0]
            if kind == "javelin":
                row["point_first"], row["attack"] = bool(r["axis"][2] < 0), round(math.degrees(r["attack"]), 1)
                ok = ok and row["point_first"] and row["attack"] < 90
            row["metres"] = round(float(L[0]), 3) if ok else 0.0
        else:
            row.update(target=np.round(target, 3).tolist(), error=round(float(np.linalg.norm(L[:2] - target)), 3))
            body.learn(L[:2])
        row["valid"] = bool(ok); throws.append(row)
    if video:
        import imageio
        imageio.mimwrite(video, frames, fps=40, macro_block_size=1, quality=7)
    return dict(seed=seed, throws=throws, bets=bets, wakes=wakes)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("event", choices=["distance", "aim", "javelin", "javelin_under"]); p.add_argument("--seeds", default="0:10")
    p.add_argument("--out"); p.add_argument("--video", type=int, nargs="*", default=[]); p.add_argument("--procs", type=int, default=4)
    a = p.parse_args()
    lo, hi = map(int, a.seeds.split(":"))
    out = Path(a.out or f"/tmp/{a.event}.json"); out.parent.mkdir(parents=True, exist_ok=True)
    jobs = [(a.event, s, str(out.with_name(f"{a.event}-{s}.mp4")) if s in a.video else None) for s in range(lo, hi)]
    with Pool(a.procs) as pool:
        R = pool.map(episode, jobs, chunksize=1)
    th = [t for r in R for t in r["throws"]]
    top = dict(event=a.event, seeds=a.seeds, throws=len(th), valid=sum(t["valid"] for t in th), fouls=sum(t["foul"] for t in th), falls=sum(t["fall"] for t in th),
               overspeeds=sum(t["overspeed"] > 1.05 for t in th))
    if a.event == "aim":
        e = np.array([t["error"] for t in th]); v = np.array([t["valid"] for t in th])
        top.update(mean_error=round(float(e.mean()), 3), median_error=round(float(np.median(e)), 3), worst=round(float(e.max()), 3),
                   **{f"hits_{int(100 * r)}cm": int((v & (e <= r)).sum()) for r in (.1, .25, .5)})
    else:
        k = np.array([t["metres"] for t in th])
        top.update(mean=round(float(k.mean()), 2), sd=round(float(k.std()), 2), best=round(float(k.max()), 2), worst=round(float(k.min()), 2))
    b = [x for r in R for x in r["bets"]]
    top["bets"] = {i: [sum(x["kept"] for x in b if x["id"] == i), sum(not x["kept"] for x in b if x["id"] == i)] for i in ("wind", "release", "land", "stand")}
    print(json.dumps(top))
    with out.with_name(f"{a.event}-wakes.jsonl").open("w") as f:
        f.writelines(json.dumps(w) + "\n" for r in R for w in r.pop("wakes"))
    for r in R: r.pop("bets")
    out.write_text(json.dumps(dict(**top, runs=R), indent=1) + "\n")
