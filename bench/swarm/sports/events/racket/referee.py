"""Scores a table tennis body: ten serves a seed, no reset between them, bets settled by the unchanged embody.Loop.

    python referee.py --seeds 0:4 [--serves 10] [--body body:Player] [--out result.json] [--video 0 --meshes g1_raw.xml]

Two bets per ball. When a stroke is chosen: the ball will meet the racket within 3 cm and 12 ms of the plan. When it is
hit: it will land within 30 cm of the target. A lost bet goes to wakes.jsonl with the row that lost it.
"""
import argparse
import importlib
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

EVERY, SETTLE = 2.4, 1.0


def rally(job):
    seed, serves, which, video, meshes, opts = job
    if video:
        os.environ.setdefault("MUJOCO_GL", "osmesa")
    from embody import Loop
    from rig import DT, SERVO, TABLE, Rig
    from serve import serve
    mod, cls = which.split(":")
    rng = np.random.default_rng(seed)
    feeds = [serve(rng) for _ in range(serves)]
    r = Rig(meshes=meshes, seed=seed)
    body = getattr(importlib.import_module(mod), cls)(r, **opts)
    r.reset(seed, q=getattr(body, "start", None)); body.reset()
    loop, rows, wakes, film, wall = Loop(), [], [], None, time.time()
    if video:
        from film import Film
        film = Film(r, video)

    def bet(facts, offers):
        tick = loop.tick(facts, lambda s: offers)
        if tick["wake"] == "miss":
            wakes.append({"seed": seed, "t": round(r.t, 3), "bet": tick["result"], "facts": facts, "row": rows[-1] if rows else None})
        return tick

    def pick(wants):
        """The strokes compete here: want x track record. The winner's bet runs until the ball has gone by."""
        facts = {"subject": f"{seed}/{len(rows) - 1}", "met_as_planned": False, "passed": False, "stroke": None}
        offers = {k: {"act": k, "want": w, "expect": {"met_as_planned": True}, "until": {"passed": True}, "within": 700} for k, w in wants.items()}
        return bet(facts, offers)["bet"]["act"]
    body.arbiter = pick

    def step():
        body.tick(r.see())
        hits = r.tick()
        if film:
            film.tick()
        return hits

    while r.t < SETTLE:
        step()
    for j, (p, v, w, target) in enumerate(feeds):
        if r.fallen:
            break
        r.throw(p, v, w)
        if "target" in [r.m.body(b).name for b in range(r.m.nbody)]:
            r.d.mocap_pos[r.m.body("target").mocapid[0], :2] = target
        body.new_ball(target)
        row = {"seed": seed, "serve": j, "contact": False, "return": False, "end": "missed", "miss_m": None, "target": target.round(3).tolist()}
        rows.append(row)
        t0, away, over, plan, aimed = r.t, None, None, None, False
        while r.t < t0 + EVERY and not r.fallen:
            hits = step()
            if body.plan is not None and not row["contact"]:
                plan = dict(body.plan)
            for what, t, at, vel in hits:
                if over is not None:
                    break
                if what == "racket":
                    if away is not None and t - away > .012 and row["contact"]:
                        over = "hit twice"
                    elif not row["contact"]:
                        row["contact"], away = True, t
                        row["stroke"] = getattr(body, "stroke", None)
                        if plan:
                            R = r.d.site_xmat[r.sweet].reshape(3, 3)
                            row["late_ms"] = round((t - plan["t"]) * 1e3, 1)
                            row["off_mm"] = round(float(np.linalg.norm(at - plan["ball"][:3]) * 1e3), 1)
                            row["blade_mm"] = [round(float(x) * 1e3, 1) for x in (R.T @ (at - r.d.site_xpos[r.sweet]))[[0, 2]]]
                            row["tilt_deg"] = round(float(np.degrees(np.arccos(min(1, abs(R[:, 1] @ plan["n"]))))), 1)
                elif what == "robot":
                    over = "hit the robot"
                elif row["contact"]:
                    if what == "net":
                        row["net"] = True
                    else:
                        good = what == "table" and at[0] > TABLE["net_x"]
                        over = "in" if good else "own side" if what == "table" else "floor"
                        row["miss_m"] = round(float(np.linalg.norm(at[:2] - target)), 3)
                        row["landing"] = at[:2].round(3).tolist()
                        row["return"] = bool(good)
                elif what == "floor":
                    over = "missed"
            if row["contact"] and "out" not in row and r.t > away + .007:
                row["out"] = r.ball_v.round(3).tolist()
                if plan:
                    row["out_plan"] = plan["v_out"].round(3).tolist(); row["ball_in"] = plan["ball"].round(4).tolist(); row["ask"] = np.round(plan["ask"], 3).tolist(); row["y"] = round(float(plan["y"]), 3)
            near = row["contact"] and row.get("off_mm", 1e3) < 30 and abs(row.get("late_ms", 1e3)) < 12
            facts = {"subject": f"{seed}/{j}", "met_as_planned": bool(near), "passed": bool(plan and r.t > plan["t"] + .05),
                     "on_target": bool(row["return"] and row["miss_m"] < .30), "over": over is not None, "stroke": getattr(body, "stroke", None)}
            aim = {"aim": {"act": "watch", "expect": {"on_target": True}, "until": {"over": True}, "within": 700}}
            if row["contact"] and not aimed and f"{seed}/{j}" not in loop.pending and over is None:
                aimed = True
                bet(facts, aim)
            elif f"{seed}/{j}" in loop.pending:
                bet(facts, None)
        if over:
            row["end"] = over
        if plan and "miss_mm" in plan:
            row["meet"], row["arm_short_mm"], row["planned"] = plan["ball"][:3].round(3).tolist(), round(float(plan["miss_mm"]), 1), body.stroke
        r.park() if over in ("floor", "missed") else None
    fell = r.fallen
    for j in range(len(rows), serves):
        rows.append({"seed": seed, "serve": j, "contact": False, "return": False, "end": "fallen", "miss_m": None})
    if film:
        film.close()
    return {"seed": seed, "rows": rows, "wakes": wakes, "fell": fell, "over": int(r.over.sum()), "peak": round(float(r.peak.max()), 2), "wall": round(time.time() - wall, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:4"); ap.add_argument("--serves", type=int, default=10)
    ap.add_argument("--body", default="body:Player"); ap.add_argument("--out"); ap.add_argument("--cores", type=int, default=os.cpu_count())
    ap.add_argument("--video", type=int, nargs="*", default=[]); ap.add_argument("--meshes"); ap.add_argument("--opts", default="{}")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":"))
    out = Path(a.out) if a.out else None
    vid = lambda s: str((out.parent if out else Path(".")) / f"pong-{s}.mp4") if s in a.video else None
    jobs = [(s, a.serves, a.body, vid(s), a.meshes if s in a.video else None, json.loads(a.opts)) for s in range(lo, hi)]
    with mp.get_context("spawn").Pool(a.cores) as pool:
        res = list(pool.imap(rally, jobs))
    rows = [x for r in res for x in r["rows"]]
    d = np.array([x["miss_m"] for x in rows if x["return"]])
    n = len(rows)
    keep = [w for r in res for w in r.pop("wakes")]
    top = {"seeds": a.seeds, "serves": n, "contacts": sum(x["contact"] for x in rows), "returns": len(d),
           "median_miss_m": round(float(np.median(d)), 3) if len(d) else None, "mean_miss_m": round(float(d.mean()), 3) if len(d) else None,
           "within_30cm": int((d < .3).sum()), "falls": sum(r["fell"] for r in res), "overspeed_ticks": sum(r["over"] for r in res),
           "peak_speed_ratio": max(r["peak"] for r in res), "ends": {k: sum(x["end"] == k for x in rows) for k in sorted({x["end"] for x in rows})}}
    print(json.dumps(top))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({**top, "runs": res}, indent=1) + "\n")
        with out.with_name(out.stem + ".wakes.jsonl").open("w") as f:
            f.writelines(json.dumps(w) + "\n" for w in keep)


if __name__ == "__main__":
    main()
