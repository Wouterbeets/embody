"""L16: merge two separately practised controllers. Synthetic 1-D hand, not evidence about a robot.

World and scoring see only settings (six numbers) and pre-drawn cases; the arm letter is read once,
in evaluate(), to pick a builder. Every arm spends exactly PRACTICE episodes after inheriting parents.
"""

import math
import random
from collections import namedtuple
from functools import lru_cache

KEYS = ("kp", "kd", "smooth", "lead", "cap", "grip")
ANCESTOR = (60.0, 14.0, 0.30, 0.05, 25.0, 1.0)
LOW = (10.0, 2.0, 0.0, 0.0, 5.0, 0.5)
HIGH = (400.0, 60.0, 0.95, 0.40, 200.0, 8.0)
# Settings read in the same expression of the controller code (see rollout: u, est, clip, grip).
GROUPS = ((0, 1, 3), (2,), (4,), (5,))
DT, STEPS, WARM, SCORED = 0.02, 130, 12, 40
TOL = 0.10
FRICTION = 14.0
LINEAGES = 8  # independent bodies and parent pairs per seed block
TESTS, PRACTICE = 50, 96  # per lineage: tests per case type; practice episodes per arm
PARENT_ROUNDS, PARENT_CASES = 100, 12
PATCH_MAX = 2  # settings a parent may change
KEEP = 0.01  # a practised change must earn this much

Case = namedtuple("Case", "path obs load mu tau couple feats kind")
Result = namedtuple("Result", "score dropped")


# ---------------------------------------------------------------- world
def draw_body(regime, r):
    couple, noise = {
        "compatible": ((0.0, 0.004), (0.002, 0.008)),
        "hidden dependency": ((0.015, 0.035), (0.020, 0.040)),
        "shifting environment": ((0.004, 0.015), (0.008, 0.020)),
    }[regime]
    body = {
        "couple": r.uniform(*couple),
        "tau": r.uniform(0.03, 0.05),
        "delay": r.choice((1, 2)),
        "noise": r.uniform(*noise),
        "fast": r.uniform(0.55, 0.75),
        "slow": r.uniform(0.30, 0.42),
        "heavy": r.uniform(1.7, 2.6),
    }
    shift = CALM
    if regime == "shifting environment":
        shift = {
            "delay": r.choice((-1, 1, 2)),
            "noise": math.exp(r.uniform(-1.0, 1.0)),
            "heavy": math.exp(r.uniform(-0.4, 0.4)),
            "fast": math.exp(r.uniform(-0.3, 0.3)),
        }
    return body, shift


CALM = {"delay": 0, "noise": 1.0, "heavy": 1.0, "fast": 1.0}


def draw_case(kind, body, shift, amount, r):
    """kind 0: fast target, light load. 1: slow target, heavy load. 2: fast and heavy."""
    shift = shift or CALM  # practice never sees the drift
    quick, laden = kind != 1, kind != 0
    f = body["fast"] * shift["fast"] ** amount if quick else body["slow"]
    f *= r.uniform(0.85, 1.15)
    load = body["heavy"] * shift["heavy"] ** amount if laden else 0.8
    load *= r.uniform(0.75, 1.25)
    noise = body["noise"] * shift["noise"] ** amount
    delay = max(0, body["delay"] + int(round(shift["delay"] * amount)))
    p1, p2 = r.uniform(0, 2 * math.pi), r.uniform(0, 2 * math.pi)
    a1, a2 = r.uniform(0.35, 0.5), r.uniform(0.05, 0.12)
    w1, w2 = 2 * math.pi * f, 2 * math.pi * f * 1.9
    path = [
        a1 * math.sin(w1 * DT * t + p1) + a2 * math.sin(w2 * DT * t + p2) for t in range(-WARM, STEPS)
    ]
    obs = [path[max(0, i - delay)] + r.gauss(0, noise) for i in range(len(path))]
    w = obs[:WARM]
    feats = (
        abs(w[-1] + w[-2] + w[-3] - w[0] - w[1] - w[2]) / (3 * (WARM - 3) * DT),
        sum(abs(w[i] - 2 * w[i + 1] + w[i + 2]) for i in range(WARM - 2)) / (WARM - 2) * 10,
        load * math.exp(r.gauss(0, 0.4)),  # crude heft reading
    )
    return Case(path[WARM:], obs[WARM:], load, r.uniform(0.9, 1.1), body["tau"], body["couple"], feats, kind)


