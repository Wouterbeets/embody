#!/usr/bin/env python3
"""One kitchen task as one trial: play.py BODY FAMILY SEED LOG [CAP_S]

FAMILY is the RoboCasa task. The seed picks the kitchen and the scene. Practice seeds (below 1,000,000) and exam seeds draw from
two pools that share no kitchen, and the ten held-out kitchens are in neither. The visit itself is the frozen
bench/swarm/kitchens/setup/visit.py, run by one_task.py with the same results, so a trial is one link of the published chain.

Last line of output: {"score", "guards", ...}, or {"body_error"} when the body is to blame. Anything else is the machine's failure.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMBODY = Path(os.environ.get("EMBODY", "/home/user/embody"))
SIM = Path(os.environ.get("SIM", "/home/user/sim"))
RUNNER = HERE / "one_task.py"

TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet",
         "PickPlaceCounterToSink")
HELD_OUT = frozenset(range(6, 61, 6))
EXAM = tuple(k for k in range(15, 61, 3) if k not in HELD_OUT)                       # 15, 21, 27, ... 57
PRACTICE = tuple(k for k in range(1, 61) if k not in HELD_OUT and k not in EXAM)
CAP_S, HELD, SPEED = 90.0, 0.8, 0.2         # a held task pays HELD, plus up to SPEED for being quick
SCENES = 100_000                            # scene seeds; the runner's own chain uses 777 + 100 x task


def pick(family, seed):
    """Seed -> (kitchen, scene seed). Neighbouring seeds walk through the pool, so N trials visit N different kitchens."""
    if family not in TASKS:
        raise SystemExit(f"unknown family {family!r}")
    pool = PRACTICE if seed < 1_000_000 else EXAM
    kitchen = pool[(seed + 5 * TASKS.index(family)) % len(pool)]
    assert kitchen not in HELD_OUT
    return kitchen, 1000 + seed // len(pool) % SCENES


def score_of(held_at, cap_s):
    return 0.0 if held_at is None else round(HELD + SPEED * max(0.0, 1 - held_at / cap_s), 5)


def ready(body, tmp):
    """The store keeps no compiled files, so build them from the body's own sources, outside the jail as the runner needs."""
    dst = Path(tmp) / "body"
    shutil.copytree(body, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
    for c in dst.glob("*.c"):
        r = subprocess.run(["gcc", "-O3", "-march=x86-64-v3", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", "-pthread",
                            str(c), "-o", str(dst / f"lib{c.stem}.so"), "-lm"], capture_output=True, text=True)
        if r.returncode:
            print(json.dumps({"body_error": f"{c.name} does not compile: {r.stderr[-300:]}"}))
            sys.exit(0)
    return dst


def visit(body, task, kitchen, scene, out, cap_s):
    """Run the frozen visit for one task. Returns its receipt, or None when no scene was ever built."""
    if kitchen in HELD_OUT:
        raise SystemExit(f"kitchen {kitchen} is held out")
    env = dict(os.environ, MUJOCO_GL="egl", EMBODY=str(EMBODY))
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    with open(Path(out) / "world.log", "w") as log:
        subprocess.run([str(SIM / "venv/bin/python"), str(RUNNER), "--body", str(body), "--layout", str(kitchen), "--seed", str(scene),
                        "--tasks", task, "--cap-s", str(cap_s), "--out", str(out)], stdout=log, stderr=log, env=env)
    receipt = Path(out) / "receipt.json"
    return json.loads(receipt.read_text()) if receipt.exists() else None


def result(rec, task, cap_s):
    held = rec["holds"].get(task)
    at = held and held["tick"] * 0.002
    out = {"score": score_of(at, cap_s), "guards": {"falls": rec["falls"], "invalid": rec["invalid"]}, "held_s": at,
           "kitchen": rec["layout"], "scene": rec["seed"], "sim_s": rec["sim_s"], "real_s": rec["real_s"], "load_s": rec["load_s"],
           "reason": rec["reason"]}
    # after a scene has loaded, only the body can end a visit early or send something unreadable
    if rec["reason"] == "servo_died" or rec["reason"].startswith(("error: JSON", "error: Attr", "error: Type", "error: Value", "error: BrokenPipe")):
        return {"body_error": rec["reason"]}
    if rec["reason"].startswith("error"):
        raise SystemExit(rec["reason"])
    return out


def main(body, family, seed, log=None, cap_s=CAP_S):
    kitchen, scene = pick(family, int(seed))
    with tempfile.TemporaryDirectory(prefix="kitchen-") as tmp:
        out = Path(tmp) / "visit"
        out.mkdir()
        rec = visit(ready(body, tmp), family, kitchen, scene, out, float(cap_s))
        if rec is None:
            sys.stderr.write((out / "world.log").read_text()[-1500:])
            raise SystemExit(f"kitchen {kitchen}, scene {scene}, {family}: no scene")
        got = result(rec, family, float(cap_s))
        if log:
            with open(log, "w") as f:
                f.write(json.dumps({"trial": [family, int(seed)], "receipt": rec}) + "\n")
                for seg in sorted((out / "state/archive").glob("seg-*")):
                    f.write((gzip.open(seg, "rt") if seg.suffix == ".gz" else open(seg)).read())
                live = out / "state/events.jsonl"
                f.write(live.read_text() if live.exists() else "")
                f.write(json.dumps({"result": got}) + "\n")
        print(json.dumps(got))


if __name__ == "__main__":
    main(*sys.argv[1:])
