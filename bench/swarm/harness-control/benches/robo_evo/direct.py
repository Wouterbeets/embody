"""No harness: world and body wired pipe to pipe, mapping already installed (parity control).
RESET=gait|learner|both forgets that part of the body's memory when the telemetry layout changes, which is what an
hh body swap does ("both"); default keeps everything, like embody's separate residents keep the tuner."""
import json
import os
import subprocess
import sys

body, world = sys.argv[1:3]
sys.path.insert(0, body)
w = subprocess.Popen([sys.executable, world], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
import propose as P

reset = os.environ.get("RESET", "")
for line in w.stdout:
    s = json.loads(line)
    if reset and "q" not in s["packet"]:
        if reset in ("gait", "both") and P.gait:
            P.gait.kill()
            P.gait.wait()
            P.gait = None
        if reset in ("learner", "both"):
            P.search = P.Search()
        reset = ""
    bets = P.propose(s)
    w.stdin.write(json.dumps(next(iter(bets.values()))["act"] if bets else None).encode() + b"\n")
    w.stdin.flush()
w.wait()
