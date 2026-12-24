"""One layout, one body. Referee side: builds the world, holds the truth, runs the lidar model, judges.

    python events/unknown/trial.py poles --body lidar --robot h1hand --seeds 0:20 [--final] [--video 3] [--out x.json]
"""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "kit"), str(HERE), str(HERE.parents[2] / "sensors"), str(HERE.parent / "course")]
import numpy as np

import referee  # noqa: F401  puts the benchmark on the path

SECONDS = {"poles": 20, "maze": 30}


class Eye:
    """The shared Mid-360 model on the H1's head. Two of its ten slices per 20 ms step, a frame out every 100 ms, 20 ms late."""

    def __init__(self, m, d, body, seed):
        from g1_senses import Lidar, LidarCfg
        cfg = LidarCfg(pos=tuple(body.EYE), rpy=(np.pi, body.TILT, 0.0))
        self.lidar, self.d, self.body = Lidar(m, cfg, np.random.default_rng([3, seed]), groups=(1, 0, 0, 1, 0, 0)), d, body
        self.frame, self.ready = [], None

    def step(self, t):
        if self.ready is not None:
            self.body.look([(k, q + np.r_[s, 0.0]) for k, q, s in self.ready])
            self.ready = None
        self.body.remember()
        R, p = self.lidar.pose(self.d)
        R, p = R.copy(), p.copy()
        for k in (0, 1):
            self.lidar.slice(self.d, 2 * (t % 5) + k)
        pts = self.lidar.frame()[:, :3]
        self.frame.append((t, pts @ R.T + p, self.body.slip.copy()))
        if t % 5 == 4:
            self.ready, self.frame = self.frame, []


def true_surface(layout):
    """The same kind of hits the lidar would give, from the layout file: for the `told` comparison only."""
    out = []
    if layout["kind"] == "poles":
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        for x, y in layout["poles"]:
            out.append(np.stack([x + 0.05 * np.cos(a), y + 0.05 * np.sin(a)], 1))
        x = np.arange(-1, 28, 0.04)
        out += [np.stack([x, np.full_like(x, s * 3.01)], 1) for s in (-1, 1)]
    else:
        g = np.arange(-0.74, 0.75, 0.04)
        X, Y = np.meshgrid(g, g)
        out = [np.stack([X.ravel() + x, Y.ravel() + y], 1) for x, y in layout["blocks"]]
    p = np.concatenate(out)
    return np.repeat(np.c_[p, np.ones(len(p))], 3, 0)


