#!/usr/bin/env python3
"""Score bodies on version 2 of the floor, on the same trials, resuming where it stopped.

    score.py OUT EACH LOW HIGH NAME=BODY...

OUT/seeds.json is drawn once, at random: EACH seeds per family from LOW to HIGH. Every trial of every body is one line in OUT/trials.jsonl; raw logs
go to OUT/logs/NAME/. The world runs from a temporary copy of the loop with this round's g1floor2 in its kit, so the shared kit stays as it is.
"""
import json
import secrets
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROUND = Path(__file__).resolve().parents[1]
WORKERS = 4


def lab():
    """A copy of the loop with the new floor in its kit; returns the loop module of that copy."""
    src, dst = ROUND.parents[1], Path(tempfile.mkdtemp(prefix="lab-"))
    skip = shutil.ignore_patterns("__pycache__")
    shutil.copy2(src / "loop.py", dst)
    shutil.copytree(src / "kit", dst / "kit", ignore=skip)
    shutil.copytree(ROUND / "kit/g1floor2", dst / "kit/g1floor2", ignore=skip, dirs_exist_ok=True)
    sys.path.insert(0, str(dst))
    import loop
    return loop, json.loads((dst / "kit/g1floor2/track.json").read_text())


def main(out, each, low, high, *bodies):
    loop, spec = lab()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    seeds, results = out / "seeds.json", out / "trials.jsonl"
    if not seeds.exists():
        rng = secrets.SystemRandom()
        loop.create(seeds, {f: rng.sample(range(int(low), int(high)), int(each)) for f in spec["families"]})
    seeds = json.loads(seeds.read_text())
    done = {(r["name"], r["family"], r["seed"]) for r in map(json.loads, results.read_text().splitlines())} if results.exists() else set()
    lock, local, sha = threading.Lock(), Path(tempfile.mkdtemp(prefix="score-")), {}
    for name, src in (b.split("=", 1) for b in bodies):
        loop.copy_body(Path(src), local / name)
        sha[name] = loop.digest_of(local / name)[:16]

    def one(job):
        name, family, seed = job
        got = loop.trial(spec, local / name, family, seed, out / "logs" / name / f"{family}-{seed}.jsonl")
        with lock, results.open("a") as fh:
            fh.write(json.dumps(dict(got, name=name, sha=sha[name])) + "\n")

    jobs = [(name, f, seeds[f][i]) for i in range(len(seeds["plain"])) for f in spec["families"] for name in sha if (name, f, seeds[f][i]) not in done]
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, jobs))
    print(f"{len(jobs)} trials added")


if __name__ == "__main__":
    main(*sys.argv[1:])
