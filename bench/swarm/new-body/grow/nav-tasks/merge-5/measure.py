"""Points from a wrist camera -> the loose thing in them: where it is, how high, and how to lay two jaws across it. Pure geometry, no state."""
import math

import numpy as np

from arms import SIGN, yaw_mat
from hands import REACH, Thing

DEEP, KNUCKLES = 0.050, 0.030    # the fingertips always reach this far down beside a thing; further only what fits between the first phalanges
ARM_REACH = 0.385                # m, see strain(): up to here the hand gets where it is sent within 2 mm, 0.03 beyond it is 2 to 5 cm short


def strain(depth, out, turn):
    """How far a grasp from above stretches the arm, in metres of depth. depth: ahead of the pelvis as if it stood 0.27 m behind the edge;
    out: outward from the middle; turn: heading of the hand, inward positive. A straight-line fit to 125 solved reaches (test_fetch.py --reach)."""
    return depth + 0.45 * max(out - 0.05, 0.0) + 0.13 * max(turn, 0.0) + 0.15 * max(-turn - 0.6, 0.0)


def lumps(P, cell=0.012):
    """Loose points -> index arrays of the groups that touch each other on the floor plan, biggest first."""
    if not len(P):
        return []
    key = np.floor(P[:, :2] / cell).astype(int)
    cells = {}
    for i, k in enumerate(map(tuple, key.tolist())):
        cells.setdefault(k, []).append(i)
    out, todo = [], set(cells)
    while todo:
        stack, group = [todo.pop()], []
        while stack:
            a, b = stack.pop()
            group += cells[a, b]
            for n in ((a + i, b + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if n in todo:
                    todo.discard(n)
                    stack.append(n)
        out.append(np.array(group))
    return sorted(out, key=len, reverse=True)


def level(P, told):
    """Height of the worktop in a cloud, near the told one."""
    z = P[np.abs(P[:, 2] - told) < 0.035, 2]
    if len(z) < 60:
        return told
    n, e = np.histogram(z, 28, (told - 0.035, told + 0.035))
    k = int(n.argmax())
    return float(np.median(z[np.abs(z - 0.5 * (e[k] + e[k + 1])) < 0.004]))


def measure(P, near, base, side, radius, pelvis, avoid=()):
    """The thing nearest to `near` in a cloud of points (x into the fixture, y left) -> Thing, or None. pelvis: where the robot stands.
    avoid: where other things stand; what is nearer to one of them than to `near` is theirs."""
    d = np.hypot(P[:, 0] - near[0], P[:, 1] - near[1])
    for o in avoid:
        mine = d < np.hypot(P[:, 0] - o[0], P[:, 1] - o[1])
        P, d = P[mine], d[mine]
    P = P[(d < radius + 0.10) & (P[:, 2] > base + 0.009) & (P[:, 2] < base + 0.30)]
    best = None
    for idx in lumps(P):
        Q = P[idx]
        if len(Q) < 14 or Q[:, 2].max() < base + 0.013:
            continue
        lo, hi = Q[:, :2].min(0), Q[:, :2].max(0)
        away = float(np.linalg.norm(0.5 * (lo + hi) - near))
        if away < radius and max(hi - lo) < 0.30 and (best is None or away < best[0]):
            best = (away, Q)
    if best is None or best[0] > 0.05:               # nothing has its middle at the place told: does something there touch a neighbour? Then keep that part
        core = P[np.hypot(P[:, 0] - near[0], P[:, 1] - near[1]) < 0.05]
        if len(core) > 40:
            best = 0.0, core
    if best is None:
        return None
    Q, s = best[1], SIGN[side]
    high = float(np.quantile(Q[:, 2], 0.98))
    whole = Q
    if high - base > DEEP + 0.02:                    # what counts is the part the fingers will hold: the neck of a bottle
        Q = Q[Q[:, 2] > high - DEEP]
    # the jaws close along the heading `a` of the hand; turned inwards is easy for an arm, outwards hardly
    choice, mid = None, 0.5 * (Q[:, :2].min(0) + Q[:, :2].max(0))
    for a in np.arange(-1.2, 1.45, 0.1):
        u = np.array((math.cos(s * a), math.sin(s * a)))
        x = Q[:, :2] @ u
        w = float(np.quantile(x, 0.99) - np.quantile(x, 0.01))
        far = strain(mid[0] - pelvis[0] - 0.27, -s * (mid[1] - pelvis[1]), a)
        cost = w + 0.025 * max(abs(a - 0.2) - 0.35, 0.0) + max(far - ARM_REACH, 0.0) + 5.0 * max(w - 0.082, 0.0)      # what does not fit the jaws is worse than any stretch
        if choice is None or cost < choice[0]:
            choice = cost, s * a, w, far
    _, yaw, w, far = choice
    R = yaw_mat(yaw)[:2, :2]
    q = Q[:, :2] @ R
    lo, hi = np.quantile(q, 0.01, 0), np.quantile(q, 0.99, 0)
    half = 0.5 * (high - base)
    t = Thing("found", [("box", (0.5 * max(w, 0.012), 0.5 * float(hi[1] - lo[1]), half), (0, 0, 0))], half, R @ (0.5 * (lo + hi)), yaw)
    t.points, t.deep, t.strain = len(Q), DEEP, far
    x = whole[:, :2] @ R[:, 0]
    x, z = np.abs(x - 0.5 * (lo[0] + hi[0])), whole[:, 2]
    for deep in np.arange(DEEP, 0.10, 0.005):
        up = z - max(high - deep, base) - REACH + 0.008    # from the last joint of the fingers on the gap narrows
        if ((up > 0) & (2 * x > KNUCKLES + (w + 0.02 - KNUCKLES) * (1 - up / 0.046))).sum() > 3:
            break
        t.deep = float(deep)
        if high - deep < base:
            break
    return t
