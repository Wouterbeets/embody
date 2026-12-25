#!/usr/bin/env python3
"""Score finished bodies on the same 72 fresh trials, on one machine or several.

    score.py draw OUT.json ROBOT NAME=DIR ...   draw the seeds, 500,000 to 999,999: only once the last body is finished
    score.py play OUT.json K N              play part K of N (from 0) of the trials, every body on each; rerunning continues

Parts are cut by trial, not by body, so a difference between machines touches every body alike.
"""
import json
import os
import random
import secrets
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent / "robot"))
import loop  # noqa: E402
import track  # noqa: E402

HERE = Path(__file__).resolve().parent
PER_FAMILY = 12


def draw(out, robot, *pairs):
    nonce, bodies = secrets.token_hex(16), {n: str(Path(d).resolve().relative_to(HERE.parent)) for n, d in (x.split("=", 1) for x in pairs)}
    r = random.Random(nonce)
    trials = [(f, r.randrange(500_000, 1_000_000)) for f in track.spec(robot)["families"] for _ in range(PER_FAMILY)]
    loop.create(out, {"nonce": nonce, "at": loop.stamp(), "robot": robot, "bodies": bodies, "sha": {n: loop.digest_of(HERE.parent / b) for n, b in bodies.items()}, "trials": trials})


def play(out, k, n):
    out = Path(out).resolve()
    plan, rows = loop.read(out), out.with_name(f"{out.stem}-part{k}.jsonl")
    bodies = {name: HERE.parent / b for name, b in plan["bodies"].items()}
    assert plan["sha"] == {name: loop.digest_of(b) for name, b in bodies.items()}, "a body changed after the seeds were drawn"
    done = {(x["body"], x["family"], x["seed"]) for x in map(json.loads, rows.read_text().splitlines())} if rows.exists() else set()
    tmp = Path(tempfile.mkdtemp(prefix="score-"))

    def one(name, family, seed):
        d, log = tmp / f"{name}-{family}-{seed}", out.parent / f"{out.stem}-logs" / name / f"{family}-{seed}.jsonl"
        shutil.copytree(bodies[name], d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
        got = loop.trial(track.spec(plan["robot"]), d, family, seed, log)
        shutil.rmtree(d)
        end = {}                                # a body that dies at once leaves no log
        if Path(f"{log}.gz").exists():
            with loop.gzip.open(f"{log}.gz", "rt") as fh:
                end = json.loads(fh.read().splitlines()[-1]).get("result", {})
        return dict(got, body=name, **{k: end.get(k) for k in ("uptime", "progress_m", "skated_m")})

    # trial by trial, not body by body: a slow moment of the machine then touches every body alike
    todo = [(b, f, s) for f, s in plan["trials"][int(k)::int(n)] for b in bodies if (b, f, s) not in done]
    with ThreadPoolExecutor(os.cpu_count()) as ex, rows.open("a") as fh:
        for i, job in enumerate(as_completed([ex.submit(one, *t) for t in todo]), 1):
            fh.write(json.dumps(job.result()) + "\n")
            fh.flush()
            if i % 100 == 0:
                print(i, "of", len(todo), flush=True)


if __name__ == "__main__":
    {"draw": draw, "play": play}[sys.argv[1]](*sys.argv[2:])
