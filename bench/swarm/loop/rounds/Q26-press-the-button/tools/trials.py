#!/usr/bin/env python3
"""Play button trials, three at a time:  trials.py OUT NAME BODY KITCHENS [--scene 1000] [--plays 1] [--cap 150] [--task TurnOnMicrowave] [--eye]

KITCHENS is a list like 13,34,40. A trial with a result is skipped, so the same command resumes. A visit's folder stays in OUT/NAME-kK-SCENE-PLAY/.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "kit/kitchen"))
import play  # noqa: E402

ap = argparse.ArgumentParser()
for name in ("out", "name", "body", "kitchens"):
    ap.add_argument(name)
ap.add_argument("--scene", type=int, default=1000)
ap.add_argument("--plays", type=int, default=1)
ap.add_argument("--cap", type=float, default=play.CAP_S)
ap.add_argument("--task", default="TurnOnMicrowave")
ap.add_argument("--eye", action="store_true")
ap.add_argument("--workers", type=int, default=3)
a = ap.parse_args()
OUT = Path(a.out).resolve()
OUT.mkdir(parents=True, exist_ok=True)
if a.eye:
    os.environ["RECORD_EYE"] = "1"


def one(kitchen, n):
    assert kitchen in play.PRACTICE, f"kitchen {kitchen} is not for practice"
    dst = OUT / f"{a.name}-k{kitchen}-{a.scene}-{n}"
    if (dst / "result.json").exists():
        return
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir()
    with tempfile.TemporaryDirectory(prefix="button-") as tmp:
        t0 = time.time()
        place = play.slot()
        try:
            body = play.ready(a.body, tmp)
            for spare in range(play.SPARE):
                rec = play.visit(body, a.task, kitchen, a.scene + spare * play.SCENES, dst, a.cap, HERE / "record.py")
                if rec and not play.given(rec):
                    break
            got = play.result(rec, a.task, a.cap) if rec else {"no_scene": (dst / "world.log").read_text()[-300:]}
        except SystemExit as err:
            got = {"machine_error": repr(err)}
        place.close()
    shutil.rmtree(dst / "view", ignore_errors=True)
    got = {"id": dst.name, "kitchen": kitchen, **got, "total_s": round(time.time() - t0)}
    if "machine_error" not in got:
        (dst / "result.json").write_text(json.dumps(got) + "\n")
    print({k: got.get(k) for k in ("id", "held_s", "guards", "sim_s", "total_s", "body_error", "no_scene", "machine_error") if got.get(k) is not None}, flush=True)


with ThreadPoolExecutor(a.workers) as pool:
    for f in [pool.submit(one, int(k), n) for n in range(1, a.plays + 1) for k in a.kitchens.split(",")]:
        f.result()
