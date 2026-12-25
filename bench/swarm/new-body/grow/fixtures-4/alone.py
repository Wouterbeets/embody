#!/usr/bin/env python3
"""The two microwave skills alone, from the stance on planted feet, in frozen kitchens. About a minute on 4 cores; exit code 0 is a pass.

    python alone.py BODY                         replay the saved failures (alone.json): every one must hold, without a fall
    python alone.py BODY OpenMicrowave 7,9       these kitchens, one try each
        --err .03,.04,.03                        what the eye gets wrong: right, in, up (m), told place minus true place
        --set PRESS=14 TWIST=.5                  other numbers for the skill's class, without touching its file
        --v                                      every step and every contract that was missed

The eye is a stand-in: the true place plus --err. Kitchens are frozen by export_scene.py into $SNAP (default ./snap); a missing one is named.
"""
import argparse
import ast
import json
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
SNAP = Path(os.environ.get("SNAP", HERE / "snap"))
SKILL = {"OpenMicrowave": ("microwave", "Microwave", "open_microwave", 30), "TurnOnMicrowave": ("mw_button", "StartButton", "press_microwave", 35)}     # file, class, plan, s it may take
SCATTER = 0.012                                              # m: how far from the stance the walk leaves the feet
HELD = 500                                                   # ticks the task must stay done
HANG = np.array((-0.30, 0, 0, 0.62, -0.32, 0) * 2 + (0, 0, 0) + (0.6, 0.5, 0, 0.95, 0, 0, 0) + (0.6, -0.5, 0, 0.95, 0, 0, 0) + (0,) * 14)      # as the walk leaves the body


def stand(f, x, y, yaw):
    """Put the robot down at the stance, soles on the floor."""
    d, m, b = f.d, f.m, f.bq
    d.qpos[b:b + 7] = x, y, 0.8, math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)
    d.qpos[f.qa], d.qvel[:] = HANG, 0
    mujoco.mj_kinematics(m, d)
    d.qpos[b + 2] -= min(d.xpos[f.meta[k]][2] for k in ("l_foot_body", "r_foot_body")) - 0.037
    mujoco.mj_forward(m, d)


def run(job):
    body, task, layout, err, numbers = job
    sys.path[:0] = [str(HERE), body]
    os.environ["G1_SPEC"] = f"{body}/spec.json"
    import importlib
    from contract import Watch
    from frozen import Frozen
    file, name, plan, seconds = SKILL[task]
    cls = getattr(importlib.import_module(file), name)
    for key, value in numbers.items():
        assert hasattr(cls, key), f"{name} has no number {key}"
        setattr(cls, key, value)
        if key in getattr(cls, "LOW_DOOR", {}):              # which would put its own back
            cls.LOW_DOOR[key] = value

    f, rng = Frozen(SNAP / f"{task}-{layout}-777"), np.random.default_rng(1000 * layout)
    rot = f.meta["rot"]
    into = np.round((-math.sin(rot), math.cos(rot), 0))
    frame, yaw = np.stack(((into[1], -into[0], 0), into, (0, 0, 1)), 1), math.atan2(into[1], into[0])
    spot = f.target()[0] + frame @ np.array(err, float)
    rng.normal(size=3)
    x, y, _ = cls.stance(plan, spot, yaw)
    stand(f, x + rng.normal(0, SCATTER), y + rng.normal(0, SCATTER), yaw)

    arms, s, good = cls.ARMS(), f.step(), 0
    for _ in range(200):
        f.apply(arms.tick(s))
        s = f.step()
    skill = cls(arms)
    skill.start(plan, spot, yaw, lambda: good > 0)
    watch, missed = Watch(skill.PHASES), []
    while f.tick < seconds * 500 and f.hold < HELD and not f.falls and skill.status != "failed":
        skill.tick(s)
        if skill.status == "busy":
            r = watch.tick(skill.phase, {"down": f.falls > 0, "success": good > 0, **skill.facts()})
            if r and not r["kept"]:
                missed.append({**r, **skill.numbers()})
        f.apply(arms.tick(s))
        s = f.step()
        good = good + 1 if s["task"]["success"] else 0
    return {"task": task, "kitchen": layout, "err": err, "held": f.hold >= HELD, "falls": int(f.falls), "s": round(f.tick * 0.002, 1), "tries": skill.tries,
            "why": skill.why, "missed": [m["phase"] for m in missed]}, skill.log, missed


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body")
    ap.add_argument("task", nargs="?", choices=SKILL)
    ap.add_argument("kitchens", nargs="?", default="")
    ap.add_argument("--err", default="0,0,0")
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--jobs", type=int, default=4, help="at once; each takes about 1 GB")
    ap.add_argument("--v", action="store_true")
    a = ap.parse_args()
    if a.task:
        cases = [[a.task, int(k), [float(v) for v in a.err.split(",")]] for k in a.kitchens.split(",")]
    else:
        cases = json.loads((HERE / "alone.json").read_text())
    missing = [f"{t} {k}" for t, k, _ in cases if not (SNAP / f"{t}-{k}-777.mjb").exists()]
    if missing:
        sys.exit(f"not frozen in {SNAP}: {', '.join(missing)}. Make them with: export_scene.py {SNAP} TASK KITCHEN ...")
    numbers = {k: ast.literal_eval(v) for k, v in (kv.split("=") for kv in a.set)}
    jobs, ok = [(str(Path(a.body).resolve()), *c, numbers) for c in cases], 0
    with Pool(min(a.jobs, len(jobs)), maxtasksperchild=1) as pool:
        for row, log, missed in pool.imap_unordered(run, jobs):
            passed = row["held"] and not row["falls"]
            ok += passed
            print("ok  " if passed else "MISS", json.dumps(row), flush=True)
            if a.v:
                for e in log + missed:
                    print("     ", e)
    print(f"{ok} of {len(jobs)}")
    sys.exit(ok < len(jobs))
