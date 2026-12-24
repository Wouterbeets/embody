#!/usr/bin/env python3
"""Runs one fixture task at a time in the judged visit: state lines in, command lines out. A new episode starts afresh."""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import json
import sys
import time
from pathlib import Path

import numpy as np

from body import Body
from look import Look

SKILL = {"OpenDrawer": ("open_drawer", "r"), "CloseDrawer": ("close_drawer", "r"), "TurnOnSinkFaucet": ("lever", "l"), "StartCoffeeMachine": ("press", "r")}
plain = lambda x: x.tolist() if hasattr(x, "tolist") else str(x)

if __name__ == "__main__":
    log, now, n, cost = open(Path(os.environ.get("SELF_HOME", "/state")) / "events.jsonl", "a", buffering=1), None, 0, 0.0
    for line in sys.stdin:
        s = json.loads(line); t = time.perf_counter()
        key = s["task"]["name"], s.get("ep")
        if key != now:
            now, skill, look = key, SKILL[key[0]], Look(key[0])
            body, told, said = Body(look, *skill), 0, None
        look.tick(s); c = body.tick(s)
        cost += time.perf_counter() - t; n += 1
        for e in body.log[told:]: log.write(json.dumps({"task": key[0], **e}, default=plain) + "\n")
        told = len(body.log)
        if body.hand and body.hand.log and body.hand.log[-1] is not said: said = body.hand.log[-1]; log.write(json.dumps(said, default=plain) + "\n")
        if n % 500 == 0:
            log.write(json.dumps({"t": s["tick"] * .002, "mode": body.mode, "pos": s["body"]["pelvis_pos"], "ms": round(1e3 * cost / n, 3), "fault": repr(getattr(look.eye, "fault", None)),
                "sees": [(x.kind, np.round(x.room, 3), round(x.doubt, 3), round(x.votes, 1)) for x in look.eye.things if x.kind == look.kind]}, default=plain) + "\n")
        sys.stdout.write(json.dumps({k: list(map(float, v)) for k, v in c.items()}, separators=(",", ":")) + "\n"); sys.stdout.flush()
