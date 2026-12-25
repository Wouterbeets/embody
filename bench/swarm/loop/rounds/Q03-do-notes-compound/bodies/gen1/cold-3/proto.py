"""Reads state messages of unknown layout by matching every number against the last known state (value continuity + key names)."""
import math, re
from math import sin, cos
D = 180 / math.pi
JT = [(s, a) for s in "lr" for a in ("hy", "hr", "hp", "kn", "ap", "ar")]
# target: (name, kind, axis/side, joint)
TG = [("p", i) for i in range(3)] + [("v", i) for i in range(3)] + [("r", i) for i in range(3)] + [("w", i) for i in range(3)] \
    + [("q", i) for i in range(12)] + [("dq", i) for i in range(12)] + [("g", i) for i in range(2)] + [("c", i) for i in range(2)]
SIG = dict(p=.03, v=.2, r=.03, w=.5, q=.05, dq=1.5, g=.02, c=.5)
SCALES = dict(p=(1, 1000, 100), v=(1, 1000, 100), r=(1, D, 1000), w=(1, D, 1000), q=(1, D, 1000), dq=(1, D, 1000), g=(1, 1000, 100), c=(1,))

def flat(S, out=None, path=()):
    if out is None: out = {}
    if isinstance(S, dict):
        for k, v in S.items(): flat(v, out, path + (str(k),))
    elif isinstance(S, (list, tuple)) or hasattr(S, "tolist"):
        S = S.tolist() if hasattr(S, "tolist") else S
        if isinstance(S, (list, tuple)):
            for i, v in enumerate(S):
                nm = None
                if isinstance(v, dict):
                    for kk in ("name", "joint", "id", "side"):
                        if isinstance(v.get(kk), str): nm = v[kk]; break
                flat(v, out, path + ((nm,) if nm else (i,)))
        else: out[path] = S
    else: out[path] = S
    return out

def toks(path):
    r = []
    for p in path:
        if isinstance(p, int): continue
        p = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", p)
        r += [t for t in re.split(r"[^a-z0-9]+", p.lower()) if t]
    return r

DER = {"vel", "velocity", "velocities", "v", "dq", "qd", "qdot", "speed", "speeds", "rate", "rates", "dps", "rps", "rads", "omega", "gyro", "w", "angvel", "twist", "mps", "vx", "vy", "vz", "wx", "wy", "wz", "dtheta", "mmps", "linvel", "ang", "angular", "linear", "qvel"}
JNT = {"hip", "knee", "ankle", "joint", "joints", "jnt", "motor", "motors", "enc", "encoder", "encoders", "q", "dq", "qd", "qpos", "qvel", "leg", "legs", "act", "actuators", "servo", "servos", "drives"}
GOAL = {"goal", "waypoint", "target", "wp", "nav", "next", "route", "dest", "destination", "setpoint"}
CON = {"contact", "contacts", "feet", "foot", "touch", "ground", "grf", "sole", "soles", "touchdown", "load", "stance"}
GYR = {"gyro", "omega", "w", "wx", "wy", "wz", "angvel", "dps", "angular", "ang", "rates"}
ROT = {"rpy", "roll", "pitch", "yaw", "att", "attitude", "euler", "orientation", "heading", "tilt", "orient", "quat"}
IGN = {"t", "tick", "seq", "time", "stamp", "ts", "fw", "version", "ver", "ms", "frame", "count", "crc", "temp", "battery", "temperature", "volt", "voltage", "id"}

