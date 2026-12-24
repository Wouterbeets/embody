"""L06: changed body or changed world? Synthetic kinematics on the public arm chain.

One right arm with a wrist camera probes a table carrying two marks, 12 observations in all.
The servo closes on the encoder, so a sensor offset never shows in encoder minus command.
After probing, reaches at new poses are scored: half fixed to the pelvis, half to the table.
Strategy names select a policy in `POLICIES` and are seen by neither the world nor the scorer.
"""

import math
import random

import prim_arm_fk as fk

P, Q = (0.0, 0.0, 0.75), (1.0, 0.0, 0.0, 0.0)
JOINTS = range(7)
HOME = (-0.7, -0.35, -0.2, 0.4, 0.0, 0.0, 0.0)
HALF = (0.5, 0.3, 0.5, 0.6, 0.7, 0.5, 0.5)
MARKS = ((0.42, -0.30, 0.86), (0.42, 0.02, 0.86))
N_OBS, N_REACH = 12, 6
SPEED = 0.5  # rad/s per joint at speed factor 1; factor 2 is the limit
TOL, CREDIT, CAP = 0.015, 0.25, 0.10
ENC_SD = 0.002
KINDS = ("none",) * 2 + ("body",) * 4 + ("world",) * 4 + ("both",) * 2 + ("twin_body",) * 2 + ("twin_world",) * 2
REGIMES = {
    "sensor drift": {"sensor": True, "actuator": False, "noise": 1.0},
    "actuator drift": {"sensor": False, "actuator": True, "noise": 1.0},
    "both with noise": {"sensor": True, "actuator": True, "noise": 2.0},
}
VIS_SD, OUTLIER = 0.004, 0.06


# ---------- shared geometry ----------
def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unrotate(r, v):
    return fk.quat_rot((r[0], -r[1], -r[2], -r[3]), v)


def arm(q7):
    q = [0.0] * 29
    q[22:29] = q7
    p, r, jac, axes, _ = fk.arm_fk_full(q, "right", P, Q)
    return p, r, jac, axes


def sees(q7, point):
    p, r, _, _ = arm(q7)
    return unrotate(r, [x - y for x, y in zip(point, p)])


def shoulder_turn(angle, point):
    """Where a fixed point must go so that it looks as it would after a hidden first-joint offset."""
    q = [0.0] * 29
    _, _, _, axes, _ = fk.arm_fk_full(q, "right", P, Q)
    ax = axes[0]
    b = fk.quat_rot
    # first joint origin: waist chain at zero, then the first arm link
    o = [0.0, 0.0, 0.0]
    for link in (fk.WAIST_CHAIN[0], fk.WAIST_CHAIN[1], fk.WAIST_CHAIN[2], fk.R_ARM_CHAIN[0]):
        o = [x + y for x, y in zip(o, link[1])]
    o = [x + y for x, y in zip(o, P)]
    h = 0.5 * angle
    rot = (math.cos(h), *(math.sin(h) * x for x in ax))
    return tuple(x + y for x, y in zip(o, b(rot, [x - y for x, y in zip(point, o)])))


