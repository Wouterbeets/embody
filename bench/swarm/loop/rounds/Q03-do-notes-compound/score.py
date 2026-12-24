#!/usr/bin/env python3
"""Score finished bodies on the same fresh trials: score.py OUT.json NAME=BODY_DIR ...

The seeds are drawn here, 500,000 to 999,999, so run it only once the last body is finished. Rerunning continues an interrupted run.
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
import loop  # noqa: E402

SPEC = json.loads((loop.HERE / "kit/robo12/track.json").read_text())


def main(out, *pairs):
    out, bodies = Path(out), dict(x.split("=", 1) for x in pairs)
    if not out.exists():
        nonce, sha = secrets.token_hex(16), {n: loop.digest_of(b) for n, b in bodies.items()}
        r = random.Random(nonce)
        trials = [(f, r.randrange(500_000, 1_000_000)) for f in SPEC["families"] for _ in range(SPEC["trials_per_family"])]
        loop.create(out, {"nonce": nonce, "at": loop.stamp(), "sha": sha, "trials": trials})
    plan, rows = loop.read(out), out.with_suffix(".jsonl")
    assert plan["sha"] == {n: loop.digest_of(b) for n, b in bodies.items()}, "a body changed after the seeds were drawn"
    done = {(x["body"], x["family"], x["seed"]) for x in map(json.loads, rows.read_text().splitlines())} if rows.exists() else set()
    tmp = Path(tempfile.mkdtemp(prefix="score-"))

    def one(name, family, seed):
        d, log = tmp / f"{name}-{family}-{seed}", out.parent / f"{out.stem}-logs" / name / f"{family}-{seed}.jsonl"
        shutil.copytree(bodies[name], d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
        got = loop.trial(SPEC, d, family, seed, log)
        shutil.rmtree(d)
        with loop.gzip.open(f"{log}.gz", "rt") as fh:
            end = json.loads(fh.read().splitlines()[-1]).get("result", {})
        return dict(got, body=name, uptime=end.get("uptime"), progress_m=end.get("progress_m"))

    # trial by trial, not body by body: a slow moment of the machine then touches every body alike
    todo = [(n, f, s) for f, s in plan["trials"] for n in bodies if (n, f, s) not in done]
    with ThreadPoolExecutor(os.cpu_count()) as ex, rows.open("a") as fh:
        for i, job in enumerate(as_completed([ex.submit(one, *t) for t in todo]), 1):
            fh.write(json.dumps(job.result()) + "\n")
            fh.flush()
            if i % 100 == 0:
                print(i, "of", len(todo), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
