"""Scores a batter: ten pitches a seed, each from a fresh stand.

    python bat_referee.py --seeds 0:4 [--pitches 10] [--opts '{"adapt": false}'] [--out result.json] [--video 0 --meshes g1_raw.xml]

Bets: the ball will meet the bat within 4 cm and 8 ms of the plan; the hit will be fair. Lost bets go to *.wakes.jsonl.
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


def innings(job):
    seed, pitches, video, meshes, opts = job
    if video:
        os.environ.setdefault("MUJOCO_GL", "osmesa")
    from batter import Hitter
    from embody import Loop
    from pitch import FAIR, pitch
    from rig import Rig
    rng, wall = np.random.default_rng(10_000 + seed), time.time()
    feeds = [pitch(rng) for _ in range(pitches)]
    r = Rig("bat", "base", meshes=meshes, seed=seed)
    body, loop, rows, wakes, film = Hitter(r, **opts), Loop(), [], [], None
    if video:
        from film import Film
        film = Film(r, video, look=(1.2, 0, .9), distance=4.6, azimuth=-115, elevation=-10)
    for j, (p, v, w) in enumerate(feeds):
        body.begin(1000 * seed + j)
        if film:
            film.next = 0.0
        sub = f"{seed}/{j}"
        row = {"seed": seed, "pitch": j, "contact": False, "fair": False, "distance": 0.0, "end": "missed", "fell": False}
        rows.append(row)
        hit = land = None
        while r.t < 1.0:
            body.tick(r.see()); r.tick()
            if film: film.tick()
        r.throw(p, v, w); body.new_ball()
        t0, swung = r.t, False
        while r.t < t0 + 9:
            body.tick(r.see()); hits = r.tick()
            if film and r.t < t0 + 2.2: film.tick()
            for what, t, at, vel in hits:
                if what in ("bat", "robot") and hit is None:
                    hit = t
                    if what == "robot": row["end"] = "hit the robot"
                    else:
                        row["contact"] = True
                        pl = body.plan
                        R = r.d.site_xmat[r.sweet].reshape(3, 3); d = R.T @ (at - r.d.site_xpos[r.sweet])
                        row.update(late_ms=round((t - pl["t"]) * 1e3, 1), off_mm=round(float(np.linalg.norm(at - pl["ball"][:3]) * 1e3), 1), along_mm=round(float(d[2] * 1e3), 1),
                                   under_mm=round(float((at - r.d.site_xpos[r.sweet] - R[:, 2] * d[2])[2] * 1e3), 1))
                elif what == "floor" and land is None and (hit or at[0] < 0):
                    land = at[:2].copy()
            if hit and "exit" not in row and r.t > hit + .008:
                e = r.ball_v; row["exit"] = e.round(2).tolist(); row["exit_speed"] = round(float(np.linalg.norm(e)), 2)
                row["exit_angle"] = round(float(np.degrees(np.arctan2(e[2], np.hypot(*e[:2])))), 1)
            if body.plan and "stray_mm" not in row and r.t >= body.plan["t"]:       # bat's axis against the forecast ball, for practice.py
                R, o = r.d.site_xmat[r.sweet].reshape(3, 3)[:, 2], r.d.site_xpos[r.sweet] - body.plan["ball"][:3]
                row["stray_mm"] = [round(float(x) * 1e3, 1) for x in (o - R * (o @ R))[[0, 2]]]
            row["fell"] |= r.fallen
            pl = body.plan
            if pl and not swung and sub not in loop.pending:
                swung = True
                loop.tick({"subject": sub, "met_as_planned": False, "passed": False},
                          lambda s: {"swing": {"act": "swing", "expect": {"met_as_planned": True}, "until": {"passed": True}, "within": 3000}})
            elif sub in loop.pending:
                facts = {"subject": sub, "met_as_planned": bool(row["contact"] and row["off_mm"] < 40 and abs(row["late_ms"]) < 8), "passed": bool(r.t > pl["t"] + .05)}
                k = loop.tick(facts, lambda s: None)
                if k["wake"] == "miss":
                    wakes.append({"seed": seed, "pitch": j, "bet": k["result"], "row": dict(row)})
            if land is not None and r.t > t0 + 2.2:
                break
        if body.plan:
            row["cross"], row["ik_mm"] = np.round(body.plan["ball"][1:3], 3).tolist(), round(float(body.plan["miss_mm"]), 1)
        if land is not None and row["contact"]:
            row["landing"] = land.round(2).tolist()
            row["fair"] = bool(land[0] > 0 and abs(np.arctan2(land[1], land[0])) < FAIR)
            row["distance"] = round(float(np.linalg.norm(land)), 2) if row["fair"] else 0.0
            row["end"] = "fair" if row["fair"] else "foul"
    if film:
        film.close()
    return {"seed": seed, "rows": rows, "wakes": wakes, "over": int(r.over.sum()), "peak": round(float(r.peak.max()), 2), "wall": round(time.time() - wall, 1), "trust": loop.score["swing"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:4"); ap.add_argument("--pitches", type=int, default=10); ap.add_argument("--out"); ap.add_argument("--opts", default="{}")
    ap.add_argument("--cores", type=int, default=os.cpu_count()); ap.add_argument("--video", type=int, nargs="*", default=[]); ap.add_argument("--meshes")
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":")); out = Path(a.out) if a.out else None
    vid = lambda s: str((out.parent if out else Path(".")) / f"bat-{s}.mp4") if s in a.video else None
    with mp.get_context("spawn").Pool(a.cores) as pool:
        res = list(pool.imap(innings, [(s, a.pitches, vid(s), a.meshes if s in a.video else None, json.loads(a.opts)) for s in range(lo, hi)]))
    rows = [x for r in res for x in r["rows"]]
    keep = [w for r in res for w in r.pop("wakes")]
    D = np.array([x["distance"] for x in rows])
    top = {"seeds": a.seeds, "pitches": len(rows), "contacts": sum(x["contact"] for x in rows), "fair": sum(x["fair"] for x in rows), "mean_m_all": round(float(D.mean()), 2),
           "mean_m_fair": round(float(D[D > 0].mean()), 2) if (D > 0).any() else None, "best_m": float(D.max()), "falls": sum(x["fell"] for x in rows),
           "overspeed_ticks": sum(r["over"] for r in res), "peak_speed_ratio": max(r["peak"] for r in res)}
    print(json.dumps(top))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({**top, "runs": res}, indent=1) + "\n")
        out.with_name(out.stem + ".wakes.jsonl").write_text("".join(json.dumps(w) + "\n" for w in keep))


if __name__ == "__main__":
    main()
