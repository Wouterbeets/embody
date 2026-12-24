"""Replays the recordings of record.py through Eye.tick and scores the bars: is each task's target found from 1 m, and how far off is it?

  python bench_eye.py RECORDINGS --weights eye.npz [--out bench.json] [--doubt fit.npz]
Every task and kitchen is scored four ways: one picture or a look from three places (fused), with lidar or without.
found: the eye reports the right kind within 10 cm of the target. within 2 cm: of all views, not only of the found ones.
false: things of any kind the eye is asked for that lie more than 10 cm from every real one of that kind, per view.
"""
import argparse
import json
import os
import tempfile
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

import eye as E

KIND = dict(OpenDrawer="drawer_handle", CloseDrawer="drawer_handle", TurnOnSinkFaucet="lever", StartCoffeeMachine="coffee_button", OpenMicrowave="mw_handle",
            TurnOnMicrowave="mw_start", OpenCabinet="door_handle", PickPlaceCounterToSink="object")


class Tape:
    """Feeds a recording to an Eye in the shape the world would."""

    def __init__(self, path):
        self.z = {k: v for k, v in np.load(path).items()}
        self.cut = np.concatenate([[0], np.cumsum(self.z["lidar_n"])])

    def run(self, eye, start):
        z = self.z
        for i in np.flatnonzero((z["state_at"] >= start) & (z["state_at"] <= start + 500)):
            t, s = int(z["state_at"][i]), z["state"][i]
            eye.past[t & 255] = (t, s[:3], s[3:7], s[7:])
            for k in np.flatnonzero(z["lidar_at"] == t):
                if eye.use_lidar:
                    eye._hand("lidar", t, z["lidar"][self.cut[k]:self.cut[k + 1]])
            for k in np.flatnonzero(z["img_at"] == t):
                eye._hand("head", t, z["img"][k])
                last = t
        return last


def score(rows, things, parts, own, kind):
    """One view: error to the target and false finds."""
    cls = E.KINDS.index(kind)
    P = parts[:, 1:4]
    mine = [t for t in things if t.kind == kind and t.votes > 0]
    err, vec, t0 = 9.0, None, None
    for t in mine:
        d = np.linalg.norm(P[own] - t.room, axis=1)
        if d.min() < err:
            err, t0, near = float(d.min()), t, int(d.argmin())
            vec = t.room - P[own][near]
    false = 0
    for t in things:
        if t.kind not in ("door", "sink_corner"):
            false += np.min(np.linalg.norm(P[parts[:, 0] == E.KINDS.index(t.kind)] - t.room, axis=1), initial=9.0) > 0.10
    rows.append(dict(err=err, doubt=None if t0 is None else t0.doubt, false=int(false), vec=None if vec is None else vec.tolist()))


def in_view(tape, tick, parts, cls, eye):
    """Is a part of this class inside the picture and within 1.6 m? The sink is scored wherever the two sink tasks show it."""
    s = tape.z["state"][np.flatnonzero(tape.z["state_at"] == tick)[0]]
    R, p = eye.body.links(s[7:])
    Rp, t = E.quat_mat(s[3:7]), eye.body.torso
    q = (parts[parts[:, 0] == cls, 1:4] - s[:3] - Rp @ (p[t] + R[t] @ E.HEAD_P)) @ (Rp @ R[t] @ E.HEAD_R)
    f = E.FOCAL["head"]
    return bool(np.any((q[:, 2] < 0) & (q[:, 2] > -1.6) & (np.abs(q[:, 0] * f) < -152 * q[:, 2]) & (np.abs(q[:, 1] * f) < -112 * q[:, 2])))


def one(job):
    path, weights, kw = job
    tape, out = Tape(path), defaultdict(list)
    z = tape.z
    task, own, ms = str(z["task"]), z["own"], []
    for lidar in (True, False):
        eye = E.Eye(weights, threaded=False, lidar=lidar, **kw)
        for look in range(int(z["look"][:, 0].max()) + 1):
            at = np.flatnonzero(z["look"][:, 0] == look)
            eye.scene()
            for i in at:
                k = int(z["look"][i, 2])
                want = np.array([k]) if task in ("OpenCabinet",) else own      # any button of the machine, but the very door handle looked at
                t = time.perf_counter()
                tape.run(eye, z["look"][i, 3])
                ms.append(time.perf_counter() - t)
                score(out["lidar" if lidar else "blind", "one"], eye.seen["head"], z["parts"][i], want, KIND[task])
                if task in ("TurnOnSinkFaucet", "PickPlaceCounterToSink") and in_view(tape, z["look"][i, 3] + 500, z["parts"][i], E.KINDS.index("sink"), eye):
                    sink = np.flatnonzero(z["parts"][i][:, 0] == E.KINDS.index("sink"))
                    score(out["lidar" if lidar else "blind", "one", "Sink"], eye.seen["head"], z["parts"][i], sink, "sink")
                    if i == at[-1]:
                        score(out["lidar" if lidar else "blind", "look", "Sink"], [t for t in eye.things if t.votes >= 1], z["parts"][i], sink, "sink")
                if i == at[-1]:
                    score(out["lidar" if lidar else "blind", "look"], [t for t in eye.things if t.votes >= 1], z["parts"][i], want, KIND[task])
    return Path(path).stem, task, {"/".join(k): v for k, v in out.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("tapes")
    ap.add_argument("--weights", default="eye.npz")
    ap.add_argument("--out")
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    tab = defaultdict(lambda: defaultdict(list))
    with Pool(a.procs) as pool:
        for name, task, res in pool.imap_unordered(one, [(str(p), a.weights, {}) for p in sorted(Path(a.tapes).glob("*.npz")) if ".tmp" not in p.name]):
            for mode, rows in res.items():
                mode, row = (mode[:-5], "Sink") if mode.endswith("/Sink") else (mode, task)
                tab[mode][row] += [dict(r, room=name.split("_")[0]) for r in rows]
    sum_ = {}
    for mode in ("lidar/one", "blind/one", "lidar/look", "blind/look"):
        print(f"\n{mode:12s}  {'views':>5} {'found':>6} {'<2 cm':>6} {'<3 cm':>6} {'median':>7} {'90 %':>7} {'false':>6}   mm")
        sum_[mode] = {}
        for task in (*KIND, "Sink"):
            r = tab[mode].get(task)
            if not r:
                continue
            e = np.array([x["err"] for x in r])
            f = e < 0.10
            s = dict(views=len(e), found=float(f.mean()), within_2cm=float((e < 0.02).mean()), within_3cm=float((e < 0.03).mean()),
                     median_mm=float(np.median(e[f]) * 1000) if f.any() else None, p90_mm=float(np.quantile(e[f], 0.9) * 1000) if f.any() else None, false=float(np.mean([x["false"] for x in r])),
                     by_room={k: round(float(np.mean([x["err"] < 0.02 for x in r if x["room"] == k])), 2) for k in sorted({x["room"] for x in r}, key=int)})
            sum_[mode][task] = s
            print(f"  {task:24s}{s['views']:5d} {s['found']:6.2f} {s['within_2cm']:6.2f} {s['within_3cm']:6.2f} {s['median_mm'] or 0:7.1f} {s['p90_mm'] or 0:7.1f} {s['false']:6.2f}")
    if a.out:
        Path(a.out).write_text(json.dumps(dict(summary=sum_, raw=tab), indent=1, default=float))
