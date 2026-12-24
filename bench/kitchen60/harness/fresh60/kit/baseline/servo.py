#!/usr/bin/env python3
"""500 Hz servo entrypoint. Editable in workspace; snapshotted and smoke-tested by ./install."""
import json
import os
import sys
from pathlib import Path

from embody import Loop
from motor import Body
from self import Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"


class FileHistory:
    """Append-only JSONL history backed by SELF_HOME/events.jsonl."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)
        self._fp = self.path.open("a", encoding="utf-8", buffering=1)

    def __iter__(self):
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def append(self, batch):
        for event in batch:
            self._fp.write(json.dumps(event, separators=(",", ":")) + "\n")
        self._fp.flush()
        return list(batch)


def main():
    history = FileHistory(EVENTS_PATH)
    mem = Self(history, by="servo")
    loop = Loop()
    with EVENTS_PATH.open("r", encoding="utf-8") as fh:
        loop.replay(fh)
    body = Body()
    for line in sys.stdin:
        state = json.loads(line)
        if hasattr(body, "observe"):
            body.observe(state, mem)
        step = loop.tick(state, body.propose)
        name = "embody.wake" if step["wake"] else "embody.step"
        mem.hear({"name": name, "payload": step})
        if hasattr(body, "after_step"):
            body.after_step(step, mem)
        out = {
            "bet": step.get("bet"),
            "result": step.get("result"),
            "wake": step.get("wake"),
        }
        print(json.dumps(out, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
