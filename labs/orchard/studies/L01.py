"""L01: bounded kinematic search, not evidence of contact, perception or physical success.
Every arm pays nine IK starts, 22 iterations each. Public chain, synthetic joint box.
Primary score = fraction of four targets reached with palm, index and target framed.
The same world is also scored for reach alone. Never read arm identity in the evaluator.
"""

import itertools
import math
import random

import prim_arm_fk as fk
import prim_bodyview as eye

P = (0, 0, 0.75)
Q = (1, 0, 0, 0)


def scene(regime, seed):
    r = random.Random(seed)
    height = {"low": 0.89, "middle": 1.10, "high": 1.30}[regime]
    for side, d in itertools.product(("left", "right"), (0.39, 0.52)):
        s = 1 if side == "left" else -1
        yield (
            side,
            (d + r.uniform(-0.055, 0.055), s * r.uniform(-0.14, 0.29), height + r.uniform(-0.11, 0.11)),
        )


def starts(method, seed):
    u = [0.0, -0.125, 0.125, -0.25, 0.25, -0.375, 0.375, -0.50, 0.50]
    rng = random.Random(seed ^ 76543)
    if method == "base":
        return [(0.0, 0.0, [0.0] * 7)] + [
            (0.0, 0.0, [rng.uniform(-0.38, 0.38) for _ in range(7)]) for i in range(8)
        ]
    if method in ("F", "G"):
        width = 0.18 if method == "F" else 0.40
        return [(a, b, [0.0] * 7) for a, b in itertools.product((0.0, -width, width), repeat=2)]
    pairs = {
        "A": [(x, 0) for x in u],
        "B": [(0, x) for x in u],
        "C": [(x, x) for x in u],
        "D": [(x, 0) for x in u[:5]] + [(0, x) for x in u[1:5]],
        "E": [(x, -x) for x in u],
        "H": [(x, 0.35 * math.sin(i * 2.4)) for i, x in enumerate(u)],
    }
    return [(a, b, [0.0] * 7) for a, b in pairs[method]]


def pixel(q, point):
    origin, axes = eye.camera_pose(q, P, Q)
    return eye.pixel([sum((x - y) * z for x, y, z in zip(point, origin, axis)) for axis in axes])


def solve(side, target, yaw, pitch, delta):
    sign = 1 if side == "left" else -1
    q = [0.0] * 43
    q[12], q[14] = yaw * sign, pitch
    tip = (0.210, 0.0046 * sign, 0.0285)
    start = 15 if side == "left" else 22
    q[start : start + 7] = [
        u + v for u, v in zip([-0.9, 0.25 * sign, 0.25 * sign, 0.1, 0.0, 0.0, 0.0], delta)
    ]
    bounds = [
        (-2.5, 1.0),
        (-0.5, 1.8) if sign == 1 else (-1.8, 0.5),
        (-1.9, 1.9),
        (-0.9, 1.8),
        (-1.5, 1.5),
        (-1.1, 1.1),
        (-1.1, 1.1),
    ]
    for _ in range(22):
        p, _, j, _, ids = fk.arm_fk_full(q, side, P, Q, tip)
        a = [[sum(c[i] * c[k] for c in j) + (0.004 if i == k else 0) for k in range(3)] for i in range(3)]
        d = fk.solve_3x3(a, [u - v for u, v in zip(target, p)])
        for joint, col, (lo, hi) in zip(ids, j, bounds):
            step = sum(x * y for x, y in zip(col, d))
            q[joint] = max(lo, min(hi, q[joint] + max(-0.18, min(0.18, step))))
    p = fk.arm_fk_full(q, side, P, Q, tip)[0]
    pts, _ = eye.arm_in_view(q, side)
    if math.dist(pixel(q, p), pts["index"]) > 0.001:
        raise ValueError("point/frame mismatch")
    reach = math.dist(p, target) <= 0.012
    framed = all(eye.in_view(x, 10) for x in [pts["palm"], pts["index"], pixel(q, target)])
    return int(reach), int(reach and framed)


def evaluate(method, regime, seed):
    options = starts(method, seed)
    assert len(options) == 9
    reached = framed = 0
    for side, t in scene(regime, seed):
        outcomes = [solve(side, t, *args) for args in options]
        reached += max(a for a, b in outcomes)
        framed += max(b for a, b in outcomes)
    return {
        "score": framed / 4,
        "metrics": {"reached": reached, "framed": framed, "targets": 4, "ik_calls": 36},
    }
