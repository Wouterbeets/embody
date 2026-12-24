"""An open `steer` bet whose name stops being proposed sends no action until its time runs out, without a word.
Usage: python3 stale_name.py /path/to/hypothesis-harness   (seen on main 73aac72)"""
import sys

sys.path.insert(0, sys.argv[1])
from hh.embody import Loop

loop = Loop()
for t in range(12):
    phase = "a" if t < 4 else "b"  # the body renames its bet at t=4
    step = loop.tick({"t": t, "phase": phase, "done": False}, lambda s: {
        "go_" + s["phase"]: {"act": 1, "steer": True, "within": 10, "expect": {"done": True}}})
    sent = step["bet"]["act"] if step["bet"] else step["steer"]
    print(t, "proposes go_" + phase, "sent", sent, "wake", step["wake"])
