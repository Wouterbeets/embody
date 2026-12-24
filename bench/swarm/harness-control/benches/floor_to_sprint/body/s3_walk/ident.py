"""Blind identification: limbs from the resting layout, motors from what each pulse turned."""
from math import sqrt


def limbs(s):
    """Lying on the back, head at -x (up_z ~ 0): sort anonymous limbs by where they rest."""
    p = s["limbs"]["p"]; mid = sorted((i for i in range(len(p)) if abs(p[i][1]) < .05), key=lambda i: p[i][0])
    b = dict(torso=mid[0], pelvis=mid[-1])
    for sd, sg in (("L", 1), ("R", -1)):
        x = sorted((i for i in range(len(p)) if p[i][1] * sg > .05), key=lambda i: p[i][0])
        for name, i in zip(("uarm", "farm", "thigh", "shin", "foot"), x): b[sd + name] = i
    return b


EDGES = [("torso", "uarm"), ("uarm", "farm"), ("pelvis", "thigh"), ("thigh", "shin"), ("shin", "foot")]
ROLE = {("uarm", 1): "sp", ("uarm", 0): "sr", ("farm", 1): "el", ("thigh", 1): "hp", ("thigh", 0): "hr",
        ("thigh", 2): "hy", ("shin", 1): "kn", ("foot", 1): "ap", ("foot", 0): "ar"}


def frame(q):
    """Columns: the limb's own x, y, z axes in world coordinates."""
    w, x, y, z = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)),
            (2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)),
            (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)))


def turned(b, trace, j):
    """Which joint's relative spin equals motor j's own dq over the whole pulse? -> (misfit, role, side, sign)"""
    best = None; dq = [s["motors"]["dq"][j] for s in trace]; n = sum(v * v for v in dq) + 1e-9
    for sd in "LR":
        for a, c in EDGES:
            ia, ic = b.get(a, b.get(sd + a)), b[sd + c]; rel = []
            for s in trace:
                f = frame(s["limbs"]["q"][ia]); W = s["limbs"]["w"]; d = [W[ic][k] - W[ia][k] for k in range(3)]
                rel.append([sum(f[ax][k] * d[k] for k in range(3)) for ax in range(3)])
            for ax in range(3):
                if (c, ax) in ROLE:
                    for sg in (1, -1):
                        e = sum((v[ax] - sg * x) ** 2 for v, x in zip(rel, dq)) / n
                        if best is None or e < best[0]: best = (e, ROLE[c, ax], sd, sg)
    return best
