#!/usr/bin/env python3
"""New body, version 1: get up, then stand and walk. A fall at any time goes back to getting up."""
import json
import sys

from getup import GetUp, is_down
from walk import Walk


class Servo:
    def __init__(self):
        self.getup, self.walk, self.down = GetUp(), Walk(), True

    def tick(self, state):
        if not self.down and is_down(state["body"]):
            self.down = True
            self.getup.reset()
        if self.down:
            command = self.getup.tick(state)
            if not self.getup.done(state):
                return command
            self.down = False
            self.walk.reset()
        return self.walk.tick(state, (state.get("goal") or {}).get("vel") or (0.0, 0.0, 0.0))


if __name__ == "__main__":
    servo = Servo()
    for line in sys.stdin:
        command = servo.tick(json.loads(line))
        print(json.dumps({k: list(map(float, v)) for k, v in command.items()}, separators=(",", ":")), flush=True)