def hint(path):
    k = toks(path); s = set(k); idx = [p for p in path if isinstance(p, int)]
    j = " ".join(k)
    side = None
    for t in k:
        if t in ("l", "left", "lf", "lft", "port"): side = 0
        elif t in ("r", "right", "rt", "rgt", "starboard") : side = 1
        elif re.fullmatch(r"[l](hip|knee|ankle|leg|foot|h[yrp]|kn?|a[pr])\w*", t): side = 0
        elif re.fullmatch(r"[r](hip|knee|ankle|leg|foot|h[yrp]|kn?|a[pr])\w*", t): side = 1
    jn = None
    ax = None
    for t in k:
        if "yaw" in t or t in ("z", "vz", "wz", "heading", "gz"): ax = 2
        elif "pitch" in t or t in ("y", "vy", "wy", "gy"): ax = 1
        elif "roll" in t or t in ("x", "vx", "wx", "gx"): ax = 0
    if "hip" in j: jn = {2: 0, 0: 1, 1: 2}.get(ax)
    elif "knee" in j: jn = 3
    elif "ankle" in j: jn = {1: 4, 0: 5}.get(ax)
    return dict(s=s, idx=idx, side=side, jn=jn, ax=ax, joint=bool(s & JNT) or "hip" in j or "knee" in j or "ankle" in j,
                der=bool(s & DER), goal=bool(s & GOAL), con=bool(s & CON), gyr=bool(s & GYR), rot=bool(s & ROT), ign=bool(s & IGN) and not s & (JNT - {"q"}))

def fam(path):
    return tuple(re.sub(r"(left|right|hip|knee|ankle|roll|pitch|yaw|^[lr]_|_[lr]$|^[lrxyz]$|(?<=[vw_])[xyz]$|^[xyz](?=_))", "", p.lower()) if isinstance(p, str) else 0 for p in path)

def unit(s):
    if s & {"deg", "degs", "degrees", "dps", "degps"}: return D
    if s & {"mrad", "mrads"}: return 1000
    if s & {"mm", "mmps", "mms"}: return 1000
    if s & {"cm", "cmps", "cms"}: return 100
    if s & {"m", "mps", "rad", "rads", "rps", "radps"}: return 1
    return None

def hung(C):  # rows <= cols, returns col for each row
    n, m = len(C), len(C[0]); INF = 1e18
    u = [0.] * (n + 1); v = [0.] * (m + 1); p = [0] * (m + 1); way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i; j0 = 0; mn = [INF] * (m + 1); used = [False] * (m + 1)
        while True:
            used[j0] = True; i0 = p[j0]; d = INF; j1 = 0; r = C[i0 - 1]
            for j in range(1, m + 1):
                if not used[j]:
                    c = r[j - 1] - u[i0] - v[j]
                    if c < mn[j]: mn[j] = c; way[j] = j0
                    if mn[j] < d: d = mn[j]; j1 = j
            for j in range(m + 1):
                if used[j]: u[p[j]] += d; v[j] -= d
                else: mn[j] -= d
            j0 = j1
            if p[j0] == 0: break
        while j0:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
    a = [0] * n
    for j in range(1, m + 1):
        if p[j]: a[p[j] - 1] = j - 1
    return a

def quat(q, order):
    w, x, y, z = q if order == 0 else (q[3], q[0], q[1], q[2])
    return (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)), math.asin(max(-1, min(1, 2 * (w * y - x * z)))), math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))

