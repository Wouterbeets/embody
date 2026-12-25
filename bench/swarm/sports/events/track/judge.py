"""Referee for the four events. Rules: README.md. Full robot model, 2 ms physics, one process per attempt.

    ~/hb/bin/python events/track/judge.py sprint|standing|running|high [--seeds 0:10] [--video 3] [--out DIR]
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "kit")]
import numpy as np

LANE, RUNUP, BAR = 0.61, 40.0, 15.0


def stripe(x, y, a, b, rgba=".95 .95 .95 1"):
    return f'<geom type="box" pos="{x} {y} .0005" size="{a} {b} .0005" contype="0" conaffinity="0" rgba="{rgba}"/>'


def arena(event, height):
    if event == "sprint":
        return "".join(stripe(50, s * (LANE + .025), 55, .025) for s in (-1, 1)) + \
               "".join(stripe(x, 0, .025, LANE, "1 .85 .2 1" if x in (0, 100) else ".95 .95 .95 .6") for x in range(0, 101, 10))
    if event == "high":
        pegs = "".join(f'<geom type="box" pos="0 {s * 1.96} {height - .035}" size=".02 .06 .005" rgba=".3 .3 .3 1"/>'
                       f'<geom type="cylinder" pos="0 {s * 2.06} {height / 2 + .1}" size=".02 {height / 2 + .1}" rgba=".3 .3 .3 1"/>' for s in (-1, 1))
        # the 2 kg bar of the rules, its top at `height`; as in athletics its round tube ends in flat pieces that lie on the pegs
        ends = "".join(f'<geom type="box" pos="0 {s * 1.95} 0" size=".015 .05 .015" mass=".02" friction=".6 .005 .0001" rgba=".95 .75 .1 1"/>' for s in (-1, 1))
        return pegs + f'<body name="prop0" pos="0 0 {height - .015}"><joint type="free" armature=".001"/><geom name="prop0" type="cylinder" euler="1.5707963 0 0" ' \
                      f'size=".015 1.9" mass="1.96" friction=".6 .005 .0001" rgba=".95 .75 .1 1"/>{ends}</body>'
    marks = "".join(stripe(x / 2, 0, .008, .5, ".95 .95 .95 .8") for x in range(1, 13))
    return stripe(.05, 0, .05, .61, "1 .85 .2 1") + marks


def attempt(job):
    event, seed, height, video = job
    if video:
        os.environ["MUJOCO_GL"] = "osmesa"
    import mujoco
    from body import Skills, World
    from embody import Loop
    World.ARENA = arena(event, height)
    ev = World(1, seed * 101 + int(round(height * 100)), train=False)
    ev.place(event, height)
    d, m = ev.d[0], ev.m
    sk, loop, t0 = Skills(ev, event), Loop(), time.time()
    rows, wakes, frames, act, res = [], [], [], None, {"result": None, "why": ""}
    vid = cam = None
    if video:
        vid, cam = mujoco.Renderer(m, 540, 960), mujoco.MjvCamera()
        cam.distance, cam.azimuth, cam.elevation = (4.5, 90, -8) if event == "sprint" else (3.6, 90, -6)
    over, end, clock, fell, peak, top, trail = False, None, 0.0, False, 0.0, 0.0, []
    limit = {"sprint": 60, "standing": 8, "running": 25, "high": 20}[event]
    bar, above = m.body("prop0").id if event == "high" else None, True
    while not over:
        facts = sk.facts()
        tick = loop.tick(facts, sk.propose)
        if tick["result"]:
            rows.append({"t": round(clock, 2), **tick["result"]})
        if tick["wake"] == "miss":
            wakes.append({"event": event, "seed": seed, "t": round(clock, 2), "bet": tick["result"], "facts": facts, "last": trail[-5:]})
        if tick["bet"]:
            act = tick["bet"]["act"]
        ev.step(sk.act(act))
        clock += 0.02
        x, v = float(ev.qpos[0, 0]), float(ev.qvel[0, 0])
        trail.append([round(z, 2) for z in (clock, x, v, ev.qpos[0, 2], ev.qvel[0, 2])])
        if bar:                                                        # over the bar and between its posts, not under or around it
            p = d.xpos[1:31][np.abs(d.xpos[1:31, 0]) < .06]
            above &= bool((p[:, 2] > height - .03).all() and (np.abs(p[:, 1]) < 1.95).all())
        peak, top = max(peak, ev.info[0, 6]), max(top, v)
        down = bool(ev.fallen()[0] or ev.info[0, 4])                   # anything but a foot on the ground is a fall
        if event == "sprint" and res["result"] is None:
            out = np.abs(ev.feet[0, :, 1]).max() > LANE
            if down or out:
                res["why"], over = f"{'fell' if down else 'left the lane'} at {x:.1f} m", True
            elif d.xpos[m.body("torso_link").id, 0] >= 100:
                res["result"], end = round(clock, 2), clock + 4
        if event in ("standing", "running") and ev.landed[0] and end is None:
            end, res["takeoff"], res["feet"] = clock + 2, float(ev.takeoff[0]), int(ev.last_foot[0].sum())
            res["foot_lag_ms"] = round(20 * abs(ev.seen[0, 0] - ev.seen[0, 1]))
        if event == "high" and end is None and (ev.landed[0] or down):
            end = clock + 2
        fell |= down
        over |= clock > limit or (end is not None and clock >= end)
        if vid and round(clock * 50) % 2 == 0:
            cam.lookat[:] = [x, 0, 0.75]
            vid.update_scene(d, cam)
            frames.append(vid.render())
    if event in ("standing", "running"):
        if not ev.landed[0]:
            res["why"] = "no jump"
        elif event == "running" and res["feet"] != 1:
            res["why"] = "left the ground from two feet"
        elif event == "standing" and res["foot_lag_ms"] > 20:
            res["why"] = "left the ground from one foot"
        else:
            res["result"] = round(float(ev.distance()[0]), 3)
    if event == "high":
        lies = abs(d.xpos[bar, 2] - (height - .015)) < .01 and abs(d.xpos[bar, 0]) < .03
        beyond = bool(ev.landed[0]) and d.xpos[1:31, 0].min() > .03 if x > 0 else False
        res["result"] = bool(lies and beyond and above and int(ev.last_foot[0].sum()) == 1)
        res["feet"] = int(ev.last_foot[0].sum())
        res["why"] = "" if res["result"] else "bar down" if not lies else "did not pass" if not beyond else "not over the bar" if not above else "two feet"
    if any(w.number for w in d.warning):                               # MuJoCo restarts a world that blows up: never a result
        res["result"], res["why"] = False if event == "high" else None, "simulation unstable"
    if frames:
        vid.close()
        import imageio
        imageio.mimwrite(video, frames, fps=25, macro_block_size=1, quality=7)
    kept = sum(r["kept"] for r in rows)
    return {"seed": seed, "height": height, **res, **(sk.plan or {}), "stayed_up": not fell, "standing_at_end": bool(ev.qpos[0, 2] > .6 and ev.R[0, 2, 2] > .85), "top_speed": round(top, 2), "peak_joint_speed": round(float(peak), 2),
            "bets_kept": kept, "bets_missed": len(rows) - kept, "clock": round(clock, 2), "wall_s": round(time.time() - t0, 1), "wakes": wakes}


def ladder(job):
    """High jump: raise the bar 5 cm after a clearance; three misses in a row end it."""
    event, seed, start, video = job
    h, best, misses, log = start, 0.0, 0, []
    while misses < 3 and h < 2:
        r = attempt((event, seed + 100000 * misses, h, None))
        log.append({k: r[k] for k in ("height", "result", "why", "stayed_up", "standing_at_end")} | {"try": misses + 1})
        wakes = r["wakes"]
        if r["result"]:
            best, misses, h = h, 0, round(h + .05, 2)
        else:
            misses += 1
    return {"seed": seed, "result": best, "tries": log, "wakes": wakes, "stayed_up": all(x["stayed_up"] for x in log if x["result"]),
            "standing_at_end": all(x["standing_at_end"] for x in log if x["result"]), "why": ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("event", choices=["sprint", "standing", "running", "high"])
    ap.add_argument("--seeds", default="0:8"); ap.add_argument("--out"); ap.add_argument("--video", type=int, nargs="*", default=[])
    ap.add_argument("--height", type=float, help="high: single attempts at this height instead of the ladder")
    ap.add_argument("--start", type=float, default=0.2); ap.add_argument("--cores", type=int, default=os.cpu_count())
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":"))
    out = Path(a.out) if a.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    climb = a.event == "high" and a.height is None
    vid = lambda s: str((out or Path(".")) / f"{a.event}-{s}.mp4") if s in a.video else None
    with mp.get_context("spawn").Pool(a.cores) as pool:
        res = pool.map(ladder if climb else attempt, [(a.event, s, a.start if climb else a.height or 0.0, vid(s)) for s in range(lo, hi)], chunksize=1)
    good = [r["result"] for r in res if r["result"] is not None and r["result"] is not False]
    zero = a.event in ("standing", "running")                          # a foul counts as 0 m
    val = np.array([r["result"] or 0 for r in res] if zero or climb else good or [np.nan], float)
    top = {"event": a.event, "seeds": a.seeds, "valid": len(good), "of": len(res), "mean": round(float(val.mean()), 3), "sd": round(float(val.std()), 3),
           "best": float(val.min() if a.event == "sprint" else val.max()), "worst": float(val.max() if a.event == "sprint" else val.min()),
           "stayed_up": sum(r["stayed_up"] for r in res), "standing_at_end": sum(r.get("standing_at_end", False) for r in res)}
    print(json.dumps(top))
    for r in res:
        print(json.dumps({k: v for k, v in r.items() if k not in ("wakes", "tries")}))
    if out:
        with (out / f"{a.event}-wakes.jsonl").open("w") as f:
            f.writelines(json.dumps(w) + "\n" for r in res for w in r.pop("wakes"))
        (out / f"{a.event}.json").write_text(json.dumps({**top, "runs": res}, indent=1) + "\n")


if __name__ == "__main__":
    main()
