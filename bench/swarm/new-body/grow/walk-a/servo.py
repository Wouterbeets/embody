"""For now: walk or stand from the first tick. Getting up is grown elsewhere."""
import json, sys
from walk import Walk


class Servo:
    def __init__(self): self.walk = Walk()
    def tick(self, state): return self.walk.tick(state, (state.get("goal") or {}).get("vel") or (0, 0, 0))


if __name__ == "__main__":
    sv = Servo()
    for line in sys.stdin:
        c = sv.tick(json.loads(line))
        print(json.dumps(c and {k: v.tolist() for k, v in c.items()}), flush=True)
