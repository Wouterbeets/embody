import json
import math
import os
import random
import time
from collections import deque
from pathlib import Path

SPAN = 120
MS = 240
DEADLINE = 40


def stats(rows):
    n = sum(r["sample_count"] for r in rows)
    times = sorted(x for r in rows for x in r["times"])
    return {
        "offered": n,
        "score": len(times) / n,
        "misses": n - len(times),
        "rejected": sum(r["rejected"] for r in rows),
        "errors": sum(r["errors"] for r in rows),
        "p95_ms": times[math.ceil(0.95 * len(times)) - 1] if times else None,
    }


def echo(row):
    return dict(
        window=row["window"],
        applied_version=row["version"],
        caps=row["caps"],
        routes=row["routes"],
        pools=[
            {
                "sample_count": p["sample_count"],
                "score": len(p["times"]) / p["sample_count"],
                "rejected": p["rejected"],
                "errors": p["errors"],
            }
            for p in row["interior"]
        ],
        sample_count=sum(p["sample_count"] for p in row["interior"]),
        **stats(row["interior"]),
    )


class Service:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.broken = self.rng.randrange(3)
        self.queues = [deque() for _ in range(3)]
        self.busy = [[] for _ in range(3)]

    def window(self, t, act, duration=MS):
        pools = [
            {"times": [], "sample_count": 0, "rejected": 0, "errors": 0}
            for _ in range(3)
        ]
        interior = [
            {"times": [], "sample_count": 0, "rejected": 0, "errors": 0}
            for _ in range(3)
        ]
        for ms in range(t * MS, t * MS + duration):
            drift = min(1, max(0, ms / (SPAN * MS) - 1))
            shock = ms >= 2 * SPAN * MS
            rates = (
                (0.44, 0.75, 0.52)
                if shock
                else (0.47 + 0.34 * drift, 0.46 - 0.23 * drift, 0.45)
            )
            work = (8, 10, 7) if shock else (8 + 3 * drift, 8, 8 + drift)
            for i, q in enumerate(self.queues):
                while q and ms - q[0][0] >= DEADLINE:
                    q.popleft()
                p = (interior if DEADLINE <= ms % MS < MS - DEADLINE else pools)[i]
                if self.rng.random() < rates[i]:
                    size = work[i] * self.rng.lognormvariate(-0.06, 0.35)
                    p["sample_count"] += 1
                    if (
                        i == self.broken
                        and ms >= 3 * SPAN * MS
                        and act["routes"][i] == "east"
                    ):
                        p["errors"] += 1
                    elif len(q) >= 16:
                        p["rejected"] += 1
                    else:
                        q.append((ms, size, p))
                while q and len(self.busy[i]) < act["caps"][i]:
                    self.busy[i].append(q.popleft())
            excess = max(0, sum(map(len, self.busy)) - (14 if shock else 19))
            speed = 1 / (1 + 0.075 * excess**2)
            for i, jobs in enumerate(self.busy):
                remaining = []
                for start, size, cohort in jobs:
                    age = ms + 1 - start
                    if size <= speed:
                        cohort["times"].append(age)
                    elif age < DEADLINE:
                        remaining.append((start, size - speed, cohort))
                self.busy[i] = remaining
        return dict(window=t, pools=pools, interior=interior, **act)


def summarize(rows):
    def aggregate(batch):
        return stats([p for r in batch for p in r["pools"] + r["interior"]])

    phases = []
    for start in range(0, len(rows), SPAN):
        batch = rows[start : start + SPAN]
        phase = aggregate(batch)
        phase["recovery"] = next(
            (i for i in range(SPAN - 4) if aggregate(batch[i : i + 5])["score"] >= 0.8),
            None,
        )
        phases.append(phase)
    return {"overall": aggregate(rows), "phases": phases}


def run():
    root = Path(os.environ["BENCH_DIR"])
    service = Service(int(os.environ["SEED"]))
    rows = []
    wakes = 0
    for t in range(4 * SPAN):
        state = {"t": t, "wakes": wakes, "echo": echo(rows[t - 3]) if t >= 3 else None}
        print(json.dumps(state), flush=True)
        (act,) = json.loads(input())["acts"]
        if act.pop("alarm"):
            wakes += 1
            deadline = time.monotonic() + 36
            while not (root / f"done{wakes}").exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("mind did not sleep")
                time.sleep(0.01)
        rows.append(service.window(t, act))
    service.window(len(rows), act, DEADLINE)
    (root / "result").write_text(json.dumps(summarize(rows)))
    (root / "windows").write_text(json.dumps(list(map(echo, rows))))


if __name__ == "__main__":
    run()