# ---------- the world ----------
class World:
    """Holds the truth. Policies receive `probe` and, after probing, `reaches` only."""

    def __init__(self, kind, setup, seed, vis_sd=VIS_SD, outlier=OUTLIER):
        r = random.Random(seed)
        self.s, self.a, self.w = [0.0] * 7, [0.0] * 7, (0.0, 0.0, 0.0)
        self.ks = self.ka = 0.0
        self.noise, self.vis_sd, self.outlier = setup["noise"], vis_sd, outlier
        fault = []
        for _ in range(2):  # drawn for both channels in every world, used only where they apply
            joints = r.sample(range(7), 2)
            fault.append(([(j, r.choice((-1, 1)) * r.uniform(0.04, 0.12)) for j in joints],
                          r.uniform(0.02, 0.08) if r.random() < 0.5 else 0.0))
        direction = [r.gauss(0, 1) for _ in range(3)]
        size = r.uniform(0.025, 0.07) / math.hypot(*direction)
        turn = r.choice((-1, 1)) * r.uniform(0.05, 0.12)
        self.k_body, self.k_table, self.ramp = r.randrange(6), r.randrange(6), r.uniform(0.0, 0.5)
        if kind in ("body", "both"):
            if setup["sensor"]:
                self.ks = fault[0][1]
                for j, x in fault[0][0]:
                    self.s[j] = x
            if setup["actuator"]:
                self.ka = fault[1][1]
                for j, x in fault[1][0]:
                    self.a[j] = x
        if kind in ("world", "both"):
            self.w = tuple(size * x for x in direction)
        self.twin = kind.startswith("twin")
        if self.twin:
            self.k_table, self.ramp = self.k_body, 0.0
            if kind == "twin_body":
                self.s[0] = turn
            else:
                self.w = tuple(x - y for x, y in zip(shoulder_turn(turn, MARKS[0]), MARKS[0]))
        self.events = [
            {"enc": [r.gauss(0, 1) for _ in range(7)],
             "vis": [[r.gauss(0, 1) for _ in range(3)] for _ in MARKS],
             "bad": [r.random() for _ in MARKS],
             "jump": [[r.uniform(-0.05, 0.05) for _ in range(3)] for _ in MARKS]}
            for _ in range(N_OBS)]
        self.targets = [(pose_in_box(r), [r.uniform(-SPEED, SPEED) for _ in JOINTS], i % 2 == 1) for i in range(N_REACH)]
        self.t = 0

    def level(self, t):
        return self.ramp * min(1.0, t / N_OBS) + (1 - self.ramp) * (t >= self.k_body)

    def true_angles(self, u, v, t):
        g = self.level(t)
        e = [x + g * (a - self.ka * z) for x, a, z in zip(u, self.a, v)]
        return e, [x - g * (s - self.ks * z) for x, s, z in zip(e, self.s, v)]

    def table(self, t):
        return self.w if t >= self.k_table else (0.0, 0.0, 0.0)

    def probe(self, u, v):
        if self.t >= N_OBS:
            raise ValueError("observation budget spent")
        u = [max(h - d, min(h + d, x)) for x, h, d in zip(u, HOME, HALF)]
        v = [max(-2 * SPEED, min(2 * SPEED, x)) for x in v]
        t, ev = self.t, self.events[self.t]
        self.t += 1
        e, q = self.true_angles(u, v, t)
        w = self.table(t)
        blur = self.vis_sd * self.noise * (1 + 0.5 * math.sqrt(sum(x * x for x in v) / 7) / SPEED)
        seen = []
        for i, m in enumerate(MARKS):
            y = sees(q, [x + d for x, d in zip(m, w)])
            bad = ev["bad"][i] < self.outlier * self.noise
            y = [x + blur * z + (j if bad else 0.0) for x, z, j in zip(y, ev["vis"][i], ev["jump"][i])]
            seen.append(None if self.twin and i == 1 else y)
        return {"t": t, "u": u, "v": v, "e": [x + ENC_SD * self.noise * z for x, z in zip(e, ev["enc"])], "marks": seen}

    def miss_distance(self, u, target):
        posture, v, on_table = target
        _, q = self.true_angles(u, v, N_OBS)
        place = arm(posture)[0]
        if on_table:
            place = [x + d for x, d in zip(place, self.w)]
        return math.dist(arm(q)[0], place)


def pose_in_box(r, scale=1.0):
    return [h + scale * r.uniform(-d, d) for h, d in zip(HOME, HALF)]


# ---------- shared estimator ----------
SD_S, SD_K, SD_W, SD_A, SD_RAMP = 0.05, 0.04, 0.03, 0.05, 0.025
NOISE = 0.009  # assumed vision sd, chosen as the best value for the baseline on scratch seeds; the true level is not revealed


def cholesky(a):
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        li = low[i]
        for j in range(i + 1):
            lj = low[j]
            x = a[i][j] - sum(li[k] * lj[k] for k in range(j))
            li[j] = math.sqrt(x) if i == j else x / lj[j]
    return low


def forward(low, b):
    y = []
    for row, x in zip(low, b):
        y.append((x - sum(row[k] * y[k] for k in range(len(y)))) / row[len(y)])
    return y


def solve(low, b):
    y = forward(low, b)
    n = len(y)
    for i in reversed(range(n)):
        y[i] = (y[i] - sum(low[k][i] * y[k] for k in range(i + 1, n))) / low[i][i]
    return y


