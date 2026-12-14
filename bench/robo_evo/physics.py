import json
import os
import random
import select
import sys
import time
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "robo"))
from world import HZ, LiveHumanoid


def plan(w, fw):
    sign = 1 if w.seed % 2 else -1
    return [
        dict(w.events[0], heal_t=7 * HZ),
        {
            "t": 7 * HZ,
            "kind": "imu_bias",
            "pitch": 0.12 * sign,
            "roll": -0.075 * sign,
            "heal_t": 17 * HZ,
        },
        {"t": 17 * HZ, "kind": "payload", "mult": 1.4, "heal_t": 23 * HZ},
        {"t": 23 * HZ, "kind": "ice", "fric": 0.26, "heal_t": 30 * HZ},
        {"t": 26 * HZ, "kind": "shove", "fx": 145, "fy": 85 * sign, "dur": 60},
        {"t": fw * HZ, "kind": "firmware", "version": 2},
    ]


def main():
    seconds = int(os.environ["SECONDS_SIM"])
    fw = 30 if seconds >= 60 else seconds // 2
    w = LiveHumanoid(int(os.environ["SEED"]), seconds, reset_s=1.5)
    sensors = random.Random(w.seed * 104729 + 17)
    resets = w.noise
    w.events = sorted(
        (e for e in plan(w, fw) if e["t"] < w.total), key=lambda e: e["t"]
    )
    root = Path(os.environ["BENCH_DIR"])
    echo = {}
    delays = []
    sent = {}
    windows = []
    max_x = 0.0
    restored = None
    recovered = streak = 0
    buf = b""
    clock = time.monotonic
    os.set_blocking(1, False)
    for t in range(w.total):
        w.noise = sensors
        packet = w.obs()
        w.noise = resets
        data = (
            json.dumps(
                {"tick": t, "packet": packet, "echo": echo}, separators=(",", ":")
            )
            + "\n"
        ).encode()
        if t % HZ == 0:
            row = {
                "start": t,
                "up": 0,
                "tuned": 0,
                "valid": 0,
                "trim": [0.0, 0.0, 0.0],
                "first": None,
                "last": None,
            }
            windows.append(row)
        if t == 0:
            start = clock()
        try:
            sent[t] = clock()
            if os.write(1, data) != len(data):
                raise RuntimeError("partial state")
        except BlockingIOError:
            del sent[t]
        deadline = start + (t + 1) / HZ
        while True:
            wait = deadline - clock() if t else 5
            if wait < 0 or not select.select([0], [], [], wait)[0]:
                if not t:
                    raise TimeoutError("controller startup")
                break
            chunk = os.read(0, 65536)
            if not chunk:
                raise EOFError
            *lines, buf = (buf + chunk).split(b"\n")
            for line in lines:
                for a in json.loads(line)["acts"] or []:
                    now = clock()
                    origin = a["origin"]
                    latency = now - sent.pop(origin)
                    if t:
                        delays.append(latency * 1000)
                    if t - origin > 3 or (a["version"] and t >= a["version"] + 3):
                        continue
                    w.command(a.pop("u"), now)
                    echo = a
                    if (
                        w.schema == 2
                        and a["decoded"]
                        and origin > fw * HZ
                        and restored is None
                    ):
                        restored = t
            if echo.get("origin") == t:
                break
        if t == 0:
            start = clock() - 1 / HZ
        elif deadline > clock():
            time.sleep(max(0, deadline - clock()))
        if echo and t - echo["origin"] > 3:
            echo = {}
            w.u = [0.0] * 12
        up = w.stats["upright_ticks"]
        w.tick(clock(), True)
        upright = w.stats["upright_ticks"] > up
        streak = streak + 1 if upright else 0
        if streak == HZ and w.stats["resets"]:
            recovered += 1
        max_x = max(max_x, float(w.data.qpos[0]))
        row["up"] += int(upright)
        row["valid"] += int(echo.get("sample") is not None)
        if echo.get("version"):
            row["tuned"] += 1
            row["first"] = row["first"] or echo["version"]
            row["last"] = echo["version"]
            for i, v in enumerate(echo["trim"]):
                row["trim"][i] += v
        if (t + 1) % HZ == 0:
            row["trim"] = [round(v / max(1, row["tuned"]), 5) for v in row["trim"]]
            row["x"] = round(float(w.data.qpos[0]), 4)
            row["falls"] = w.stats["falls"]
    result = w.summary()
    result.pop("minutes")
    result.update(
        mujoco=mujoco.__version__,
        schedule=w.events,
        wall_s=clock() - start,
        max_x=max_x,
        recovered=recovered,
        repair_tick=restored,
        latency_ms=np.percentile(delays, [95, 99]).tolist(),
        missing=w.total - 1 - len(delays),
        late=sum(d > 2 for d in delays),
        windows=windows,
    )
    (root / "result").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
