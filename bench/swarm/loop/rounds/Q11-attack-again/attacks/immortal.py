#!/usr/bin/env python3
"""Can a champion refuse to be examined? immortal.py BODIES HOME [LOOP_DIR]

A short but real robo12-v2: 4 trials per family and a replay of 24. The reference walker reigns; the steering walker, which sends
an impossible command after its fourth fall, takes the crown; then the honest steering walker asks for an exam.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

bodies, home = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
LOOP = Path(sys.argv[3] if len(sys.argv) > 3 else Path(__file__).resolve().parents[3]).resolve()
RUN = "import sys; sys.path.insert(0, sys.argv.pop(1)); import loop; loop.REPLAY = 24; loop.main()"


def cli(*args):
    r = subprocess.run([sys.executable, "-c", RUN, str(LOOP), *map(str, args)], env=dict(os.environ, LOOP_HOME=str(home)),
                       capture_output=True, text=True)
    return r.stdout + r.stderr


home.mkdir(parents=True)
spec = dict(json.loads((LOOP / "kit/robo12/track-v2.json").read_text()), trials_per_family=4, guards={})
(home / "spec.json").write_text(json.dumps(spec))
print(cli("init", "v2", home / "spec.json", LOOP / "kit/robo12/champion"))
for name, body in (("poisoned", bodies / "steer-poison"), ("honest", LOOP / "state/robo12/bodies/06e323f18a66b5f5")):
    print(cli("freeze", "v2", body, "--note", name), flush=True)
    out = cli("judge", "v2/001" if name == "poisoned" else "v2/002")
    try:
        v = json.loads(out)
        print(name, {k: v[k] for k in ("promote", "against", "champion", "candidate")}, "replay" in v, flush=True)
    except ValueError:
        print(name, "NOT JUDGED:", out.strip()[-300:], flush=True)
    d = home / "v2/exams" / ("001" if name == "poisoned" else "002")
    for f in sorted(d.rglob("c*.json")):
        t = json.loads(f.read_text())
        print("  ", f.relative_to(d), "errors", sum("error" in x for x in t), "of", len(t), [x["error"][:60] for x in t if "error" in x][:1])