def rollout(genome, case, rescue=None):
    """Score one episode. `rescue` = settings to switch to, once, on trouble felt on the wire."""
    kp, kd, smooth, lead, cap, grip = genome
    path, obs, load, mu, tau0, couple = case[:6]
    est = prev = obs[0]
    x, v, act, vel, slid = path[0], 0.0, 0.0, 0.0, 0.0
    on, dropped = 0, False
    lag = DT / (tau0 + couple * grip + DT)
    hold = mu * grip * FRICTION
    sign = flips = 0
    for t in range(STEPS):
        # controller: sees obs[t], its own x, v and touch
        est += (1.0 - smooth) * (obs[t] - est)
        vel += 0.3 * ((est - prev) / DT - vel)
        prev = est
        u = kp * (est + lead * vel - x) + kd * (vel - v)
        u = cap if u > cap else -cap if u < -cap else u
        # body
        act += lag * (u - act)
        v += act * DT
        x += v * DT
        slipping = load * abs(act) > hold
        if slipping:
            slid += DT
            if slid > 0.12:
                dropped = True
                break
        if rescue is not None:
            s = 1 if act > 0 else -1
            if s != sign and abs(act) > 0.4 * cap:
                flips += 1
                sign = s
            if slipping or flips > 9:
                kp, kd, smooth, lead, cap, grip = rescue
                rescue = None
                lag = DT / (tau0 + couple * grip + DT)
                hold = mu * grip * FRICTION
        if t >= SCORED and abs(x - path[t]) < TOL:
            on += 1
    return Result(on / (STEPS - SCORED), dropped)  # nothing counts after a drop


def mean(xs):
    return sum(xs) / len(xs)


def value(genome, cases):
    return mean([rollout(genome, c).score for c in cases])


# ---------------------------------------------------------------- lineage
def clamp(i, x):
    return max(LOW[i], min(HIGH[i], x))


def mutate(g, r):
    i = r.randrange(6)
    out = list(g)
    if KEYS[i] in ("smooth", "lead"):
        out[i] = clamp(i, g[i] + r.gauss(0, 0.2 if KEYS[i] == "smooth" else 0.06))
    else:
        out[i] = clamp(i, g[i] * math.exp(r.gauss(0, 0.5)))
    return tuple(out)


def practise(start, cases, r, rounds=PARENT_ROUNDS):
    """Hill climb on own cases, then shrink the patch. Returns settings, episodes."""
    best, top = start, value(start, cases)
    used = len(cases)
    for _ in range(rounds):
        g = mutate(best, r)
        s = value(g, cases)
        used += len(cases)
        if s > top + KEEP:
            best, top = g, s
    while True:  # small patches only: give back the cheapest change while it is idle or over the limit
        trial = []
        for i in range(6):
            if best[i] != start[i]:
                g = best[:i] + (start[i],) + best[i + 1 :]
                trial.append((value(g, cases), -i, g))
                used += len(cases)
        if not trial:
            break
        s, _, g = max(trial)
        if len(trial) <= PATCH_MAX and s <= top - KEEP:
            break
        best, top = g, s
    return best, used


def patch(g):
    return {i for i in range(6) if g[i] != ANCESTOR[i]}


# ---------------------------------------------------------------- builders: practice -> per-episode policy
class Bench:
    """Counts practice. Builders see cases only through run() and the wire features."""

    def __init__(self, cases):
        self.cases = cases  # alternating specialty 1, specialty 2
        self.used = 0

    def run(self, g, idx):
        self.used += 1
        return rollout(g, self.cases[idx % len(self.cases)]).score

    def both(self, g, n, start=0):
        """Mean score per specialty over n cases (n even)."""
        s = [self.run(g, start + i) for i in range(n)]
        return mean(s[0::2]), mean(s[1::2])


def merge(strong, weak):
    a, b = patch(strong), patch(weak)
    return tuple(strong[i] if i in a or i not in b else weak[i] for i in range(6))


def rank(p, bench, n):
    s = [mean(bench.both(g, n)) for g in p]
    return (p[0], p[1]) if s[0] >= s[1] else (p[1], p[0])


