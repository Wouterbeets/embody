#!/usr/bin/env python3
"""Play practice trials with the kit's own seeds, spare scenes and score, but the measuring runner:

    many.py NAME BODY OUT_DIR TRIALS_PER_FAMILY [--blind] [--workers 3] [--families A,B] [--from 0]

One result file per trial; those that exist are kept. Trials are the track's standard practice trials.
"""
import argparse
import gzip
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(LOOP), str(LOOP / "kit/kitchen")]
import loop
import play

ap = argparse.ArgumentParser()
ap.add_argument("name"); ap.add_argument("body"); ap.add_argument("out"); ap.add_argument("n", type=int)
ap.add_argument("--blind", action="store_true"); ap.add_argument("--workers", type=int, default=3)
ap.add_argument("--families", default=""); ap.add_argument("--start", type=int, default=0)
a = ap.parse_args()
spec, out = json.loads((LOOP / "kit/kitchen/track.json").read_text()), Path(a.out)
out.mkdir(parents=True, exist_ok=True)
os.environ["BLIND"] = "1" if a.blind else "0"
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
tmp = Path(tempfile.mkdtemp(prefix="many-"))
made = play.ready(a.body, tmp)
play.visit.__defaults__ = (Path(__file__).with_name("measured_task.py"),)      # the kit's visit, with the measuring runner


def one(t):
    family, seed = t
    to = out / f"{a.name}-{family}-{seed}.json"
    if to.exists():
        return
    task, kitchen, scene = play.pick(family, seed)
    at = Path(tempfile.mkdtemp(prefix="visit-", dir=tmp))
    try:
        rec, void = play.usable(made, task, kitchen, scene, play.PRACTICE, at, play.CAP_S)
    except SystemExit as err:
        print("no trial", t, str(err)[-200:], flush=True)
        return
    v = at / "visit"
    if any("rung_error" in (gzip.open if p.suffix == ".gz" else open)(p, "rt").read() for p in [*(v / "state/archive").glob("seg-*[lz]"), *(v / "state").glob("events.jsonl")]):
        print("the body has a fault", t, flush=True)
    got = play.result(rec, task, play.CAP_S)
    thing = [json.loads(x) for x in (v / "thing.jsonl").read_text().splitlines()]
    got.update(family=family, seed=seed, body=a.name, void=void, touched=thing[-1]["touched"], by=thing[-1]["by"], first=thing[0]["thing"], last=thing[-1]["thing"])
    (out / f"{to.stem}.thing.gz").write_bytes(gzip.compress((v / "thing.jsonl").read_bytes()))
    (out / f"{to.stem}.path.gz").write_bytes(gzip.compress((v / "history/ticks.jsonl").read_bytes()))
    to.write_text(json.dumps(got))
    shutil.rmtree(at)
    print(family, seed, kitchen, got.get("held_s"), got.get("guards"), f"touched {got['touched']}", f"{got.get('real_s')} s", flush=True)


fams = [f for f in a.families.split(",") if f] or spec["families"]
trials = [(f, 1000 * (spec["families"].index(f) + 1) + s) for s in range(a.start, a.start + a.n) for f in fams]
with ThreadPoolExecutor(a.workers) as ex:
    list(ex.map(one, trials))
shutil.rmtree(tmp, ignore_errors=True)
