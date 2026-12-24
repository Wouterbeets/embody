"""The referee: judge physics, embody.Loop on the player, every lost bet to wakes.jsonl.

    python play.py penalty --seeds 0:10 [--film 0] [--out DIR]        also: long, keeper, stand, empty, shootout
"""
import argparse
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import mujoco
import numpy as np

import pitch
from gait import KD, KP, Q0
from pitch import BALL_R, FOOT, FRAME, GOAL_H, GOAL_W, LIMB, SPOT, Physics, Robot, build

HERE = Path(__file__).parent
CORNERS = [(s * (GOAL_W / 2 - 0.7), z) for s in (1, -1) for z in (BALL_R, 1.1)]


class Film:
    """Remembers poses and camera; film.py draws them afterwards, because drawing costs far more than playing."""

    def __init__(self, kind):
        self.kind, self.pose, self.view = kind, [], []

    def shoot(self, d, look, distance=5.5, azimuth=50, elevation=-14):
        self.pose.append(d.qpos.astype(np.float32).copy())
        self.view.append([*look, distance, azimuth, elevation])

    def save(self, path):
        np.savez_compressed(path, kind=self.kind, pose=np.array(self.pose), view=np.array(self.view))


class Kick:
    """A dead ball on the spot, a robot behind it, a goal in front."""

    def __init__(self, seed, n, target, models={}):
        if "judge" not in models:
            models["judge"] = build()
        self.m, self.d = models["judge"], mujoco.MjData(models["judge"])
        self.r = Robot(self.m, [self.d])
        self.p = Physics(self.m, [self.d], [self.r], KP, KD)
        rng = np.random.default_rng([seed, n])
        self.az = np.arctan2(target[0], SPOT) if target else 0.0
        back, side, turn = rng.uniform(1.2, 3.2), rng.uniform(-0.5, 0.5), rng.uniform(-0.3, 0.3)
        c, s = np.cos(self.az), np.sin(self.az)
        self.r.put(0, self.d, (-back * c - side * s, -back * s + side * c, 0.765), self.az + turn, Q0 + rng.normal(0, 0.02, 29))
        mujoco.mj_forward(self.m, self.d)
        self.r.read(); self.p.read()

    def step(self, q):
        self.p.advance(q)
        self.r.read(); self.p.read()


def play_kick(job):
    seed, n, event, score, video = job
    from body import Kicker
    from embody import Loop
    rng = np.random.default_rng([seed, 99, n])
    target = CORNERS[rng.integers(4)] if event == "penalty" else None
    w = Kick(seed, n, target)
    if target is None:
        for g in ("post_l", "post_r", "bar"):                          # no goal in the way of a long kick
            w.m.geom_conaffinity[w.m.geom(g).id] = 0
        w.p.rig.net_x = 1e9
    body, loop = Kicker(w.r, w.p, target), Loop()
    loop.score.update({k: list(v) for k, v in score.items()})
    film = Film("one") if video else None
    rows, wakes, act, prev, at, frame, landed, top, fell = [], [], None, w.p.ball[0].copy(), None, False, None, 0.0, False
    for t in range(1500):
        f = body.facts()
        tick = loop.tick(f, body.propose)
        if tick["result"]:
            rows.append(tick["result"])
        if tick["wake"] == "miss":
            wakes.append({"seed": seed, "kick": n, "t": t, "bet": tick["result"], "facts": f, "target": target})
        if tick["bet"]:
            act = tick["bet"]["act"]
        w.step(body.act(act))
        body.after()
        b = w.p.ball[0]
        frame |= bool(w.p.touch[0] & FRAME)
        if at is None and prev[0] < SPOT <= b[0]:
            f_ = (SPOT - prev[0]) / (b[0] - prev[0])
            at = prev + f_ * (b - prev)
        struck = body.s.t0[0]
        if struck >= 0:
            top = max(top, float(b[2]))
            if landed is None and top > BALL_R + 0.05 and b[2] < BALL_R + 0.02 and t > struck + 5:
                landed = float(np.hypot(*b[:2]))
        low = w.r.pos[0, 2] < 0.45
        fell |= bool(low and (struck < 0 or t <= struck + 100))
        prev = b.copy()
        if film and t % 2 == 0:
            look = [b[0] * 0.5 if target else b[0], b[1] * 0.5, 0.6]
            film.shoot(w.d, look, distance=6.5 if target else 5 + 0.45 * abs(b[0]), azimuth=40 if target else 90, elevation=-12)
        still = np.linalg.norm(w.p.ball_v[0]) < 0.05
        done = target and at is not None and b[0] > SPOT + 0.5               # a slow ball gets the time it needs to roll over the line
        if struck >= 0 and t > struck + 100 and (still or done or t > struck + 600):
            break
        if struck < 0 and (t > 500 or low):
            break
    if film:
        film.save(video)
    v = body.launch if body.launch is not None else np.zeros(3)
    res = {"seed": seed, "kick": n, "plan": body.plan, "struck": bool(body.s.t0[0] >= 0), "speed": round(float(np.linalg.norm(v)), 2),
           "launch": np.round(v, 2).tolist(), "promised": None if body.said is None else np.round(body.said, 2).tolist(), "touches": body.touches, "fell": fell, "bets_kept": sum(r["kept"] for r in rows), "bets_missed": sum(not r["kept"] for r in rows)}
    legal = body.touches == 1
    if target:
        inside = at is not None and abs(at[1]) < GOAL_W / 2 - BALL_R + 0.0 and at[2] < GOAL_H - BALL_R
        miss = float(np.hypot(at[1] - target[0], at[2] - target[1])) if at is not None else None
        # a ball in off the frame still counts: it ends behind the line between the posts
        goal = bool(at is not None and legal and w.p.ball[0, 0] > SPOT + BALL_R and abs(at[1]) < GOAL_W / 2 and at[2] < GOAL_H)
        res |= {"target": [round(x, 2) for x in target], "crossed": None if at is None else np.round(at[1:], 2).tolist(), "goal": goal, "clean": bool(inside),
                "on_target": bool(goal and miss < 0.5), "miss": None if miss is None else round(miss, 3), "frame": frame}
    else:
        res |= {"carry": round(landed or 0.0, 2), "total": round(float(np.hypot(*w.p.ball[0, :2])), 2), "legal": legal}
    return res, rows, wakes


