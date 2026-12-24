#!/usr/bin/env python3
"""Start `hh` runs that wait for their minds.

    wake.py FAMILY ARM MIND [MIND...]      ARM: rule or hardcoded; MIND: 1 to 5
    Needs HH (the hypothesis-harness clone), Q09_STORE and Q09_RUNS. Prints one run folder per mind. Folder names say nothing.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MINDBOX = HERE.parents[1] / "kit" / "mindbox.py"


def start(family, arm, mind):
    variant = f"{family}-o{(mind - 1) % 3 + 1}"
    runs = Path(os.environ["Q09_RUNS"])
    run = runs / hashlib.sha256(f"{family}:{arm}:{mind}".encode()).hexdigest()[:8]
    body = run / "body"
    body.mkdir(parents=True)
    shutil.copytree(HERE / arm, body / "walker", ignore=shutil.ignore_patterns("__pycache__", "*.so"))
    for f in ("propose.py", "BODY.md", "replay.py"):
        shutil.copy(HERE / "brief" / f, body / f)
    with open(runs / "index.jsonl", "a") as f:
        f.write(json.dumps({"run": run.name, "family": family, "arm": arm, "mind": mind, "variant": variant}) + "\n")
    env = dict(os.environ, PYTHONPATH=os.environ["HH"], Q09_RUN=str(run), Q09_VARIANT=variant)
    cmd = [sys.executable, "-m", "hh", "run", str(HERE / "world.py"), "--dir", str(run), "--no-sandbox", "--timeout", "7000", "--max-wakes", "3", "--json",
           "--", "python3", str(MINDBOX), "serve"]
    # hh writes what it says to files next to the run, not inside: the variant's name must stay out of the mind's sight
    log = open(runs / f"{run.name}.log", "w")
    subprocess.Popen(["sh", "-c", '"$@"; touch "$Q09_RUN/finished"', "sh", *cmd], env=env, stdout=log, stderr=log, start_new_session=True)
    return run


if __name__ == "__main__":
    for m in sys.argv[3:]:
        print(start(sys.argv[1], sys.argv[2], int(m)))
