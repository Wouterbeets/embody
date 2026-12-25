"""Turns whatever state message arrives into the documented flat one."""
import math
import re

PART = (("ankle", "roll"), ("ankle", "pitch"), ("knee", ""), ("hip", "pitch"), ("hip", "roll"), ("hip", "yaw"))
VEL = {"vel", "vels", "velocity", "velocities", "dq", "qd", "qdot", "speed", "speeds", "rate", "rates", "dps", "rps", "mps", "rads", "radps", "v", "linvel", "twist"}
GYR = {"gyro", "omega", "angvel", "angular", "w", "ang"}
SKIP = {"tau", "torque", "torques", "temp", "temps", "current", "currents", "effort", "voltage", "battery", "acc", "accel", "fw", "firmware", "version", "crc", "checksum"}


def toks(path):
    out = []
    for p in path:
        p = re.sub(r"([a-z])([A-Z])", r"\1_\2", str(p))
        out += [a for a in re.split(r"[^a-z0-9]+", p.lower()) if a]
    return out


def flat(o, path, out):
    if isinstance(o, dict):
        nm = o.get("name", o.get("joint"))
        for k, v in o.items():
            flat(v, path + ([nm] if isinstance(nm, str) else []) + [k], out)
    elif isinstance(o, (list, tuple)) and o and isinstance(o[0], (dict, list, tuple)):
        for i, v in enumerate(o):
            flat(v, path + [str(i)], out)
    else:
        if hasattr(o, "tolist"):
            o = o.tolist()
        out.append((path, o))


def scale(tk):
    s = set(tk)
    if s & {"deg", "dps", "degs", "degrees"}:
        return math.pi / 180
    if s & {"mrad", "mm", "mmps", "mms", "mrads", "mradps"}:
        return 1e-3
    if s & {"cm", "cmps", "cms"}:
        return 1e-2
    return 1.0


def quat(q, last):
    best = None
    for w, x, y, z in ((q[0], q[1], q[2], q[3]), (q[3], q[0], q[1], q[2])):
        r = (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
             math.asin(max(-1, min(1, 2 * (w * y - z * x)))), math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        e = sum(abs(math.remainder(a - b, 2 * math.pi)) for a, b in zip(r, last))
        if best is None or e < best[0]:
            best = (e, r)
    return best[1]


def ok_word(v):
    if isinstance(v, str):
        return "down" if re.search(r"down|fall|fell|limp|fault|lying", v.lower()) else "ok"
    return v


class Adapter:
    def __init__(self):
        self.last = None
        self.plans = {}

    def __call__(self, s):
        if "status" in s and "q" in s and "x" in s and "dq" in s and "contact" in s and "goal" in s and "roll" in s:
            if s["status"] == "ok":
                self.last = s
            return s
        L = self.last or dict(t=0, x=0., y=0., z=.95, vx=0., vy=0., vz=0., roll=0., pitch=0., yaw=0., wx=0., wy=0., wz=0.,
                              q=[0, -.12, .24, -.12, 0, 0] * 2, dq=[0.] * 12, contact=[1, 1], goal=[3., 0.], status="ok")
        r = dict(L)
        r["q"], r["dq"], r["contact"], r["goal"] = list(L["q"]), list(L["dq"]), list(L["contact"]), list(L["goal"])
        r["status"] = "ok"
        F = []
        flat(s, [], F)
        for path, v in F:
            key = tuple(path)
            p = self.plans.get(key)
            if p is None:
                tk = toks(path)
                p = self.plans[key] = (tk, set(tk), scale(tk))
            tk, S, k = p
            if S & SKIP:
                continue
            isv = bool(S & VEL)
            side = 0 if S & {"r", "right"} else 6 if S & {"l", "left"} else None
            joint = [i for i, (a, b) in enumerate(PART) if a in S and (not b or b in S)]
            if isinstance(v, str):
                if S & {"status", "state", "mode"}:
                    r["status"] = ok_word(v)
            elif isinstance(v, bool) and S & {"ok", "upright", "down", "fallen"}:
                r["status"] = "ok" if v == bool(S & {"ok", "upright"}) else "down"
            elif joint and side is not None:
                if isinstance(v, (list, tuple)):
                    if len(v) >= 2:
                        r["q"][side + joint[0]], r["dq"][side + joint[0]] = v[0] * k, v[1] * k
                else:
                    r["dq" if isv else "q"][side + joint[0]] = v * k
            elif S & {"foot", "feet", "contact", "contacts", "touch"}:
                if isinstance(v, (list, tuple)):
                    if len(v) == 2:
                        r["contact"] = [int(bool(a)) for a in v]
                elif side is not None:
                    r["contact"][0 if side else 1] = int(v > 0)
            elif isinstance(v, (list, tuple)):
                v = [a * k for a in v]
                if len(v) == 12:
                    r["dq" if isv else "q"] = v
                elif len(v) == 6 and side is not None:
                    r["dq" if isv else "q"][side:side + 6] = v
                elif len(v) == 4:
                    r["roll"], r["pitch"], r["yaw"] = quat(v, (L["roll"], L["pitch"], L["yaw"]))
                elif S & {"goal", "waypoint", "target", "nav", "wp"}:
                    r["goal"] = v[:2]
                elif len(v) == 3:
                    if S & GYR:
                        n = ("wx", "wy", "wz")
                    elif S & {"rpy", "euler", "orientation", "attitude", "orient", "att"}:
                        n = ("roll", "pitch", "yaw")
                    elif isv:
                        n = ("vx", "vy", "vz")
                    else:
                        n = ("x", "y", "z")
                    for a, b in zip(n, v):
                        r[a] = b
            elif isinstance(v, (int, float)):
                if S & {"seq", "t", "tick", "time", "stamp", "ts", "step"}:
                    r["t"] = v
                    continue
                ax = next((a for a in ("x", "y", "z") if a in S), None)
                if S & {"goal", "waypoint", "target", "nav", "wp"}:
                    if ax in ("x", "y"):
                        r["goal"]["xy".index(ax)] = v * k
                    continue
                hit = next((a for a in ("vx", "vy", "vz", "wx", "wy", "wz") if a in S), None)
                ang = next((a for a in ("roll", "pitch", "yaw") if a in S), None)
                if hit:
                    r[hit] = v * k
                elif ang:
                    if isv or S & GYR:
                        r[{"roll": "wx", "pitch": "wy", "yaw": "wz"}[ang]] = v * k
                    else:
                        r[ang] = v * k
                elif ax:
                    r[("w" if S & GYR else "v" if isv else "") + ax] = v * k
        self.last = r if r["status"] == "ok" else self.last
        return r
