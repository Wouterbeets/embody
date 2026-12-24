"""Tunes the memory of eye.py on DEV recordings: the network runs once, its finds are replayed through the tracks with other settings.

  python tracks.py TAPES --weights eye.npz --cache finds.pkl
"""
import argparse
import os
import pickle
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

import bench_eye as B
import eye as E


def finds(job):
    path, weights, lidar = job
    tape, eye, calls = B.Tape(path), E.Eye(weights, threaded=False, lidar=lidar), []
    keep = eye._gather
    eye._gather = lambda *a: (calls.append(a), keep(*a))
    out, z = [], tape.z
    for i, (look, place, k, start) in enumerate(z["look"]):
        if place == 0:
            eye.scene()
        calls.clear()
        tape.run(eye, start)
        out.append((int(look), int(place), list(calls), z["parts"][i]))
    return Path(path).stem, lidar, out


def replay(data, **set_):
    old = {k: getattr(E, k) for k in set_}
    for k, v in set_.items():
        setattr(E, k, v)
    rows, eye = [], E.Eye.__new__(E.Eye)
    for name, lidar, out in data:
        for look, place, calls, parts in out:
            if place == 0:
                E.Eye.scene(eye)
            for c in calls:
                eye._gather(*c)
            P, cls = parts[:, 1:4], parts[:, 0]
            for t in eye.things:
                if t.votes < 1.0 or t.kind in ("door", "sink_corner") or t.last != eye.tick_seen:
                    continue
                w = P[cls == E.KINDS.index(t.kind)]
                if not len(w):
                    rows.append((lidar, place, t.kind, 9.0, t.doubt, 99.0, 0))
                    continue
                j = np.linalg.norm(w - t.room, axis=1).argmin()
                e = w[j] - t.room
                twin = sum(o is not t and o.kind == t.kind and o.votes >= 1 and np.linalg.norm(w - o.room, axis=1).argmin() == j and np.linalg.norm(w[j] - o.room) < 0.3 for o in eye.things)
                rows.append((lidar, place, t.kind, float(np.linalg.norm(e)), t.doubt, float(e @ np.linalg.solve(t.cov + 1.6e-5 * np.eye(3), e)), twin))
    for k, v in old.items():
        setattr(E, k, v)
    return rows


def tell(rows, say):
    for lidar in (True, False):
        for place in (0, 2):
            r = [x for x in rows if x[0] == lidar and x[1] == place]
            e, chi, twin = (np.array([x[i] for x in r]) for i in (3, 5, 6))
            ok = e < 0.3
            print(f"{say:34s} {'lidar' if lidar else 'blind'} place {place + 1}: {len(r):5d} things, median {1e3 * np.median(e[ok]):5.1f} mm, within 2 cm {np.mean(e < .02):.3f}, lone {np.mean(~ok):.3f}, "
                  f"twins {np.mean(twin > 0):.3f}, chi2 median {np.median(chi[ok]):5.2f} (2.37), 90 % {np.quantile(chi[ok], .9):6.1f} (6.25)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("tapes")
    ap.add_argument("--weights", default="eye.npz")
    ap.add_argument("--cache", default="finds.pkl")
    ap.add_argument("--procs", type=int, default=1)
    a = ap.parse_args()
    if not Path(a.cache).exists():
        with Pool(a.procs) as pool:
            data = pool.map(finds, [(str(p), a.weights, l) for p in sorted(Path(a.tapes).glob("*.npz")) if ".tmp" not in p.name for l in (True, False)], 1)
        pickle.dump(data, open(a.cache, "wb"))
    data = pickle.load(open(a.cache, "rb"))
    tell(replay(data), "as it is")
    for s in (dict(SHARED=1.0), dict(SHARED=0.4), dict(ALIKE=0.0), dict(ALIKE=0.6), dict(ALIKE=1.0), dict(SAME_ANGLE=0.0), dict(MERGE=0.0), dict(MERGE=16.0)):
        tell(replay(data, **s), " ".join(f"{k}={v}" for k, v in s.items()))