PERM = [list(range(12)), [(i + 6) % 12 for i in range(12)], [6 * (i % 2) + i // 2 for i in range(12)], [6 * (1 - i % 2) + i // 2 for i in range(12)],
        [5 - i if i < 6 else 17 - i for i in range(12)], [11 - i for i in range(12)]]

class Reader:
    """ref: dict p v r w q dq g c (lists), from the last understood message."""
    def __init__(self): self.map = None; self.log = ""

    def expand(self, S):
        F = flat(S); extra = {}
        ch = {}
        for p in F: ch.setdefault(p[:-1], []).append(p)
        for par, ps in ch.items():
            k = set(toks(par))
            if len(ps) == 4 and (k & {"quat", "quaternion", "q", "orientation", "rot", "att", "attitude", "orient"}):
                try: v = [float(F[p]) for p in ps]
                except Exception: continue
                if abs(sum(a * a for a in v) - 1) < .05:
                    if ps[0][-1] in ("x", "qx"): o = 1
                    elif ps[0][-1] in ("w", "qw"): o = 0
                    else: o = self.qo if self.map else (0 if self.near(quat(v, 0)) <= self.near(quat(v, 1)) else 1); self.qo = o
                    for n, a in zip(("roll", "pitch", "yaw"), quat(v, o)): extra[par + ("rpy", n)] = a
                    for p in ps: extra[p] = None
        F.update(extra)
        return F
    qo = 0
    def near(self, r): return sum(abs(math.remainder(a - b, 2 * math.pi)) for a, b in zip(r, self.ref["r"]))

    def learn(self, S, ref):
        self.map = None; self.ref = ref
        F = self.expand(S); L = [p for p, v in F.items() if isinstance(v, (int, float))]
        H = [hint(p) for p in L]; C = []; best = []
        lens = {}
        for p in L: lens[p[:-1]] = lens.get(p[:-1], 0) + (1 if isinstance(p[-1], int) else 0)
        eff = {}
        for par, n in lens.items():
            if n == 12:
                qs = [p for p in L if p[:-1] == par]; V = [float(F[p]) for p in qs]; bst = None
                for kd in ("q", "dq"):
                    R = ref[kd]
                    for pi, pm in enumerate(PERM):
                        for sc in SCALES[kd]:
                            c = 1.5 * pi + sum(min(((v / sc - R[pm[n_]]) / SIG[kd]) ** 2, 30) for n_, v in enumerate(V)) + (0 if hint(qs[0])["der"] == (kd == "dq") else 60)
                            if bst is None or c < bst[0]: bst = (c, pm)
                for n_, p in enumerate(qs): eff[p] = bst[1][n_]
        qp = [eff[p] for p in L if p in eff and not hint(p)["der"]]
        if len(qp) == 12:  # speeds use the order found for the angles
            for p in L:
                if p in eff and hint(p)["der"]: eff[p] = qp[p[-1]]
        for kind, i in TG:
            row = []; br = []
            R = ref[kind][i]
            for p, h in zip(L, H):
                v = float(F[p]); isb = isinstance(F[p], bool)
                un = unit(h["s"]); c0 = 1e9; b0 = (1, 1)
                for sc in ((un,) if un and kind != "c" else SCALES[kind]):
                    for sg in (1, -1):
                        if kind == "c": e = 0.5 * (min(abs(v), 1) != R); 
                        else:
                            e = v / sc * sg - R
                            if kind == "r": e = math.remainder(e, 2 * math.pi)
                            e = min((e / SIG[kind]) ** 2, 30.)
                        e += (0 if sg > 0 else 4) + (0 if sc == 1 or un else 2)
                        if e < c0: c0 = e; b0 = (sc, sg)
                k = 0.
                jt = kind in ("q", "dq")
                ln = lens[p[:-1]]
                if h["ign"]: k += 40
                if isb != (kind == "c") and isb: k += 100
                k += 12 * (h["joint"] != jt and not (jt and ln in (6, 12)) and not (not jt and ln == 3))
                if h["con"] != (kind == "c") and not (h["con"] and jt): k += 25
                if h["goal"] != (kind == "g"): k += 12
                if kind not in ("c", "g"): k += 12 * (h["der"] != (kind in ("v", "w", "dq")))
                if kind == "w" and not h["gyr"]: k += 4
                if kind == "v" and h["gyr"]: k += 8
                if kind in ("p", "v", "g") and h["rot"]: k += 10
                if kind == "r" and not h["rot"]: k += 6
                if jt:
                    if h["side"] is not None: k += 15 * (h["side"] != i // 6)
                    if h["jn"] is not None: k += 15 * (h["jn"] != i % 6)
                    elif ln == 12: k += 14 * (eff[p] != i)
                    elif ln == 6: k += 5 * (p[-1] != i % 6)
                    if ln in (2, 3, 4): k += 10
                elif kind == "c":
                    if h["side"] is not None: k += 15 * (h["side"] != i)
                    elif ln: k += 5 * (p[-1] != i)
                else:
                    if h["ax"] is not None: k += 12 * (h["ax"] != i)
                    elif ln: k += 5 * (p[-1] != i)
                    if ln in (6, 12): k += 15
                row.append(c0 + k); br.append(b0)
            row += [45.] * len(TG)  # "missing"
            C.append(row); best.append(br)
        a = hung(C); vote = {}
        for ti, j in enumerate(a):
            if j < len(L): 
                f = (TG[ti][0], fam(L[j])); vote.setdefault(f, []).append(ti)
        m = {}
        us = {}
        for (kind, f), tis in sorted(vote.items(), key=lambda x: 'prqvwgdqc'.find(x[0][0]) if x[0][0] != 'dq' else 6):
            pk = {'dq': 'q', 'w': 'r'}.get(kind)
            u = unit(H[a[tis[0]]]["s"]) if kind != "c" else 1
            if not u:
                u = min(SCALES[kind], key=lambda sc: (3.0 * (sc != us[pk]) if pk in us else (sc != 1) * 1.0) + sum(min((abs(float(F[L[a[ti]]]) / sc - ref[kind][TG[ti][1]]) if best[ti][a[ti]][1] > 0 else abs(float(F[L[a[ti]]]) / sc + ref[kind][TG[ti][1]])) / SIG[kind], 6) ** 2 for ti in tis))
            us[kind] = u
            for ti in tis:
                sg = best[ti][a[ti]][1]
                if pk and (pk, TG[ti][1]) in m: sg = 1 if m[pk, TG[ti][1]][1] > 0 else -1
                m[TG[ti]] = (L[a[ti]], u * sg)
        self.map = m
        self.body = any("body" in H[a[i]]["s"] or "local" in H[a[i]]["s"] for i in range(3, 6) if a[i] < len(L))
        self.st = None
        for p, v in F.items():
            k = set(toks(p))
            if isinstance(v, str) and k & {"status", "state", "mode", "health", "stat", "condition"}: self.st = (p, 0); break
            if isinstance(v, bool) and k & {"fallen", "down", "fall", "limp"}: self.st = (p, 1); break
            if isinstance(v, bool) and k & {"ok", "upright", "alive", "up", "healthy"}: self.st = (p, 2); break
        self.keys = len(F)
        miss = [k for k in TG if k not in m]
        self.log = "MAP miss=%s st=%s " % (miss, self.st) + " ".join("%s%d<-%s*%.3g" % (k[0], k[1], ".".join(map(str, p)), s) for k, (p, s) in m.items())

    def read(self, S, ref):
        """-> new state dict (p v r w q dq g c, ok) or raises KeyError when the layout changed"""
        self.ref = ref
        F = self.expand(S); o = {k: list(v) for k, v in ref.items() if k != "ok"}
        for (k, i), (p, s) in self.map.items():
            v = F[p]
            if v is None: continue
            o[k][i] = float(v) / s if k != "c" else (1 if v > 0.5 else 0)
        o["r"] = [math.remainder(a, 2 * math.pi) for a in o["r"]]
        if self.body:
            r, p, y = o["r"]; a, b, c = o["v"]
            b, c = cos(r) * b - sin(r) * c, sin(r) * b + cos(r) * c
            a, c = cos(p) * a + sin(p) * c, -sin(p) * a + cos(p) * c
            o["v"] = [cos(y) * a - sin(y) * b, sin(y) * a + cos(y) * b, c]
        for d, b in (("v", "p"), ("w", "r"), ("dq", "q")):
            for i in range(len(o[d])):
                md, mb = (d, i) not in self.map, (b, i) not in self.map
                if md and not mb: o[d][i] = .85 * ref[d][i] + .15 * math.remainder(o[b][i] - ref[b][i], 2 * math.pi) / .002
                if mb and not md: o[b][i] = ref[b][i] + .002 * o[d][i]
        if self.st:
            v = F[self.st[0]]
            if self.st[1] == 0: o["ok"] = not any(w in str(v).lower() for w in ("down", "fall", "limp", "fault", "err", "bad", "off"))
            else: o["ok"] = (not v) if self.st[1] == 1 else bool(v)
        else: o["ok"] = o["p"][2] > .52 and max(abs(o["r"][0]), abs(o["r"][1])) < 1.05
        return o

def std(S):
    return dict(p=[S["x"], S["y"], S["z"]], v=[S["vx"], S["vy"], S["vz"]], r=[S["roll"], S["pitch"], S["yaw"]], w=[S["wx"], S["wy"], S["wz"]],
                q=list(S["q"]), dq=list(S["dq"]), g=list(S["goal"]), c=list(S["contact"]), ok=S["status"] == "ok")
