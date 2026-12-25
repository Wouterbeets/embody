"""Reads any telemetry format: flattens it, finds each quantity by name, and converts units by name."""
import math

DEG = math.pi / 180
JN = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll"]


def flat(o, path="", out=None):
    out = {} if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            flat(v, path + "/" + str(k).lower(), out)
    else:
        out[path] = o
    return out


def scale(path):
    p = path.rsplit("/", 1)[-1]
    if "deg" in p or "dps" in p:
        return DEG
    if p.endswith("_mm"):
        return 1e-3
    return 1.0


class Reader:
    def __init__(self):
        self.last = {}

    def find(self, f, *names):
        for n in names:
            for k in f:
                leaf = k.rsplit("/", 1)[-1]
                if leaf == n or any(leaf == n + s for s in ("_deg", "_dps", "_rad", "_rps", "_m", "_mps", "_mm", "_rad_s")):
                    return f[k], scale(k)
        return None, 1.0

    def read(self, s):
        if "q" in s and "status" in s and "roll" in s:
            r = {k: s[k] for k in ("x", "y", "z", "vx", "vy", "roll", "pitch", "yaw", "wx", "wy", "wz", "q", "dq", "contact", "goal")}
            r["ok"] = s["status"] == "ok"
            return r
        f = flat(s)
        r = dict(self.last)
        r["ok"] = not any(isinstance(v, str) and any(w in v.lower() for w in ("down", "fall", "limp")) for v in f.values())

        def vec(keys, *names):
            v, c = self.find(f, *names)
            if isinstance(v, (list, tuple)) and len(v) >= len(keys):
                for k, a in zip(keys, v):
                    r[k] = a * c
                return True
            return False
        vec("xyz", "pos", "position", "xyz", "p")
        vec(("vx", "vy", "vz"), "v", "vel", "velocity", "linvel", "lin_vel", "v_world")
        vec(("roll", "pitch", "yaw"), "rpy", "euler", "att", "attitude", "orientation")
        vec(("wx", "wy", "wz"), "gyro", "omega", "w", "angvel", "ang_vel", "rates")
        for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz"):
            v, c = self.find(f, k)
            if isinstance(v, (int, float)):
                r[k] = v * c
        # joints: either two lists of 12 (or 6 a side), or one object per joint
        q, dq = [None] * 12, [None] * 12
        for k, v in f.items():
            leaf, c = k.rsplit("/", 1)[-1], scale(k)
            isv = "vel" in k or "dq" in k or "qd" in k or "speed" in k or "dps" in leaf
            if isinstance(v, (list, tuple)):
                if len(v) == 12:
                    if isv:
                        dq = [a * c for a in v]
                    elif any(w in k for w in ("q", "pos", "ang", "joint")):
                        q = [a * c for a in v]
                elif len(v) == 6:
                    o = 6 if "right" in k or "/r" in k else 0
                    (dq if isv else q)[o:o + 6] = [a * c for a in v]
            elif isinstance(v, (int, float)):
                for i, n in enumerate(JN):
                    if n in k:
                        o = 6 if "/r_" in k or "right" in k or "_r/" in k else 0
                        (dq if isv else q)[o + i] = v * c
                        break
        if None not in q:
            r["q"] = q
        if None not in dq:
            r["dq"] = dq
        c = [None, None]
        for k, v in f.items():
            if any(w in k for w in ("contact", "feet", "foot", "touch")):
                if isinstance(v, (list, tuple)) and len(v) == 2:
                    c = [int(v[0]), int(v[1])]
                elif k.endswith(("left", "/l")):
                    c[0] = int(v)
                elif k.endswith(("right", "/r")):
                    c[1] = int(v)
        if None not in c:
            r["contact"] = c
        v, _ = self.find(f, "goal", "waypoint", "target", "wp", "next")
        if isinstance(v, (list, tuple)):
            r["goal"] = v
        return r

    def __call__(self, s):
        self.last = self.read(s)
        return self.last
