#!/usr/bin/env python3
"""Score finished bodies on fresh practice trials, resuming where it stopped: score.py OUT NAME=BODY...

OUT/seeds.json is drawn once, at random, when the first call finds none: 12 seeds per family from 500,000 to 999,999. Each trial runs in the kit's own
world and cage. Every trial of every body is one line in OUT/trials.jsonl; raw logs go to OUT/logs/NAME/.
"""
import json
import secrets
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(LOOP))
import loop  # noqa: E402

SPEC = json.loads((LOOP / "kit/g1floor/track.json").read_text())
EACH, WORKERS = 12, 4


def main(out, *bodies):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    seeds, results = out / "seeds.json", out / "trials.jsonl"
    if not seeds.exists():
        rng = secrets.SystemRandom()
        loop.create(seeds, {f: rng.sample(range(500_000, 1_000_000), EACH) for f in SPEC["families"]})
    seeds = json.loads(seeds.read_text())
    done = {(r["name"], r["family"], r["seed"]) for r in map(json.loads, results.read_text().splitlines())} if results.exists() else set()
    lock, local, sha = threading.Lock(), Path(tempfile.mkdtemp(prefix="score-")), {}
    for name, src in (b.split("=", 1) for b in bodies):
        loop.copy_body(Path(src), local / name)
        sha[name] = loop.digest_of(local / name)[:16]

    def one(job):
        name, family, seed = job
        got = loop.trial(SPEC, local / name, family, seed, out / "logs" / name / f"{family}-{seed}.jsonl")
        with lock, results.open("a") as fh:
            fh.write(json.dumps(dict(got, name=name, sha=sha[name])) + "\n")

    jobs = [(name, f, seeds[f][i]) for i in range(EACH) for f in SPEC["families"] for name in sha if (name, f, seeds[f][i]) not in done]
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, jobs))
    print(f"{len(jobs)} trials added")


if __name__ == "__main__":
    main(*sys.argv[1:])
