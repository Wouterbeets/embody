#!/usr/bin/env python3
"""One state in, one command out, every 2 ms. Keeps the log, the checkpoint, and brings a new body back into a running scene.

In process:  Servo().tick(state) -> command.      As a program: state lines on stdin, command lines on stdout.
SELF_HOME holds events.jsonl (append only, rotated) and checkpoint.json.
"""
import gzip
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

import numpy as np

from motor import Body

LOG_CAP, FLUSH, SAVE_EVERY, LOOK_EVERY = 512 * 1024, 500, 10000, 250     # bytes, then ticks


def plain(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    raise TypeError(type(x).__name__)


class Log:
    """Append-only JSON lines. Buffered, flushed once a second, rotated by rename, packed in a thread."""

    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._open()

    def _open(self):
        self.fp = self.path.open("ab", buffering=64 * 1024)
        self.size = self.path.stat().st_size

    def write(self, name, payload):
        raw = json.dumps({"by": "servo", "name": name, "payload": payload}, separators=(",", ":"), default=plain).encode() + b"\n"
        self.fp.write(raw)
        self.size += len(raw)

    def flush(self):
        self.fp.flush()

    def rotate(self):
        self.fp.close()
        old = self.path.with_name(f"events-{time.time_ns()}.jsonl")
        os.rename(self.path, old)
        self._open()

        def pack():
            with old.open("rb") as a, gzip.open(str(old) + ".gz", "wb") as b:
                shutil.copyfileobj(a, b)
            old.unlink()
        threading.Thread(target=pack, daemon=True).start()

    def results(self):
        """Settled bets still in the hot log. A half-written last line is skipped."""
        if not self.path.exists():
            return
        with self.path.open("rb") as f:
            for line in f:
                if b'"bet.result"' in line:
                    try:
                        yield json.loads(line)["payload"]
                    except (ValueError, KeyError):
                        pass


class Servo:
    def __init__(self, home=None, body=None):
        self.home = Path(home or os.environ.get("SELF_HOME", "/state"))
        self.log, self.body = Log(self.home / "events.jsonl"), body or Body()
        self.n, self.saved_at, self.saved, self.started, self.quiet = 0, 0, None, False, {}
        self.restored = False
        self.step = None

    # ---- memory
    def _start(self, state):
        """The first state says whether we woke up inside the scene the checkpoint describes."""
        self.started, path = True, self.home / "checkpoint.json"
        saved = {}
        if path.exists():
            try:
                saved = json.loads(path.read_text())
            except ValueError:
                os.replace(path, path.with_suffix(".bad"))
        self.restored = self.body.restore(saved, self.log.results(), state)
        self.log.write("servo.started", {"tick": state.get("tick", 0), "same_scene": self.restored})

    def save(self, record=None):
        """Atomic: a reader sees the old file or the new one, never half of one."""
        text = json.dumps(record or self.body.record(), separators=(",", ":"), default=plain)
        self.log.flush()
        tmp = self.home / f"checkpoint.{os.getpid()}.tmp"
        tmp.write_text(text)
        os.replace(tmp, self.home / "checkpoint.json")
        self.saved_at = self.n

    def _keep(self):
        """Compared every half second and written when what must survive has changed."""
        if self.n % LOOK_EVERY == 0:
            record = self.body.record()
            key = json.dumps({k: v for k, v in record.items() if k != "scene"}, default=plain)
            if key != self.saved or self.n - self.saved_at >= SAVE_EVERY:
                self.save(record)
                self.saved = key
        if self.n % FLUSH == 0:
            self.log.flush()
            if self.log.size > LOG_CAP:
                self.save()
                self.log.rotate()

    # ---- the hot path
    def tick(self, state):
        if not self.started:
            self._start(state)
        self.n += 1
        self.step, command = self.body.tick(state)
        tick = state.get("tick", 0)
        for r in self.step["result"]:
            self.log.write("bet.result", {"tick": tick, **r})
        if self.step["opened"]:
            self.log.write("bet.opened", {"tick": tick, "id": self.step["bet"]["id"]})
        for e in self.body.pop_events():
            if tick - self.quiet.get(e["name"], -1000) >= 100 or e["name"] != "body.rung_error":
                self.quiet[e["name"]] = tick
                self.log.write(e["name"], {"tick": tick, **e["payload"]})
        self._keep()
        return command

    def close(self):
        self.save()
        self.log.fp.close()


def main():
    servo = Servo()
    for line in sys.stdin:
        command = servo.tick(json.loads(line))
        sys.stdout.write(json.dumps(command, separators=(",", ":"), default=plain) + "\n")
        sys.stdout.flush()
    servo.close()


if __name__ == "__main__":
    main()
