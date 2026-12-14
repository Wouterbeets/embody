import json
import math
import os
import subprocess
import sys

GROUPS = (
    "x y z",
    "vx vy vz",
    "roll pitch yaw",
    "wx wy wz",
    "q",
    "dq",
    "contact",
    "status",
)
LIMITS = (0.17, 0.12, 0.12)


def decode(raw, mapping):
    if "q" in raw:
        return raw
    if not mapping:
        return None

    def get(path):
        value = raw
        for key in path.split("."):
            value = value[key]
        return value

    out = {}
    for group in GROUPS:
        path = mapping[group]
        value = [get(p) for p in path] if group == "contact" else get(path)
        if " " in group:
            out.update(zip(group.split(), value, strict=True))
        else:
            out[group] = value
    if (
        len(out["q"]) != 12
        or len(out["dq"]) != 12
        or len(out["contact"]) != 2
        or out["status"] not in ("ok", "down")
    ):
        raise ValueError("invalid adapter")
    if not all(
        math.isfinite(x)
        for k, v in out.items()
        if k != "status"
        for x in (v if isinstance(v, list) else [v])
    ):
        raise ValueError("invalid sample")
    return out


def bound(values):
    return [max(-m, min(m, v)) for m, v in zip(LIMITS, values, strict=True)]


def resolve(t, frame):
    if isinstance(frame, dict):
        v, e, a = (frame.get(k) for k in ("version", "expires", "trim"))
        if (
            type(v) is type(e) is int
            and 0 < v <= t + 1 <= e <= v + 3
            and isinstance(a, list)
            and len(a) == 3
            and all(type(x) in (int, float) and math.isfinite(x) for x in a)
        ):
            return v, bound(a)
    return 0, [0, 0, 0]


class Search:
    def __init__(self):
        self.bias = [0.0, 0.0]
        self.prev = None
        self.parent = self.child = 0.0
        self.best = -math.inf
        self.sign = 1
        self.credit = []

    def step(self, t, echo):
        sample = echo.get("sample")
        at = echo.get("origin", t)
        if self.prev and at == self.prev[0]:
            return {
                "version": t + 1,
                "expires": t + 4,
                "trim": [*self.bias, self.child],
            }
        if sample:
            p, r, wy, wx, vx = sample
            if echo.get("startup"):
                self.bias = [x if abs(x) > 0.025 else 0 for x in (p, r)]
            elif self.prev and 0 < at - self.prev[0] <= 3:
                dt = (at - self.prev[0]) / 500
                for i, delta in enumerate(
                    (p - self.prev[1] - wy * dt, r - self.prev[2] - wx * dt)
                ):
                    if 0.035 < abs(delta) < 0.2:
                        self.bias[i] += delta
            self.prev = (at, p, r)
            if echo["version"] and echo["trim"][2] == self.child:
                self.credit.append(vx - abs(r - self.bias[1]) - abs(p - self.bias[0]))
                if len(self.credit) == 250:
                    score = sum(self.credit) / 250
                    if score >= self.best:
                        self.parent, self.best = self.child, score
                    else:
                        self.sign *= -1
                        self.best = 0.8 * self.best + 0.2 * score
                    self.child = bound([0, 0, self.parent + self.sign * 0.04])[2]
                    self.credit.clear()
        else:
            self.prev = None
            self.credit.clear()
        trim = bound([*self.bias, self.child])
        self.bias = trim[:2]
        return {"version": t + 1, "expires": t + 4, "trim": trim}


def send(act, wake=False):
    proposal = {"acts": [act], "expect": "tick>@0"}
    if wake:
        proposal["wake_mind"] = (
            "No joint stream at expected paths; diagnose live packet"
        )
    print(json.dumps(proposal), flush=True)


def tune():
    search = Search()
    for line in sys.stdin:
        s = json.loads(line)
        send(search.step(s["tick"], s["echo"]))


def motor(enabled, mapping):
    proc = None
    asked = False
    for line in sys.stdin:
        s = json.loads(line)
        t = s["tick"]
        obs = decode(s["packet"], mapping)
        v, trim = resolve(t, s.get("tune"))
        act = {
            "origin": t,
            "version": v,
            "trim": trim,
            "sample": None,
            "u": [0] * 12,
            "decoded": obs is not None,
        }
        if obs is None or obs["status"] == "down":
            if proc:
                proc.stdin.close()
                proc.wait()
                proc = None
        else:
            if not proc:
                act["startup"] = True
                proc = subprocess.Popen(
                    [os.environ["WALK"]],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                )
            act["sample"] = [obs[k] for k in ("pitch", "roll", "wy", "wx", "vx")]
            obs["pitch"] -= trim[0]
            obs["roll"] -= trim[1]
            print(json.dumps(obs, separators=(",", ":")), file=proc.stdin, flush=True)
            u = json.loads(proc.stdout.readline())["u"]
            for i in (3, 9):
                u[i] = max(-1, min(1, u[i] * (1 + trim[2])))
            act["u"] = u
        wake = enabled and obs is None and not asked
        asked |= wake
        send(act, wake)