def mark_model(e, v, mark, s, ks, w):
    """Predicted mark in the hand frame, and its derivative by (s0..s6, ks, w0..w2)."""
    q = [x - y + ks * z for x, y, z in zip(e, s, v)]
    p, r, jac, axes = arm(q)
    d = [m + x - y for m, x, y in zip(mark, w, p)]
    by_q = [unrotate(r, [-(a + b) for a, b in zip(j, cross(ax, d))]) for j, ax in zip(jac, axes)]
    cols = [[-x for x in c] for c in by_q]
    cols.append([sum(c[i] * z for c, z in zip(by_q, v)) for i in range(3)])
    cols += [unrotate(r, unit) for unit in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return unrotate(r, d), cols


def basis(t, start):
    """Time shape of (body, table) parameters. start=None: constant over the whole session."""
    if start is None:
        return (1.0,), (1.0,)
    on = 1.0 if t >= start else 0.0
    return (on, t / N_OBS), (on,)


def fit_vision(obs, start=None, rounds=7):
    nb = 1 if start is None else 2
    size = 8 * nb + 3
    x = [0.0] * size
    sd = ([SD_S] * 7 + [SD_K]) + (([SD_RAMP] * 7 + [SD_K / 2]) if nb == 2 else []) + [SD_W] * 3
    prior = [1 / z ** 2 for z in sd]
    for it in range(rounds):
        info = [[prior[i] if i == j else 0.0 for j in range(size)] for i in range(size)]
        grad = [-c * z for c, z in zip(prior, x)]
        cost = sum(c * z * z for c, z in zip(prior, x))
        scale = NOISE * (4.0 if it < 2 else 2.0 if it < 3 else 1.0)  # anneal the redescending loss
        for o in obs:
            fb, fw = basis(o["t"], start)
            body = [sum(f * x[8 * b + i] for b, f in enumerate(fb)) for i in range(8)]
            w = [fw[0] * z for z in x[8 * nb:]]
            for m, y in zip(MARKS, o["marks"]):
                if y is None:
                    continue
                pred, cols = mark_model(o["e"], o["v"], m, body[:7], body[7], w)
                res = [a - b for a, b in zip(y, pred)]
                z2 = sum(z * z for z in res) / (3 * scale * scale)
                weight = 1 / (1 + z2 / 2) ** 2 / (NOISE * NOISE)
                cost += 6 * z2 / (2 + z2)
                full = [[f * c for c in cols[i]] for f in fb for i in range(8)]
                full += [[fw[0] * c for c in cols[8 + i]] for i in range(3)]
                for i, ci in enumerate(full):
                    a0, a1, a2 = weight * ci[0], weight * ci[1], weight * ci[2]
                    if a0 == a1 == a2 == 0.0:
                        continue
                    grad[i] += a0 * res[0] + a1 * res[1] + a2 * res[2]
                    row = info[i]
                    for j in range(i + 1):
                        cj = full[j]
                        row[j] += a0 * cj[0] + a1 * cj[1] + a2 * cj[2]
        low = cholesky(info)
        if it < rounds - 1:
            x = [z + max(-0.1, min(0.1, d)) for z, d in zip(x, solve(low, grad))]
    ends = (1.0,) * nb
    now = [sum(f * x[8 * b + i] for b, f in enumerate(ends)) for i in range(8)]
    return {"s": now[:7], "ks": now[7], "w": x[8 * nb:], "low": low, "nb": nb, "cost": cost}


def fit_encoder(obs, start=None, rounds=8):
    """Actuator offsets and lag from encoder minus command: robust, observation by observation."""
    nb = 1 if start is None else 2
    size = 8 * nb
    sd = [SD_A] * 7 + [SD_K] + ([SD_RAMP] * 7 + [SD_K / 2] if nb == 2 else [])
    x, sd_e = [0.0] * size, 0.004
    for it in range(rounds):
        info = [[1 / sd[i] ** 2 if i == j else 0.0 for j in range(size)] for i in range(size)]
        rhs = [0.0] * size
        cost = sum((z / c) ** 2 for z, c in zip(x, sd))
        scale = sd_e * (6.0 if it < 2 else 3.0 if it < 4 else 1.0)
        for o in obs:
            fb = basis(o["t"], start)[0]
            rows = []
            for j in JOINTS:
                row = [0.0] * size
                for b, f in enumerate(fb):
                    row[8 * b + j], row[8 * b + 7] = f, -f * o["v"][j]
                rows.append(row)
            y = [a - b for a, b in zip(o["e"], o["u"])]
            z2 = sum((a - sum(c * d for c, d in zip(r, x))) ** 2 for a, r in zip(y, rows)) / (7 * scale * scale)
            weight = 1 / (1 + z2 / 2) ** 2 / sd_e ** 2
            cost += 14 * z2 / (2 + z2)
            for a, r in zip(y, rows):
                idx = [i for i, c in enumerate(r) if c]
                for i in idx:
                    rhs[i] += weight * r[i] * a
                    for k in idx:
                        info[i][k] += weight * r[i] * r[k]
        if it < rounds - 1:
            x = solve(cholesky(info), rhs)
    now = [sum(x[8 * b + i] for b in range(nb)) for i in range(8)]
    return {"a": now[:7], "ka": now[7], "cost": cost}


def estimate(obs, timed=False):
    if not timed:
        return {**fit_vision(obs), **{k: v for k, v in fit_encoder(obs).items() if k != "cost"}}
    enc = min((fit_encoder(obs, k) for k in range(7)), key=lambda f: f["cost"])
    vis = min((fit_vision(obs, k) for k in range(7)), key=lambda f: f["cost"])
    return {**vis, "a": enc["a"], "ka": enc["ka"]}


def plan(est, target):
    """Command for one reach, and the predicted tip error covariance trace."""
    posture, v, on_table = target
    q = list(posture)
    if on_table:
        goal = [x + d for x, d in zip(arm(posture)[0], est["w"])]
        for _ in range(4):
            p, _, jac, _ = arm(q)
            m = [[sum(c[i] * c[k] for c in jac) + (1e-4 if i == k else 0) for k in range(3)] for i in range(3)]
            d = fk.solve_3x3(m, [x - y for x, y in zip(goal, p)])
            q = [x + sum(a * b for a, b in zip(c, d)) for x, c in zip(q, jac)]
    u = [x - a + est["ka"] * z + s - est["ks"] * z for x, a, s, z in zip(q, est["a"], est["s"], v)]
    return u, spread(est["low"], est["nb"], q, v, on_table)


def reach_rows(q, v, on_table):
    """Derivative of tip error by (s, ks, w)."""
    _, _, jac, _ = arm(q)
    cols = [list(c) for c in jac]
    cols.append([-sum(c[i] * z for c, z in zip(jac, v)) for i in range(3)])
    cols += [[float(on_table and i == k) for k in range(3)] for i in range(3)]
    return [[c[k] for c in cols] for k in range(3)]


def spread(low, nb, q, v, on_table):
    total = 0.0
    for row in reach_rows(q, v, on_table):
        y = forward(low, row[:8] * nb + row[8:])
        total += sum(z * z for z in y)
    return total


def hit_chance(trace):
    """Chance that an isotropic 3-D Gaussian error with this covariance trace lies within TOL."""
    z = TOL / math.sqrt(trace / 3)
    return math.erf(z / math.sqrt(2)) - math.sqrt(2 / math.pi) * z * math.exp(-z * z / 2)


REFERENCE = [pose_in_box(random.Random(4242 + i)) for i in range(4)]


def shift_of(s):
    return sum(math.dist(arm(q)[0], arm([a - b for a, b in zip(q, s)])[0]) for q in REFERENCE) / len(REFERENCE)


def verdict(est):
    """The policy's own answer: (body changed, table moved)."""
    hidden = shift_of(est["s"])
    shown = shift_of(est["a"])
    return max(hidden, shown) > 0.015, math.hypot(*est["w"]) > 0.015


# ---------- probe policies: (step, history, private random stream) -> command, velocity ----------
STILL = [0.0] * 7


def glide(r, factor=1.0):
    return [factor * SPEED * r.uniform(-1, 1) for _ in JOINTS]


def random_poses(i, obs, r):
    return pose_in_box(r), glide(r)


def one_pose(i, obs, r):
    return list(HOME), STILL


def two_views(i, obs, r):
    sign = 1 if i % 2 else -1
    return [h + sign * 0.6 * d * z for h, d, z in zip(HOME, HALF, (1, -1, 1, 1, -1, 1, -1))], STILL


def mirrored(i, obs, r):
    if i % 2 == 0:
        return pose_in_box(r), glide(r)
    last = obs[-1]
    return [2 * h - x for h, x in zip(HOME, last["u"])], [-x for x in last["v"]]


def wrist_only(i, obs, r):
    pose, v = pose_in_box(r), glide(r)
    return list(HOME[:4]) + pose[4:], [0.0] * 4 + v[4:]


def multi_speed(i, obs, r):
    if i % 3 == 0:
        return pose_in_box(r), STILL
    first = obs[i - i % 3]
    if i % 3 == 1:
        return first["u"], glide(r)
    return first["u"], [2 * x for x in obs[-1]["v"]]


def informative(i, obs, r):
    options = [(pose_in_box(r), glide(r, r.choice((0.0, 1.0, 2.0)))) for _ in range(16)]
    if i < 3:
        return options[0]
    est = fit_vision(obs)
    enc = fit_encoder(obs)
    tasks = [(pose_in_box(r), glide(r), k % 2 == 1) for k in range(6)]
    rows = [row[:] for q, v, tab in tasks for row in reach_rows(q, v, tab)]
    seen = [m for m, y in zip(MARKS, obs[-1]["marks"]) if y is not None]
    solved = [solve(est["low"], row) for row in rows]
    best = None
    for u, v in options:
        e = [x + a - enc["ka"] * z for x, a, z in zip(u, enc["a"], v)]
        sd = NOISE * (1 + 0.5 * math.sqrt(sum(x * x for x in v) / 7) / SPEED)
        h = []
        for m in seen:
            _, cols = mark_model(e, v, m, est["s"], est["ks"], est["w"])
            h += [[c[k] / sd for c in cols] for k in range(3)]
        half = [solve(est["low"], row) for row in h]
        n = len(h)
        gram = [[sum(a * b for a, b in zip(h[i_], half[j])) + (i_ == j) for j in range(n)] for i_ in range(n)]
        low = cholesky(gram)
        gain = 0.0
        for z in solved:
            y = forward(low, [sum(a * b for a, b in zip(row, z)) for row in h])
            gain += sum(c * c for c in y)
        if best is None or gain > best[0]:
            best = (gain, u, v)
    return best[1], best[2]


# name -> (probe policy, solver with jump time and ramp, may abstain)
POLICIES = {
    "base": (random_poses, False, False),
    "A": (one_pose, False, False),
    "B": (two_views, False, False),
    "C": (mirrored, False, False),
    "D": (wrist_only, False, False),
    "E": (multi_speed, False, False),
    "F": (informative, False, False),
    "G": (random_poses, True, False),
    "H": (random_poses, False, True),
}


def act(policy, probe, reveal, stream):
    """Everything a policy does. It sees observations and, after its last one, the reach list."""
    choose, timed, may_abstain = policy
    obs = []
    for i in range(N_OBS):
        u, v = choose(i, obs, stream)
        obs.append(probe(u, v))
    est = estimate(obs, timed)
    commands = []
    for target in reveal():
        u, trace = plan(est, target)
        commands.append(None if may_abstain and hit_chance(trace) < CREDIT else u)
    return obs, est, commands


def episode(policy, kind, setup, seed, **knobs):
    world = World(kind, setup, seed, **knobs)

    def reveal():
        if world.t != N_OBS:
            raise ValueError("reaches are revealed only after the last observation")
        return list(world.targets)

    obs, est, commands = act(policy, world.probe, reveal, random.Random(seed ^ 0x5EED))
    dist = [None if u is None else world.miss_distance(u, t) for u, t in zip(commands, world.targets)]
    truth = (max(shift_of(world.s), shift_of(world.a)) > 0.015, math.hypot(*world.w) > 0.015)
    return {"obs": obs, "est": est, "dist": dist, "right": verdict(est) == truth, "world": world}


def block(policy, setup, seed, **knobs):
    out = dict.fromkeys(("hits", "abstain", "twin_hits", "twin_abstain", "right_plain", "right_twin"), 0)
    error = travel = 0.0
    tried = 0
    for n, kind in enumerate(KINDS):
        ep = episode(policy, kind, setup, seed * 64 + n, **knobs)
        twin = kind.startswith("twin")
        for d in ep["dist"]:
            hit, gone = d is not None and d <= TOL, d is None
            out["hits"] += hit
            out["abstain"] += gone
            out["twin_hits"] += hit and twin
            out["twin_abstain"] += gone and twin
            if d is not None:
                error += min(CAP, d)
                tried += 1
        out["right_twin" if twin else "right_plain"] += ep["right"]
        path = [o["u"] for o in ep["obs"]]
        travel += sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    total = len(KINDS) * N_REACH
    out["reaches"] = total
    out["miss"] = tried - out["hits"]
    out["error_mm"] = round(1000 * error / max(1, tried), 4)
    out["travel_rad"] = round(travel / len(KINDS), 4)
    return {"score": (out["hits"] + CREDIT * out["abstain"]) / total, "metrics": out}


def evaluate(method, regime, seed):
    return block(POLICIES[method], REGIMES[regime], seed)
