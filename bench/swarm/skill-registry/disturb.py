"""Does installing a skill upset the walk? Straight walking at 2 m/s for 8 s; the kick is installed from second 2 on.

    python disturb.py --seeds 0:4 [--out results/disturb.jsonl]

Arms:
  none       no install: the same walk, step for step, as the yardstick
  warm       this body's way: another process fetches and checks, the running body loads the files between two decisions
  warm-1cpu  the same with the walking and the installing squeezed onto one processor core
  restart    the harness's present way: after the swap the old body process ends and a new one starts and loads
  inline     the control loop does everything itself and answers nobody meanwhile
In the two warm arms the robot's clock runs in real time next to the real installer. Whatever makes a decision late, loading included,
is charged: the joints hold their last targets for every 20 ms missed. In `restart` and `inline` the pause is measured for real
(a new process up to its first decision; a complete install) and then played as that many missed decisions."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import install
from lean import HERE, TICK, Body, load
from picker import cards

NAME, AT, END = "penalty-kick", 100, 400
FIRST = """
import sys; sys.path.insert(0, %r)
from pathlib import Path
from lean import Body, Gait, Policy, g1, load
import numpy as np
b = Body.__new__(Body)                      # the new process has the robot's wire, not its simulator
Policy(g1.HERE / "g1_run.npz")(np.zeros((1, 103), np.float32)); load(Path(%r), %r)
print("first decision", flush=True)
"""


def restart_pause(folder):
    t0 = time.monotonic()
    p = subprocess.Popen([sys.executable, "-c", FIRST % (str(HERE), str(folder), NAME)], stdout=subprocess.PIPE)
    p.stdout.readline()
    took = time.monotonic() - t0
    p.wait()
    return took


def walk(seed, arm):
    if arm == "warm-1cpu":
        os.sched_setaffinity(0, {sorted(os.sched_getaffinity(0))[0]})
    tmp = Path(tempfile.mkdtemp(prefix="disturb-"))
    root, card = install.new_body(tmp), cards()[NAME]
    b, held, late, worst, job, done, path, fell = Body(seed), 0, 0, 0.0, None, None, [], None
    b.d.qpos[b.p.bq + 1] = 40.0                                     # no ball in the way
    live = arm.startswith("warm")
    clock = time.monotonic()
    for t in range(END):
        spent = time.perf_counter()
        if t == AT:
            if live:
                job = subprocess.Popen([sys.executable, str(HERE / "install.py"), "add", str(root), NAME, "--pace"], stdout=subprocess.PIPE, text=True)
            elif arm != "none":
                t0 = time.monotonic()
                out = install.add(root, NAME, card)
                assert out["ok"], out
                full = time.monotonic() - t0 + sum(install.TRIP + f["bytes"] / install.RATE for f in card["files"])
                pause = restart_pause(root / "skills" / NAME) if arm == "restart" else full
                hold_from = AT + (int(full / TICK) if arm == "restart" else 0)
                held_until, done = hold_from + int(pause / TICK), {"pause_s": round(pause, 3)}
                spent = time.perf_counter()
        if job and done is None and job.poll() is not None:
            out = json.loads(job.stdout.read())
            assert out["ok"], out
            t1 = time.perf_counter()
            load(root / "skills" / NAME, NAME).Skill(root / "skills" / NAME, b)
            done = {"at": t, "load_ms": round(1e3 * (time.perf_counter() - t1), 1)}
        err = b.r.yaw()[0] + np.clip(0.5 * b.r.pos[0, 1], -0.5, 0.5)
        q = b.walk(2.0, np.clip(-3 * err, -1, 1))
        ms = 1e3 * (time.perf_counter() - spent)
        if t >= AT:
            worst = max(worst, ms)
        if done and "pause_s" in done and hold_from <= t < held_until:
            q = b.last_q
            held += 1
        for _ in range(int(ms // (1e3 * TICK)) if live else 0):     # this decision came too late: the wire kept the old one
            held += 1
            b.step(b.last_q)
        b.step(q)
        path.append(b.r.pos[0].tolist())
        if b.low >= 10 and fell is None:
            fell = t
        if live:
            ahead = clock + (t + 1) * TICK - time.monotonic()
            if ahead > 0:
                time.sleep(ahead)
            else:
                late = max(late, -ahead)
    shutil.rmtree(tmp, ignore_errors=True)
    return {"seed": seed, "arm": arm, "fell": fell is not None, "held": held, "worst_ms": round(worst, 2), "behind_s": round(late, 3), "done": done, "path": np.round(path, 5).tolist()}


def main():
    import multiprocessing as mp
    import pitch
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:4"); ap.add_argument("--out"); ap.add_argument("--arms", nargs="*", default=["none", "warm", "warm-1cpu", "restart", "inline"])
    a = ap.parse_args()
    pitch._library()
    lo, hi = map(int, a.seeds.split(":"))
    rows = []
    for arm in a.arms:                       # timed arms get the machine to themselves, one walk at a time
        with mp.get_context("spawn").Pool(4 if arm == "none" else 1, maxtasksperchild=None) as pool:
            rows += pool.starmap(walk, [(s, arm) for s in range(lo, hi)], chunksize=1)
    base = {r["seed"]: np.array(r["path"]) for r in rows if r["arm"] == "none"}
    for arm in a.arms:
        x = [r for r in rows if r["arm"] == arm]
        for r in x:
            r["apart_cm"] = round(100 * float(np.linalg.norm(np.array(r.pop("path")) - base[r["seed"]], axis=1).max()), 3) if r["seed"] in base else None
        d = [r["done"] or {} for r in x]
        print(f"{arm:10s} falls {sum(r['fell'] for r in x)} of {len(x)} | missed decisions {np.mean([r['held'] for r in x]):.1f} | slowest decision {max(r['worst_ms'] for r in x):.1f} ms"
              f" | furthest from the undisturbed walk {max(r['apart_cm'] for r in x):.2f} cm | {d[0]} | most behind real time {max(r['behind_s'] for r in x):.2f} s")
    if a.out:
        Path(a.out).write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
