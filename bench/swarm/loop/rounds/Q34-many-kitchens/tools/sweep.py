#!/usr/bin/env python3
"""The same reach on many doors: sweep.py TASK N OUT BASE_BODY NAME=BODY[:MOTION] ... [--workers 2] [--scene 3000] [--salt x] [--doors 31:56,50:9] [-- extra arguments for reach.py]
Plays N tuning doors from split.pairs; a door whose door.jsonl exists is skipped, so a stopped sweep goes on where it was. Prints the share held per name."""
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import split

args, extra = (sys.argv[1:], []) if "--" not in sys.argv else (sys.argv[1:sys.argv.index("--")], sys.argv[sys.argv.index("--") + 1:])
opt = {"--workers": "2", "--scene": "3000", "--salt": "", "--doors": ""}
for k in list(opt):
    if k in args:
        i = args.index(k); opt[k] = args[i + 1]; del args[i:i + 2]
task, n, out, base, *bodies = args
out = Path(out); out.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get("SIM", "/home/user/sim") + "/venv/bin/python"

DOORS = [tuple(map(int, x.split(":"))) for x in opt["--doors"].split(",")] if opt["--doors"] else split.pairs("tune", int(n), opt["--salt"])


def door(ix):
    i, (layout, style) = ix
    here = out / f"k{layout}-y{style}"; here.mkdir(exist_ok=True)
    if (here / "door.jsonl").exists():
        return
    time.sleep(20 * i if i < int(opt["--workers"]) else 0)            # scenes need most memory while they load
    r = subprocess.run([SIM, str(Path(__file__).with_name("reach.py")), task, str(layout), str(style), opt["--scene"], base, str(here), *bodies, *extra], stdout=subprocess.PIPE, stderr=open(here / "err", "w"), text=True)
    got = [x for x in r.stdout.splitlines() if x.startswith("{")]
    if got:
        (here / "door.jsonl").write_text("\n".join(got) + "\n")
    print(*(got or [f"{layout} {style} failed: see {here}/err"]), sep="\n", flush=True)


with ThreadPoolExecutor(int(opt["--workers"])) as pool:
    list(pool.map(door, enumerate(DOORS)))
share = defaultdict(list)
for f in out.glob("*/door.jsonl"):
    for r in map(json.loads, f.read_text().splitlines()):
        if "name" in r:
            share[r["name"]].append(r.get("held", False))
for k, v in share.items():
    print(f"{k}: {sum(v)} of {len(v)}")