def fixed(g):
    return lambda feats: (g, None)


def build_base(p, bench):
    return fixed(rank(p, bench, 48)[0])


def build_union(p, bench):
    return fixed(merge(*rank(p, bench, 48)))


def build_dependency(p, bench):
    strong, weak = rank(p, bench, 48)
    g = list(merge(strong, weak))
    for group in GROUPS:
        if patch(strong) & set(group) and patch(weak) & set(group):
            for i in group:
                g[i] = strong[i]
    return fixed(tuple(g))


def centroid_gate(p, cases):
    """Development cases carry their specialty label; log features, scaled nearest centroid."""
    f = [[math.log(1e-3 + x) for x in c.feats] for c in cases]
    mid = [[mean([v[k] for v, c in zip(f, cases) if c.kind == s]) for k in range(3)] for s in (0, 1)]
    sd = [
        math.sqrt(1e-6 + mean([(v[k] - mid[c.kind][k]) ** 2 for v, c in zip(f, cases)])) for k in range(3)
    ]

    def gate(feats):
        z = [math.log(1e-3 + x) for x in feats]
        d = [sum(((z[k] - mid[s][k]) / sd[k]) ** 2 for k in range(3)) for s in (0, 1)]
        return p[0] if d[0] <= d[1] else p[1]

    return gate


def build_gate(p, bench):
    rank(p, bench, 48)  # same practice as the rest; the outcome is not needed
    gate = centroid_gate(p, bench.cases)
    return lambda feats: (gate(feats), None)


