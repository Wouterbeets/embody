#!/usr/bin/env python3
"""Smallest body that gets up and stays up. The getup policy also stands; the walking policy replaces that half."""
import json
import sys

from getup import GetUp


class Servo:
    def __init__(self):
        self.getup = GetUp()

    def tick(self, state):
        return self.getup.tick(state)


if __name__ == "__main__":
    sv = Servo()
    for line in sys.stdin:
        print(json.dumps(sv.tick(json.loads(line))), flush=True)
