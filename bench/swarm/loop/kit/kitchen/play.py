#!/usr/bin/env python3
"""One kitchen task as one trial: play.py BODY FAMILY SEED LOG [CAP_S]

FAMILY is a RoboCasa task, or "Easy" for one of the three that the first champion hardly ever misses. The seed picks the kitchen and the scene. Practice seeds (below 1,000,000) and exam seeds draw from
two pools that share no kitchen, and the ten held-out kitchens are in neither. The visit itself is the frozen
bench/swarm/kitchens/setup/visit.py, run by one_task.py with the same results, so a trial is one link of the published chain.

Last line of output: {"score", "guards", ...}, or {"body_error"} when the body is to blame. Anything else is the machine's failure.
"""
import ctypes
import fcntl
import gzip
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMBODY = Path(os.environ.get("EMBODY", "/home/user/embody"))
SIM = Path(os.environ.get("SIM", "/home/user/sim"))
RUNNER = HERE / "one_task.py"
STARTS = HERE / "starts.py"

TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet",
         "PickPlaceCounterToSink")
EASY = ("OpenDrawer", "StartCoffeeMachine", "PickPlaceCounterToSink")      # not CloseDrawer: blind bodies kick or bump it shut
HELD_OUT = frozenset(range(6, 61, 6))
EXAM = tuple(k for k in range(12, 61) if k % 6 in (3, 5))        # 15, 17, 21, 23, ... 59: sixteen kitchens that nobody has practised in
PRACTICE = tuple(k for k in range(1, 61) if k not in HELD_OUT and k not in EXAM)
CAP_S, HELD, SPEED = 150.0, 0.8, 0.2        # a held task pays HELD, plus up to SPEED for being quick
SLOTS, SPARE = 3, 5                         # visits at once on a 16 GB machine; scenes to fall back on when one can't be built
HOLD = 500                                  # ticks a task must stay done
SCENES = 100_000                            # scene seeds; the runner's own chain uses 777 + 100 x task