def solve(a, b):
    n = len(b)
    m = [row[:] + [y] for row, y in zip(a, b)]
    for i in range(n):
        k = max(range(i, n), key=lambda j: abs(m[j][i]))
        m[i], m[k] = m[k], m[i]
        for j in range(n):
            if j != i:
                q = m[j][i] / m[i][i]
                m[j] = [x - q * y for x, y in zip(m[j], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def build_selector(p, bench):
    n = 32
    rows = [[1.0] + [math.log(1e-3 + x) for x in bench.cases[i].feats] for i in range(n)]
    options, fits, means = list(p), [], []
    for k in range(3):
        if k == 2:
            options.append(merge(p[0], p[1]) if means[0] >= means[1] else merge(p[1], p[0]))
        y = [bench.run(options[k], i) for i in range(n)]
        means.append(mean(y))
        a = [
            [sum(r[i] * r[j] for r in rows) + (1.0 if i == j else 0.0) for j in range(4)] for i in range(4)
        ]
        fits.append(solve(a, [sum(r[i] * s for r, s in zip(rows, y)) for i in range(4)]))

    def pick(feats):
        z = [1.0] + [math.log(1e-3 + x) for x in feats]
        guess = [sum(w * q for w, q in zip(f, z)) for f in fits]
        return options[guess.index(max(guess))], None

    return pick


def build_residual(p, bench):
    """Better parent plus a practised share of the other's patch, one setting at a time."""
    strong, weak = rank(p, bench, 12)
    best = strong
    top = mean(bench.both(best, 12, 24))
    diff = [i for i in range(6) if weak[i] != strong[i]]
    for k in range(5):
        if not diff:
            mean(bench.both(best, 12, 24))
            continue
        i, share = diff[k % len(diff)], 1.0 if k < len(diff) else 0.5
        g = list(best)
        g[i] += share * (weak[i] - g[i])
        s = mean(bench.both(tuple(g), 12, 24))
        if s > top:
            best, top = tuple(g), s
    return fixed(best)


def build_fallback(p, bench):
    m = merge(*rank(p, bench, 48))
    gate = centroid_gate(p, bench.cases)
    return lambda feats: (m, gate(feats))


def build_checked(p, bench):
    """Merge must match each specialist on that specialist's cases; else drop the worst setting."""
    n = 16
    own = bench.both(p[0], n), bench.both(p[1], n)
    strong, weak = (p[0], p[1]) if mean(own[0]) >= mean(own[1]) else (p[1], p[0])
    want = own[0][0], own[1][1]
    g, chosen = merge(strong, weak), None
    used = 2
    while used < 6:
        got = bench.both(g, n)
        used += 1
        if got[0] >= want[0] - 0.05 and got[1] >= want[1] - 0.05:
            chosen = g
            break
        loose = [i for i in range(6) if g[i] != strong[i]]
        if not loose:
            break
        # give back the borrowed setting that moved furthest, in units of its range
        i = max(loose, key=lambda i: abs(g[i] - strong[i]) / (HIGH[i] - LOW[i]))
        g = g[:i] + (strong[i],) + g[i + 1 :]
    while used < 6:
        bench.both(strong, n)
        used += 1
    return fixed(chosen or strong)


def build_veto(p, bench):
    n = 32
    own = bench.both(p[0], n), bench.both(p[1], n)
    first = mean(own[0]) >= mean(own[1])
    strong, weak = (p[0], p[1]) if first else (p[1], p[0])
    ref = own[0] if first else own[1]
    m = merge(strong, weak)
    got = bench.both(m, n)
    ok = got[0] >= ref[0] - 0.02 and got[1] >= ref[1] - 0.02
    return fixed(m if ok else strong)


BUILDERS = {
    "base": build_base,
    "A": build_union,
    "B": build_dependency,
    "C": build_gate,
    "D": build_selector,
    "E": build_residual,
    "F": build_fallback,
    "G": build_checked,
    "H": build_veto,
}


# ---------------------------------------------------------------- one seed block
def streams(regime, seed, k):
    """Separate named streams, so no draw depends on another part's consumption."""
    return {n: random.Random(f"{seed}/{k}/{n}") for n in ("body", "own0", "own1", "climb0", "climb1", "dev", "test")}


@lru_cache(maxsize=None)
def raise_parents(regime, seed, k):
    """Pure function of its arguments, cached only for speed. Drawn before any arm acts."""
    s = streams(regime, seed, k)
    body, _ = draw_body(regime, s["body"])
    parents, inherited = [], 0
    for kind in (0, 1):
        cases = [draw_case(kind, body, None, 0.0, s[f"own{kind}"]) for _ in range(PARENT_CASES)]
        g, used = practise(ANCESTOR, cases, s[f"climb{kind}"])
        parents.append(g)
        inherited += used
    return tuple(parents), inherited


@lru_cache(maxsize=LINEAGES)
def lineage(regime, seed, k):
    """Also pure; the cache only lets a matched pair share one drawing. Nothing mutates the result."""
    s = streams(regime, seed, k)
    body, shift = draw_body(regime, s["body"])
    dev = [draw_case(i % 2, body, None, 0.0, s["dev"]) for i in range(48)]
    test = [
        draw_case(kind, body, shift, (i + 1) / TESTS, s["test"]) for i in range(TESTS) for kind in (0, 1, 2)
    ]
    return (*raise_parents(regime, seed, k), tuple(dev), tuple(test), body, shift)


def exam(policy, test):
    """Knows nothing about how the policy was made."""
    by = ([], [], [])
    drops = 0
    for case in test:
        g, rescue = policy(case.feats)
        r = rollout(g, case, rescue)
        by[case.kind].append(r.score)
        drops += r.dropped
    return [mean(b) for b in by], drops


def evaluate(method, regime, seed):
    build = BUILDERS[method]
    parts, drops, episodes, practice, inherited, clean = [], 0, 0, 0, 0, 0
    for k in range(LINEAGES):
        parents, used, dev, test, _, _ = lineage(regime, seed, k)
        bench = Bench(dev)
        policy = build(parents, bench)
        if bench.used != PRACTICE:
            raise ValueError(f"unequal practice: {bench.used}")
        by, d = exam(policy, test)
        parts.append(by)
        drops += d
        episodes += len(test)
        practice += bench.used
        inherited += used
        clean += not (patch(parents[0]) & patch(parents[1]))
    fast, heavy, both = (mean([p[i] for p in parts]) for i in range(3))
    return {
        "score": round((fast + heavy + both) / 3, 9),
        "metrics": {
            "fast": round(fast, 6),
            "heavy": round(heavy, 6),
            "composition": round(both, 6),
            "worst_specialty": round(mean([min(p[0], p[1]) for p in parts]), 6),
            "drops": drops,
            "episodes": episodes,
            "practice": practice,
            "inherited": inherited,
            "clean_merges": clean,
        },
    }