def summary(event, res):
    k = len(res)
    out = {"event": event, "kicks": k, "falls": sum(r["fell"] for r in res), "speed": round(float(np.mean([r["speed"] for r in res])), 2),
           "bets_kept": sum(r["bets_kept"] for r in res), "bets_missed": sum(r["bets_missed"] for r in res)}
    if event == "penalty":
        miss = [r["miss"] for r in res if r["miss"] is not None]
        out |= {"goals": sum(r["goal"] for r in res), "on_target": sum(r["on_target"] for r in res), "reached": len(miss),
                "mean_miss": round(float(np.mean(miss)), 3) if miss else None}
    if event == "long":
        c, t = np.array([r["carry"] for r in res]), np.array([r["total"] for r in res])
        out |= {"carry_mean": round(c.mean(), 2), "carry_sd": round(c.std(), 2), "carry_best": c.max(), "total_mean": round(t.mean(), 2), "total_best": t.max(),
                "legal": sum(r["legal"] for r in res)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("event", choices=["penalty", "long", "keeper", "stand", "empty", "shootout"],
                    help="stand and empty are the keeper's baselines")
    ap.add_argument("--seeds", default="0:10"); ap.add_argument("--film", type=int, nargs="*", default=[], help="seeds to record for film.py"); ap.add_argument("--out")
    ap.add_argument("--cores", type=int, default=os.cpu_count()); ap.add_argument("--rows", action="store_true")
    ap.add_argument("--plain", action="store_true", help="no rehearsal: the bare kick policy, or the nearest dive of the library")
    a = ap.parse_args()
    os.environ["PLAIN"] = "1" if a.plain else ""                       # the workers inherit it
    out = Path(a.out) if a.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    book = HERE / "score.json"
    score = json.loads(book.read_text()) if book.exists() else {}
    pitch._library()                                                   # compile once, before the workers start
    if a.event in ("penalty", "long"):
        play, count = play_kick, 5 if a.event == "penalty" else 3
    else:
        from keep import play_duel, play_shot
        play, count = (play_duel, 5) if a.event == "shootout" else (play_shot, 10)
    lo, hi = map(int, a.seeds.split(":"))
    jobs = [(s, n, a.event, score, str((out or Path(".")) / f"{a.event}-{s}-{n}.npz") if s in a.film else None) for s in range(lo, hi) for n in range(count)]
    t0 = time.time()
    with mp.get_context("spawn").Pool(a.cores) as pool:
        got = [g for g in pool.imap(play, jobs, chunksize=1) if g]
    res = [r for g in got for r in (g[0] if isinstance(g[0], list) else [g[0]])]
    if a.event in ("penalty", "long"):
        top = summary(a.event, res)
    else:
        from keep import summary as keep_summary
        top = keep_summary(a.event, res)
    top["rehearsal"] = not a.plain
    top["seeds"], top["wall_s"] = a.seeds, round(time.time() - t0, 1)
    print(json.dumps(top))
    if a.rows:
        for r in res:
            print(json.dumps(r))
    if out:
        (out / f"{a.event}.json").write_text(json.dumps({**top, "runs": res}, indent=1) + "\n")
        with (out / f"{a.event}-wakes.jsonl").open("w") as f:
            f.writelines(json.dumps(x) + "\n" for g in got for x in g[2])


if __name__ == "__main__":
    main()