def run(job):
    layout, robot, who, video, policy, drift = job
    if video:
        os.environ.setdefault("MUJOCO_GL", "osmesa")
    import mujoco
    import humanoid_bench  # noqa: F401
    from humanoid_bench.env import HumanoidEnv
    import layouts
    kind, seed = layout["kind"], layout["seed"]
    path = layouts.world(layout, robot, f"{kind}{seed}_{who}_{os.getpid()}")
    try:
        env = HumanoidEnv(robot=robot, control="pos", task="pole" if kind == "poles" else "walk", model_path=str(path), render_mode=None)
    finally:
        path.unlink()
    env.reset(seed=seed)
    m, d = env.model, env.data
    goal = np.array(layout["goal"], float) if kind == "maze" else None
    eye = None
    if who == "known":
        import event
        from skill import Net
        name = "pole" if kind == "poles" else "maze"
        body = Net(event.Lane if kind == "poles" else event.Route, HERE.parent / "course" / "policies" / f"h1-{name}.npz", m, d)
        ev = body.ev
    else:
        from body import Body
        body = Body(m, d, goal, policy)
        ev = body.ev
        if who == "lidar":
            eye = Eye(m, d, body, seed)
        elif who == "told":
            body.map.add(true_surface(layout))             # `blind` gets neither: if it does well, something leaks
    solid = {g for g in range(m.ngeom) if (m.geom(g).name or "").startswith(("pole_r", "block_"))}
    low, high = env.action_low, env.action_high
    total, touched, fell, reached, trail, frames, t0 = 0.0, 0, None, None, [], [], time.time()
    if video:
        m.vis.global_.offwidth, m.vis.global_.offheight = 960, 540
        renderer, cam = mujoco.Renderer(m, 540, 960), mujoco.MjvCamera()
        renderer.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0       # software rendering: shadows cost most of a frame
        cam.distance, cam.azimuth, cam.elevation = (6.0, 160, -38) if kind == "poles" else (11.0, 90, -70)
    lost = np.random.default_rng([4, seed])
    for t in range(SECONDS[kind] * 50):
        if drift and who == "lidar":                           # its own idea of where it is wanders off, metres per root metre walked
            body.slip = body.slip + lost.normal(0, drift, 2) * np.sqrt(0.02 * np.hypot(*ev.com_v[0, :2]))
        if eye:
            eye.step(t)
        q = np.clip(body.act(), low, high)
        _, r, _, _, _ = env.step(2 * (q - low) / (high - low) - 1)
        body.after()
        total += r
        touched += any(a in solid or b in solid for a, b in d.contact.geom[:d.ncon].tolist())
        x, y = ev.qpos[0, :2]
        if t % 10 == 0:
            trail.append([round(float(x), 2), round(float(y), 2)])
        if goal is not None and reached is None and np.hypot(x - goal[0], y - goal[1]) < 0.4:
            reached = round(t / 50, 2)
        if video and t % 2 == 0:
            cam.lookat[:] = (x + 1.0, 0.5 * y, 0.8) if kind == "poles" else (3.0, 3.0, 0.5)
            renderer.update_scene(d, cam)
            frames.append(renderer.render())
        if ev.headz[0] < 1.1:
            fell = round(t / 50, 2)
            break
    if frames:
        import imageio
        imageio.mimwrite(video, frames, fps=25, macro_block_size=1, quality=7)
    x, y = map(float, ev.qpos[0, :2])
    out = {"seed": seed, "fell": fell, "touch_steps": touched, "x": round(x, 2), "y": round(y, 2)}
    if kind == "poles":
        out.update(score=round(total, 1), passed=fell is None and x >= 10 and touched == 0)
    else:
        out.update(reached=reached, gap=round(float(np.hypot(x - goal[0], y - goal[1])), 2), rooms=len(layout["way"]) - 1)
        out["passed"] = fell is None and out["gap"] <= 0.4 and bool(ev.upright[0] > 0.7)
    return {**out, "wall_s": round(time.time() - t0, 1), "trail": trail}


def main():
    import layouts
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("poles", "maze")); ap.add_argument("--body", default="lidar", choices=("known", "lidar", "told", "blind"))
    ap.add_argument("--robot", default="h1hand"); ap.add_argument("--seeds", default="0:20"); ap.add_argument("--final", action="store_true")
    ap.add_argument("--video", type=int, nargs="*", default=[]); ap.add_argument("--out"); ap.add_argument("--policy")
    ap.add_argument("--drift", type=float, default=0.0); ap.add_argument("--tall", action="store_true", help="2.4 m maze walls it cannot see over")
    ap.add_argument("--cores", type=int, default=os.cpu_count())
    a = ap.parse_args()
    if a.final:
        text = (HERE / "final" / f"{a.kind}.jsonl").read_text()
        assert hashlib.sha256(text.encode()).hexdigest() in (HERE / "final" / "SHA256SUMS").read_text(), "the final layouts have changed"
        todo = [json.loads(l) for l in text.splitlines()]
    else:
        lo, hi = map(int, a.seeds.split(":"))
        assert hi <= 5000, "seeds from 5000 are the final test"
        todo = [getattr(layouts, a.kind)(s) for s in range(lo, hi)]
    if a.tall:
        todo = [{**l, "height": 2.4} for l in todo]
    out = Path(a.out) if a.out else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
    vid = lambda s: str((out.parent if out else Path(".")) / f"{a.kind}-{a.body}-{a.robot}-{s}.mp4") if s in a.video else None
    with mp.get_context("spawn").Pool(a.cores) as pool:
        res = pool.map(run, [(l, a.robot, a.body, vid(l["seed"]), a.policy, a.drift) for l in todo], chunksize=1)
    top = {"kind": a.kind, "body": a.body, "robot": a.robot, "layouts": len(res), "passed": sum(r["passed"] for r in res),
           "fell": sum(r["fell"] is not None for r in res), "touched": sum(r["touch_steps"] > 0 for r in res)}
    if a.kind == "poles":
        top.update(score=round(float(np.mean([r["score"] for r in res])), 1), x=round(float(np.mean([r["x"] for r in res])), 1))
    else:
        top.update(reached=sum(r["reached"] is not None for r in res))
    print(json.dumps(top))
    if out:
        out.write_text(json.dumps({**top, "runs": res}) + "\n")


if __name__ == "__main__":
    main()