def pick(family, seed):
    """Seed -> (task, kitchen, scene seed). Neighbouring seeds walk through the pool, so N trials visit N different kitchens."""
    pool = PRACTICE if seed < 1_000_000 else EXAM
    if family == "Easy":
        family = EASY[(seed + seed // len(pool)) % len(EASY)]
    if family not in TASKS:
        raise SystemExit(f"unknown family {family!r}")
    kitchen = pool[(seed + 5 * TASKS.index(family)) % len(pool)]
    assert kitchen not in HELD_OUT
    return family, kitchen, 1000 + seed // len(pool) % SCENES


def slot():
    """Wait for one of the machine's places. The lock goes when this process does. The judge's clock stands still while the flag is there."""
    flag = Path(os.environ.get("LOOP_WAITING") or os.devnull)
    if flag.name != "null":
        flag.touch()
    while True:
        for i in range(SLOTS):
            f = open(Path(tempfile.gettempdir()) / f"kitchen-slot-{i}", "w")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if flag.name != "null":
                    flag.unlink(missing_ok=True)
                return f
            except BlockingIOError:
                f.close()
        time.sleep(1)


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


def die_with_parent():
    """A judge that is killed takes its visits along: each holds 3 GB, and the next judge would start three more."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0)


def killed_for_memory():
    """How many processes this machine has shot for lack of memory so far. Such a death is nobody's fault but the machine's."""
    for line in Path("/proc/vmstat").read_text().splitlines():
        if line.startswith("oom_kill "):
            return int(line.split()[1])
    return 0


def visit(body, task, kitchen, scene, out, cap_s, runner=RUNNER):
    """Run the frozen visit for one task. Returns its receipt, or None when RoboCasa could not build the scene.
    A runner that was killed is the machine's failure: taking the next scene then would give two bodies different worlds."""
    if kitchen in HELD_OUT:
        raise SystemExit(f"kitchen {kitchen} is held out")
    env = dict(os.environ, MUJOCO_GL="egl", EMBODY=str(EMBODY))
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    shot = killed_for_memory()
    with open(Path(out) / "world.log", "w") as log:
        ran = subprocess.run([str(SIM / "venv/bin/python"), str(runner), "--body", str(body), "--layout", str(kitchen), "--seed", str(scene),
                        "--tasks", task, "--cap-s", str(cap_s), "--out", str(out)], stdout=log, stderr=log, env=env, preexec_fn=die_with_parent)
    receipt = Path(out) / "receipt.json"
    rec = json.loads(receipt.read_text()) if receipt.exists() else None
    if ran.returncode < 0 or killed_for_memory() > shot and (rec is None or rec["reason"] not in ("all_held", "cap")):
        raise SystemExit(f"the machine stopped the visit (exit {ran.returncode}, memory kills {killed_for_memory() - shot})")
    return rec


def unsound(task, kitchen, scene):
    """What is wrong with a scene's start, from starts.py: a list, empty for a sound start, None when the scene can't be built. No body takes part, so both get the same answer.
    A check that breaks is the machine's failure: guessing would give two bodies different worlds."""
    if kitchen in HELD_OUT:
        raise SystemExit(f"kitchen {kitchen} is held out")
    env = dict(os.environ, MUJOCO_GL="egl", EMBODY=str(EMBODY))
    ran = subprocess.run([str(SIM / "venv/bin/python"), str(STARTS), "--child", str(scene), str(kitchen), task], capture_output=True, text=True, env=env, preexec_fn=die_with_parent)
    said = [json.loads(line) for line in ran.stdout.splitlines() if line.startswith('{"kitchen"')]
    if ran.returncode or len(said) != 1:
        raise SystemExit(f"the check of the start broke (exit {ran.returncode}): {ran.stderr[-300:]}")
    return None if "unbuildable" in said[0] else said[0]["why"]


def given(rec):
    """Done before any body could have moved: held from the first tenth of a second. Kitchen 50 can start with the drawer to close already shut."""
    return any(h["tick"] <= HOLD + 50 for h in rec["holds"].values())


def result(rec, task, cap_s):
    held = rec["holds"].get(task)
    at = held and held["tick"] * 0.002
    out = {"task": task, "score": score_of(at, cap_s), "guards": {"falls": rec["falls"], "invalid": rec["invalid"]}, "held_s": at,
           "kitchen": rec["layout"], "scene": rec["seed"], "sim_s": rec["sim_s"], "real_s": rec["real_s"], "load_s": rec["load_s"],
           "reason": rec["reason"]}
    # after a scene has loaded, only the body can end a visit early or send something unreadable
    if rec["reason"] == "servo_died" or rec["reason"].startswith(("error: JSON", "error: Attr", "error: Type", "error: Value", "error: BrokenPipe", "error: Recursion", "error: Overflow")):
        return {"body_error": rec["reason"]}
    if rec["reason"].startswith("error"):
        raise SystemExit(rec["reason"])
    return out


def usable(body, task, kitchen, scene, pool, tmp, cap_s):
    """Play the first usable scene -> its receipt and the starts passed over. A scene is void when its start is unsound, when it can't be built, or when the task is done from the start.
    After SPARE void scenes, some of them unsound, the next kitchen of the same pool takes over. All of this follows from the seed, so two bodies meet the same scene."""
    void, out = [], Path(tmp) / "visit"
    for kitchen in pool[(first := pool.index(kitchen)):] + pool[:first]:
        before = len(void)
        for spare in range(SPARE):
            here = scene + spare * SCENES
            why = unsound(task, kitchen, here)
            if why:
                void.append([kitchen, here, *why])
                continue
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            rec = visit(body, task, kitchen, here, out, cap_s)
            if rec and why is None:
                raise SystemExit(f"kitchen {kitchen}, scene {here}: the check could not build the scene and the visit could")
            if rec and not given(rec):
                return rec, void
        if len(void) == before:
            break
    if (out / "world.log").exists():
        sys.stderr.write((out / "world.log").read_text()[-1500:])
    raise SystemExit(f"kitchen {kitchen}, scene {scene}, {task}: no usable scene")


def main(body, family, seed, log=None, cap_s=CAP_S):
    task, kitchen, scene = pick(family, int(seed))
    place = slot()      # held until we exit
    with tempfile.TemporaryDirectory(prefix="kitchen-") as tmp:
        made = ready(body, tmp)
        rec, void = usable(made, task, kitchen, scene, PRACTICE if int(seed) < 1_000_000 else EXAM, tmp, float(cap_s))
        out = Path(tmp) / "visit"
        got = result(rec, task, float(cap_s))
        if log:
            with open(log, "w") as f:
                f.write(json.dumps({"trial": [family, int(seed)], "receipt": rec}) + "\n")
                for seg in sorted((out / "state/archive").glob("seg-*")):
                    f.write((gzip.open(seg, "rt") if seg.suffix == ".gz" else open(seg)).read())
                live = out / "state/events.jsonl"
                f.write(live.read_text() if live.exists() else "")
                f.write(json.dumps({"result": got}) + "\n")
        if void:                            # for the judge's record only: the log above doesn't have it
            got["judge"] = {"void_starts": len(void), "why": void}
        print(json.dumps(got))


if __name__ == "__main__":
    die_with_parent()
    main(*sys.argv[1:])
