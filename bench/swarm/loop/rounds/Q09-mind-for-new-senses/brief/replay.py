#!/usr/bin/env python3
"""Feed the messages of a log to a body: python3 replay.py walker LOG [LAST_TICK]. Prints its notes as they change."""
import gzip
import json
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
folder = tempfile.mkdtemp() + "/walker"
shutil.copytree(sys.argv[1], folder, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
sys.path.insert(0, folder)
from controller import Controller  # noqa: E402

body, note, start, n = Controller(), None, time.time(), 0
for line in gzip.open(sys.argv[2], "rt"):
    e = json.loads(line)
    if len(sys.argv) > 3 and e["tick"] > int(sys.argv[3]):
        break
    u, n = body.act(e["message"]), n + 1
    if body.note != note:
        note = body.note
        print(e["tick"], note, "command", u, "logged", e["command"])
print(f"{n} messages, {1000 * (time.time() - start) / n:.2f} ms each")
