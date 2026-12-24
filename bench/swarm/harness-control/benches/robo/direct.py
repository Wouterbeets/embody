"""No harness: the same world and body wired pipe to pipe, with every adapter already installed (parity control)."""
import json, os, re, subprocess, sys
from pathlib import Path
body, world = sys.argv[1:3]
sys.path.insert(0, body)
w = subprocess.Popen([sys.executable, world], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
from propose import propose
for line in w.stdout:
    bets = propose(json.loads(line))
    w.stdin.write(json.dumps(next(iter(bets.values()))["act"] if bets else None).encode() + b"\n")
    w.stdin.flush()
w.wait()
