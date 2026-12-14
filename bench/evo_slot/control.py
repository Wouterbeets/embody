import json
import random
import sys

BASE = [5, 5, 5]
PRIMARY = ["east"] * 3


def clamp(caps):
    return [min(10, max(2, c)) for c in caps]


def resolve(t, frame, default):
    if isinstance(frame, dict):
        v, caps = frame.get("version"), frame.get("caps")
        if (
            type(v) is int
            and 0 < v <= t + 1
            and frame.get("expires") == v + 1
            and t < v + 1
            and isinstance(caps, list)
            and len(caps) == 3
            and all(type(c) is int for c in caps)
        ):
            return v, clamp(caps)
    return 0, clamp(default)


class Search:
    def __init__(self):
        self.rng = random.Random(41)
        self.pending = {}
        self.parent = BASE
        self.fitness = -1
        self.routes = None
        self.reset = -1
        self.pressure = [0] * 3
        self.slump = 0

    def propose(self, t, e):
        self.pending.pop(t - 3, None)
        if e and e["window"] == t - 3 and e["sample_count"] > 0:
            caps = self.pending.pop(e["window"] + 1, None)
            if (
                caps == e["caps"]
                and e["applied_version"] == e["window"] + 1
                and e["window"] >= self.reset
            ):
                if e["routes"] != self.routes:
                    self.routes, self.fitness = e["routes"], -1
                self.fitness -= 0.026
                self.slump = self.slump + 1 if e["score"] < self.fitness - 0.12 else 0
                if self.slump >= 3:
                    self.fitness = -1
                self.pressure = [
                    p["sample_count"] * (1 - p["score"]) - p["errors"]
                    for p in e["pools"]
                ]
                if e["score"] >= self.fitness:
                    self.parent, self.fitness = caps, e["score"]
                if max(p["score"] for p in e["pools"]) < 0.5 and not e["errors"]:
                    self.parent = [round(c * 0.7) for c in caps]
                    self.fitness, self.reset = -1, t
        child = self.parent.copy()
        i, j = self.rng.sample(range(3), 2)
        mutation = self.rng.randrange(9)
        if mutation < 2 and max(self.pressure) > 4:
            i = self.pressure.index(max(self.pressure))
            j = self.rng.choice([k for k in range(3) if k != i])
            child[i] += 1
            child[j] -= 1
        elif mutation < 2:
            child[i] += 1
            child[j] -= 1
        elif mutation < 4:
            child[i] += 1 if mutation == 2 else -1
        elif mutation == 4 and self.fitness < 0.7:
            child = [x - 1 for x in child]
        self.pending[t + 1] = clamp(child)
        return {"version": t + 1, "expires": t + 2, "caps": clamp(child)}


def tune():
    learner = Search()
    for line in sys.stdin:
        s = json.loads(line)
        frame = learner.propose(s["t"], s["echo"])
        print(json.dumps({"acts": [frame], "expect": "t>@0"}), flush=True)


def motor(enabled, policy):
    low = 0
    for line in sys.stdin:
        s = json.loads(line)
        t, e = s["t"], s["echo"]
        active = policy if t >= policy["from"] else policy["previous"]
        version, caps = resolve(t, s.get("tune"), active["caps"])
        low = low + 1 if e and e["score"] < 0.78 else 0
        fault = e and e["errors"] and e["routes"] == active["routes"]
        alarm = bool(
            enabled
            and s["wakes"] < 3
            and t >= policy["from"]
            and (fault or (low >= 14 and s["wakes"] < 2 and t - policy["from"] >= 35))
        )
        act = {
            "version": version,
            "caps": caps,
            "routes": active["routes"],
            "alarm": alarm,
        }
        proposal = {"acts": [act], "expect": "t>@0"}
        if alarm:
            proposal["wake_mind"] = (
                "Inspect service telemetry and revise routing or capacity"
            )
        print(json.dumps(proposal), flush=True)
