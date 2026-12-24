#!/usr/bin/env python3
"""mailwatch.py RUN OUT: note when the harness's letter arrives and when the agent hands back its edit."""
import json, sys, time
from pathlib import Path
run, box = Path(sys.argv[1]), Path(sys.argv[1]) / "try/.mindbox"
ev, end = [], time.time() + 900
while time.time() < end:
    for name in ("letter", "done"):
        if (box / name).exists() and name not in [k for k, _ in ev[-2:]][-1:]:
            ev.append((name, round(time.time(), 2)))
            Path(sys.argv[2]).write_text(json.dumps(ev))
    if len(ev) >= 2 and not box.exists() and time.time() - ev[-1][1] > 45: break
    time.sleep(.02)
