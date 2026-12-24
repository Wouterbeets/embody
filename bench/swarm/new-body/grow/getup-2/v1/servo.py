#!/usr/bin/env python3
"""Smallest body that gets up and stays up: the getup network drives from the floor and keeps standing."""
import json
import sys

from getup import GetUp


class Servo:
    def __init__(self):
        self.getup = GetUp()

    def tick(self, state):
        return self.getup.tick(state)


if __name__ == "__main__":
    servo = Servo()
    for line in sys.stdin:
        print(json.dumps(servo.tick(json.loads(line)), separators=(",", ":")), flush=True)
