#!/usr/bin/env python3
"""Bench body: the getup grower's network from the floor, then walk.py. Hands over once steady."""
import json
import sys

from getup import GetUp, is_down
from walk import Walk

CALM = 100          # ticks upright before the walk takes over


class Servo:
    def __init__(self):
        self.getup, self.walk, self.up, self.calm = GetUp(), Walk(), False, 0

    def tick(self, state):
        b = state["body"]
        if self.up and is_down(b): self.up, self.calm = False, 0; self.getup.reset()
        if not self.up:
            steady = b["pelvis_pos"][2] > .66 and b["upright"] > .92 and sum(b["foot_fn"]) > 100
            self.calm = self.calm + 1 if steady else 0
            self.up = self.calm >= CALM
        if self.up: return self.walk.tick(state, (state.get("goal") or {}).get("vel"))
        return self.getup.tick(state)


if __name__ == "__main__":
    servo = Servo()
    for line in sys.stdin:
        print(json.dumps(servo.tick(json.loads(line)), separators=(",", ":")), flush=True)
