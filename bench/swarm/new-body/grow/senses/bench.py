"""Bench only: play recorded tours back to the senses, one wire state per tick, and compare with the truth.

    python bench.py where --seeds 0-9 [--no-lidar]
"""
import argparse
import json
import math
import os
import sys
import tempfile
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.environ.get("SENSORS", "/mnt/project-files/swarm/sensors"))
from g1_senses import FrameFile
import kin
from room import Room
from where import Where

TOURS = os.environ.get("TOURS", "/dev/shm/tours")


class Tape:
    """A recorded tour as wire states. Truth stays in .truth; the states carry none (pelvis fields are left out)."""

    def __init__(self, seed, lidar=True, folder=TOURS):
        """lidar: True, False, or the seconds after standing at which it dies."""
        z = np.load(f"{folder}/tour_{seed}.npz")
        self.z = {k: z[k] for k in z.files}
        self.truth, self.n, self.n0 = self.z["truth"], len(self.z["q"]), int(self.z["n0"])
        cut = np.concatenate([[0], np.cumsum(self.z["lidar_n"])])
        self.frames = [self.z["lidar"][a:b] for a, b in zip(cut, cut[1:])]
        self.due = {int(t) + 10: k for k, t in enumerate(self.z["lidar_tick"])} if lidar else {}
        if lidar and lidar is not True:
            self.due = {t: k for t, k in self.due.items() if t < self.n0 + lidar * 500}
        self.dir = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.file = FrameFile(self.dir.name + "/lidar.bin", 4000 * 16)

    def states(self):
        z, note = self.z, None
        q, dq, fn, gyro, acc, quat = (z[k].astype(float) for k in ("q", "dq", "fn", "gyro", "acc", "quat"))
        ring = z["ring"].tolist()
        for i in range(self.n):
            t = i + 1
            if t in self.due:
                k = self.due[t]
                self.file.put(self.frames[k].tobytes(), t - 10, len(self.frames[k]), 4)
                note = {"seq": self.file.seq, "tick": t - 10, "n": len(self.frames[k]), "path": self.file.path}
            s = {"imu": {"tick": t, "gyro": gyro[i].tolist(), "acc": acc[i].tolist(), "quat": quat[i].tolist()}}
            if note:
                s["lidar"] = note
            yield {"tick": t, "body": {"foot_fn": fn[i].tolist()}, "motors": {"q": q[i], "dq": dq[i]},
                   "spatial": {"clearance_8": ring[max(0, t // 50 - 1)]}, "senses": s}


def yaw_of(q):
    return math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def where_run(job):
    seed, lidar = job
    tape, w, err, t0 = Tape(seed, lidar), Where(), [], 0.0
    p0 = tape.truth[0, :3] * (1, 1, 0)
    slow = 0.0
    for i, s in enumerate(tape.states()):
        a = time.perf_counter()
        o = w.tick(s)
        a = time.perf_counter() - a
        t0 += a
        slow = max(slow, a)
        T = tape.truth[i]
        up = o["R"][:, 2] @ kin.quat_mat(T[3:7])[:, 2]
        err.append((*(o["pos"] - (T[:3] - p0)), math.degrees(wrap(o["yaw"] - yaw_of(T[3:7]))) if i > tape.n0 else 0, *(o["vel"] - T[7:10]), math.degrees(math.acos(min(1, up)))))
    e = np.array(err)
    xy, tour = np.hypot(e[:, 0], e[:, 1]) * 100, slice(tape.n0, None)
    own = e[tape.n0:, :2] - e[tape.n0, :2]                 # drift since standing up, getup left out
    return {"seed": seed, "end_cm": xy[-1], "end_deg": abs(e[-1, 3]), "max_cm": xy[tour].max(), "rms_cm": math.sqrt((xy[tour] ** 2).mean()), "max_deg": np.abs(e[tour, 3]).max(),
            "z_cm": np.abs(e[tour, 2]).max() * 100, "vel_rms": math.sqrt((e[tour, 4:6] ** 2).sum(1).mean()), "vel_max": np.hypot(e[tour, 4], e[tour, 5]).max(), "since_up": float(np.hypot(*own[-1])) * 100, "rise_cm": xy[:tape.n0].max(),
            "tilt_deg": e[tour, 7].max(), "ms": t0 / tape.n * 1e3, "worst_ms": slow * 1e3, "fits": w.fits}


def reach(p, lo, hi):
    return float(np.linalg.norm(np.maximum(np.maximum(lo - p, p - hi), 0)))


def room_run(job):
    seed, lidar = job
    tape, w, room = Tape(seed, lidar), Where(), Room()
    z, p0 = tape.z, tape.truth[0, :2]
    low = [(b[0][:2], b[1][:2], b[1][2]) for b in z["low"]]
    found, nearest, cost, errs, high, first = [None] * len(low), [9.0] * len(low), 0.0, [], [], None
    ghosts, checks = 0, 0
    solid = [(lo[:2], hi[:2]) for lo, hi in z["boxes"] if lo[2] < 1.05]
    N, S, W, E = z["walls"]
    for i, s in enumerate(tape.states()):
        o = w.tick(s)
        a = time.perf_counter()
        room.tick(s, w)
        cost += time.perf_counter() - a
        T = tape.truth[i]
        if i < tape.n0:
            continue
        if i % 25 == 0:                                                     # each low thing: when is some of it on the map within 10 cm of its true place?
            for k, (lo, hi, h) in enumerate(low):
                d = reach(T[:2], lo, hi)
                if found[k] is None:
                    nearest[k] = min(nearest[k], d)
                    q = np.clip(T[:2], lo, hi) - p0                         # its nearest point, in the robot's frame
                    if room.gap(q) < 0.10:
                        found[k] = (round(d, 2), round((i - tape.n0) / 500, 1))
        if i % 250 == 0:
            c = [f for f in room.fronts if f.rays and f.normal @ (0, -1) > 0.97 and abs(f.offset + (z["front"] - p0[1])) < 0.2 and f.ends[0] < f.ends[1]]
            if c:
                f = max(c, key=lambda f: f.ends[1] - f.ends[0])
                first = first or (i - tape.n0) / 500
                # what matters is the reach: pelvis to front as believed against pelvis to front as it is
                errs.append(((f.distance(o["pos"]) - (z["front"] - T[1])) * 100, (f.height - z["top"]) * 100, i))
    if room._blocked is not None:                                           # ghosts: blocked cells more than 10 cm from anything real
        c = np.flatnonzero(room._mask(0.06, 1.05))
        from room import CELL, HALF, SIDE
        P = np.stack([(c // SIDE + 0.5) * CELL - HALF, (c % SIDE + 0.5) * CELL - HALF], 1) + p0
        inside = (P[:, 0] > W + 0.1) & (P[:, 0] < E - 0.1) & (P[:, 1] > S + 0.1) & (P[:, 1] < N - 0.1)
        real = np.array([min(reach(p, lo, hi) for lo, hi in solid) for p in P])
        ghosts, checks = int((inside & (real > 0.10)).sum()), len(P)
    e = np.array([x[:2] for x in errs]) if errs else np.full((1, 2), np.nan)
    f = next(iter(sorted((f for f in room.fronts if f.rays and f.normal @ (0, -1) > 0.97), key=lambda f: f.ends[0] - f.ends[1])), None)
    return {"seed": seed, "front_end": abs(e[-1, 0]), "front_max": np.abs(e[:, 0]).max(), "front_rms": math.sqrt((e[:, 0] ** 2).mean()), "height_max": np.abs(e[:, 1]).max(), "over_1cm": float((np.abs(e[:, 0]) > 1.0).mean()), "known_s": first if first is not None else math.nan,
            "low": len(low), "found": sum(x is not None for x in found), "ghosts": ghosts, "cells": checks, "ms": cost / tape.n * 1e3, "found_at": found, "heights": [round(float(b[2]), 2) for b in low],
            "nearest": [round(x, 2) for x in nearest], "yaw": math.degrees(room.yaw)}


def show(rows, keys=None):
    keys = keys or [k for k in rows[0] if isinstance(rows[0][k], (int, float))]
    print(" ".join(f"{k:>9}" for k in keys))
    for r in rows:
        print(" ".join(f"{r[k]:9.3f}" if isinstance(r[k], float) else f"{r[k]:9}" for k in keys))
    print(" ".join(f"{max(r[k] for r in rows):9.3f}" for k in keys), " <- worst")


def seeds(text):
    a, _, b = text.partition("-")
    return range(int(a), int(b or a) + 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["where", "room"])
    ap.add_argument("--seeds", default="0-9")
    ap.add_argument("--no-lidar", action="store_true")
    ap.add_argument("--lidar-dies", type=float, default=0, help="seconds after standing")
    ap.add_argument("--out")
    a = ap.parse_args()
    with Pool(4) as pool:
        rows = pool.map({"where": where_run, "room": room_run}[a.what], [(s, a.lidar_dies or not a.no_lidar) for s in seeds(a.seeds)], chunksize=1)
    show(rows)
    if a.what == "room":
        for r in rows:
            print(r["seed"], "low things: heights", r["heights"], "found at (m away, s after standing)", r["found_at"], "nearest while unfound", r["nearest"])
    if a.out:
        json.dump(rows, open(a.out, "w"), indent=1, default=float)
