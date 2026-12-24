"""The official HumanoidBench environment as referee: its step(), its reward, its termination.

    python kit/referee.py events/run/body.py --env h1-run-v0 --seeds 1000:1010 [--video 1000] [--out result.json]

A body module offers  Skills(datas) -> object with  facts() , propose(facts) , act(command) -> joint targets.
embody.Loop decides: every 20 ms it settles the pending bet against the facts and, when none is pending, picks
the proposal whose want x track record is highest. A bet that fails is a wake: the row goes to wakes.jsonl for a
model to read. Nothing calls a model while an episode runs.
"""
import argparse
import importlib.util
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
SRC = Path(os.environ.get("HB_SRC", Path.home() / "humanoid-bench"))
sys.path[:0] = [str(HERE), str(SRC)]
import numpy as np


def load(path):
    path = Path(path).resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("body_" + path.parent.name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def episode(job):
    body_path, env_id, seed, video, score, size = job
    if video:
        os.environ.setdefault("MUJOCO_GL", "osmesa")
    import gymnasium as gym
    import humanoid_bench  # noqa: F401  registers the environments
    from embody import Loop
    env = gym.make(env_id, render_mode=None)
    np.random.seed(seed)                       # some tasks draw from numpy's global generator
    env.reset(seed=seed)
    raw = env.unwrapped
    body = load(body_path).Skills(raw.model, raw.data)
    loop = Loop()
    loop.score.update({k: list(v) for k, v in score.items()})
    low, high = raw.action_low, raw.action_high
    total, rows, wakes, act, frames, parts, t0 = 0.0, [], [], None, [], {}, time.time()
    renderer = cam = None
    if video:
        import mujoco
        raw.model.vis.global_.offwidth, raw.model.vis.global_.offheight = size
        floor = raw.model.geom('floor').id           # drawing only: a plane collides at any size
        raw.model.geom_size[floor, :2] = 120
        raw.model.mat_texrepeat[raw.model.geom_matid[floor]] *= 6
        renderer, cam = mujoco.Renderer(raw.model, size[1], size[0]), mujoco.MjvCamera()
        cam.distance, cam.azimuth, cam.elevation = 4.2, 125, -12
    steps, over, info = 0, False, {}
    while not over:
        facts = body.facts()
        tick = loop.tick(facts, body.propose)
        if tick["result"]:
            rows.append({"t": steps, **tick["result"]})
        if tick["wake"] == "miss":
            wakes.append({"seed": seed, "t": steps, "why": "miss", "bet": tick["result"], "facts": facts})
        if tick["bet"]:
            act = tick["bet"]["act"]
        target = np.clip(body.act(act), low, high)
        _, r, dead, cut, info = env.step(2 * (target - low) / (high - low) - 1)
        body.after()
        total += r
        for k, v in info.items():
            if np.isscalar(v):
                parts[k] = parts.get(k, 0.0) + float(v)
        steps += 1
        over = dead or cut
        if renderer and steps % 2 == 0:
            cam.lookat[:] = raw.data.qpos[:3] * [1, 1, 0] + [0, 0, max(0.9, raw.data.qpos[2] - 0.1)]
            if hasattr(body, "camera"):              # a body may aim the video itself
                body.camera(cam)
            renderer.update_scene(raw.data, cam)
            renderer.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0       # software rendering: shadows cost most of a frame
            frames.append(renderer.render())
    if frames:
        import imageio
        imageio.mimwrite(video, frames, fps=25, macro_block_size=1, quality=7)
    kept = sum(x["kept"] for x in rows)
    return {"seed": seed, "return": round(total, 2), "steps": steps, "fell": bool(dead) and not info.get("success"),
            "bets_kept": kept, "bets_missed": len(rows) - kept, "terms": {k: round(v / steps, 4) for k, v in parts.items()},
            "final": body.facts(), "wall_s": round(time.time() - t0, 1), "wakes": wakes, "bets": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("body"); ap.add_argument("--env", required=True)
    ap.add_argument("--seeds", default="1000:1010"); ap.add_argument("--video", type=int, nargs="*", default=[])
    ap.add_argument("--out"); ap.add_argument("--cores", type=int, default=os.cpu_count())
    ap.add_argument("--size", default="960x540")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":"))
    out = Path(a.out) if a.out else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
    size = tuple(map(int, a.size.split("x")))
    book = Path(a.body).with_name("score.json")
    score = json.loads(book.read_text()) if book.exists() else {}
    vid = lambda s: str((out.parent if out else Path(".")) / f"{a.env}-{s}.mp4") if s in a.video else None
    with mp.get_context("spawn").Pool(a.cores) as pool:
        res = list(pool.imap(episode, [(a.body, a.env, s, vid(s), score, size) for s in range(lo, hi)]))
    R = np.array([r["return"] for r in res])
    top = {"env": a.env, "seeds": a.seeds, "episodes": len(R), "mean": round(float(R.mean()), 1), "sd": round(float(R.std()), 1),
           "min": float(R.min()), "max": float(R.max()), "falls": sum(r["fell"] for r in res),
           "bets_kept": sum(r["bets_kept"] for r in res), "bets_missed": sum(r["bets_missed"] for r in res)}
    print(json.dumps(top))
    if out:
        with out.with_name("wakes.jsonl").open("w") as f:
            f.writelines(json.dumps(w) + "\n" for r in res for w in r.pop("wakes"))
        for r in res:
            r.pop("bets")
        out.write_text(json.dumps({**top, "runs": res}, indent=1) + "\n")


if __name__ == "__main__":
    main()
