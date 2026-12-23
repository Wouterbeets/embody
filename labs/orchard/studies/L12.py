"""L12: small learned predictors against a tuned phase-aware linear rule, in a synthetic sway plant.

Synthetic evidence only. Arm E is a shared-latent auxiliary forecast, not a JEPA replication.
The world (draw, World, rollout) never receives a method name. evaluate() maps the name to a policy builder.
Each call trains from scratch on episodes seeded by the block, then scores unseen episodes.
"""

import math
import random
from functools import lru_cache

T = 100  # ticks per episode
DT = 0.1
CONTINUE, BRACE, STEP, STOP = range(4)
LOCK = (1, 3, 3, 8)  # ticks an intervention lasts
PROGRESS = (1.0, 0.45, 0.35, 0.0)  # progress per tick while it lasts
AUTHORITY = (1.0, 1.9, 1.2, 3.2)  # multiplies the autopilot's control limit
TRANSMIT = (1.0, 0.35, 1.0, 0.25)  # share of a bump that gets through a stiffened stance
KICK = 1.0  # size of a bump, velocity
WINDOW = 8  # ticks over which logged outcomes are labelled
AHEAD = 3  # least ticks ahead for state forecasts
BUDGET = 1200  # simulated training episodes, equal for every arm
TESTS = 200  # unseen scored episodes per block
HIDDEN = 10
POP, ROUNDS, ELITE = 12, 5, 4  # tuner
EPOCHS = 5
MEMBER_EPOCHS = 2

AGREE = 0.9  # cue reliability in training
TRAIN = {"load": (0.0, 1.0), "agree": AGREE}
WORLDS = {
    "seen perturbations": TRAIN,
    "held-out load": {"load": (1.3, 1.8), "agree": AGREE},
    "spurious background": {"load": (0.0, 1.0), "agree": 0.5},
}


# ---------------------------------------------------------------- world


def draw(key, world):
    """All exogenous events of one episode, fixed before any action."""
    r = random.Random(key)
    rough = r.random() < 0.5
    rate = 0.13 if rough else 0.03
    bumps = [r.random() < rate for _ in range(T)]
    due = [any(bumps[t : t + 3]) for t in range(T)]
    return {
        "load": r.uniform(*world["load"]),
        "rough": rough,
        # No effect on the plant: a scene cue that agrees with "bump within 3 ticks" at a set rate.
        "background": [float(d == (r.random() < world["agree"])) for d in due],
        "phase": r.random(),
        "pace": r.uniform(0.08, 0.12),
        "push": [r.gauss(0, KICK) if b else r.gauss(0, 0.03) for b in bumps],
        "noise": [[r.gauss(0, 1) for _ in range(5)] for _ in range(T)],
    }


class World:
    def __init__(self, ep):
        self.ep = ep
        self.t = 0
        self.x = self.v = 0.0
        self.phase = ep["phase"]
        self.vib = 0.5
        self.fallen = False
        self.progress = 0.0
        self.stumbles = 0
        self.count = [0, 0, 0, 0]

    def observe(self):
        """Canonical features: mirrored so that the estimated lean is always positive."""
        n = self.ep["noise"][self.t]
        x = self.x + 0.04 * n[0]
        v = self.v + 0.10 * n[1]
        s = 1.0 if x + 0.45 * v >= 0 else -1.0
        angle = 2 * math.pi * (self.phase + 0.03 * n[2])
        return (
            s * x,
            s * v,
            s * math.sin(angle),  # > 0 when the foot on the leaning side is free
            s * math.cos(angle),
            self.ep["load"] + 0.15 * n[3],
            self.vib,
            self.ep["background"][self.t],
        ), s

    def act(self, action, s):
        ep = self.ep
        self.count[action] += 1
        if action == STEP:
            free = s * math.sin(2 * math.pi * self.phase)
            if free > 0:
                self.x -= s * 0.55 * free
                self.v *= 1 - 0.6 * free
            else:
                self.v += s * 0.5
                self.stumbles += 1
        gravity = 4.0 * (1 + 0.25 * ep["load"])
        limit = 1.7 * AUTHORITY[action] / (1 + 0.35 * ep["load"])
        for _ in range(LOCK[action]):
            t = self.t
            u = max(-limit, min(limit, 9.0 * self.x + 4.0 * self.v))
            sway = 0.35 * math.sin(2 * math.pi * self.phase)
            self.v += DT * (gravity * self.x - u + sway) + ep["push"][t] * TRANSMIT[action]
            self.x += DT * self.v
            self.phase += ep["pace"]
            self.vib += 0.15 * (ep["rough"] + 0.8 * ep["noise"][t][4] - self.vib)
            self.progress += PROGRESS[action]
            self.t = t + 1
            if abs(self.x) > 1:
                self.fallen = True
                return
            if self.t >= T:
                return


def rollout(ep, policy, log=None):
    w = World(ep)
    while w.t < T and not w.fallen:
        obs, s = w.observe()
        a = policy(obs)
        if log is not None:
            log.append((w.t, obs, s, a, w.x, w.v, w.progress))
        w.act(a, s)
    return w


def utility(w):
    return 0.0 if w.fallen else w.progress / T


# ---------------------------------------------------------------- shared tuner


def tune(build, start, width, seed, first, episodes):
    """Cross-entropy search on the closed-loop training score. Same algorithm for every arm."""
    each = episodes // (POP * ROUNDS)
    r = random.Random(f"{seed}/search")
    mean, sd = list(start), list(width)
    index = first
    for _ in range(ROUNDS):
        eps = [draw(f"{seed}/train/{index + i}", TRAIN) for i in range(each)]
        index += each
        cands = [mean] + [[r.gauss(m, d) for m, d in zip(mean, sd)] for _ in range(POP - 1)]
        scored = []
        for i, c in enumerate(cands):
            p = build(c)
            scored.append((-sum(utility(rollout(e, p)) for e in eps), i))
        elite = [cands[i] for _, i in sorted(scored)[:ELITE]]
        for k in range(len(mean)):
            col = [c[k] for c in elite]
            m = sum(col) / ELITE
            spread = math.sqrt(sum((c - m) ** 2 for c in col) / ELITE)
            mean[k] = 0.3 * mean[k] + 0.7 * m
            sd[k] = 0.4 * sd[k] + 0.6 * spread
    return mean


# ---------------------------------------------------------------- the rule


def ladder(index, p):
    """Phase-aware thresholds on a danger index. Used by the rule and by the risk arms."""
    free_min, t_step, t_brace, t_stop_free, t_stop_busy = p

    def policy(obs):
        z = index(obs)
        if obs[2] > free_min:
            if z > t_stop_free:
                return STOP
            if z > t_step:
                return STEP
        elif z > t_stop_busy:
            return STOP
        return BRACE if z > t_brace else CONTINUE

    return policy


def rule(p):
    a, b, c, d = p[:4]
    return ladder(lambda o: o[0] + a * o[1] + b * o[4] + c * o[5] + d * o[6], p[4:])


RULE_START = [0.4, 0.0, 0.0, 0.12, 0.3, 0.4, 0.2, 0.9, 0.5]
RULE_WIDTH = [0.12, 0.08, 0.08, 0.1, 0.2, 0.12, 0.1, 0.25, 0.15]


def fit_rule(seed, first=0, episodes=BUDGET):
    return tune(rule, RULE_START, RULE_WIDTH, seed, first, episodes)


# ---------------------------------------------------------------- learners


def scale(o):
    return (3 * o[0] - 0.6, 1.5 * o[1] - 0.3, o[2], o[3], 2 * o[4] - 1, 2 * o[5] - 1, 2 * o[6] - 1, 1.0)


def gather(seed, episodes):
    """Exploratory log shared by all learners: an untuned rule with 35% random actions."""
    base = rule(RULE_START)
    rows = []
    for i in range(episodes):
        r = random.Random(f"{seed}/explore/{i}")

        def policy(obs):
            return r.randrange(4) if r.random() < 0.35 else base(obs)

        log = []
        w = rollout(draw(f"{seed}/train/{i}", TRAIN), policy, log)
        times = [e[0] for e in log] + [w.t]
        for k, (t, obs, s, a, _, _, done) in enumerate(log):
            j = k + 1
            while j < len(log) and times[j] < t + WINDOW:
                j += 1
            if j == len(log) and not w.fallen and w.t < t + WINDOW:
                continue  # window cut off by the end of the episode
            fell = float(j == len(log) and w.fallen)
            gain = ((log[j][6] if j < len(log) else w.progress) - done) / WINDOW
            m = k + 1
            while m < len(log) and times[m] < t + AHEAD:
                m += 1
            if m < len(log):
                fx, fv = s * log[m][4], s * log[m][5]
            else:
                fx, fv = max(-1.2, min(1.2, s * w.x)), max(-3.0, min(3.0, s * w.v))
            rows.append((scale(obs), a, fell, gain, fx, fv))
    return rows


def sigmoid(z):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


class Net:
    """One tanh layer (or none). Outputs listed in `logit` use the logistic loss, others squared loss."""

    def __init__(self, seed, inputs, hidden, outputs, logit):
        r = random.Random(f"{seed}/init")
        self.w = [[r.gauss(0, 0.4) for _ in range(inputs)] for _ in range(hidden)]
        self.o = [[0.0] * ((hidden or inputs - 1) + 1) for _ in range(outputs)]
        self.logit = set(logit)
        self.updates = 0

    def latent(self, x):
        if not self.w:
            return list(x)
        h = [math.tanh(sum([a * b for a, b in zip(row, x)])) for row in self.w]
        h.append(1.0)
        return h

    def out(self, h, k):
        return sum([a * b for a, b in zip(self.o[k], h)])

    def step(self, x, targets, lr):
        h = self.latent(x)
        back = [0.0] * len(self.w)
        for k, y, weight in targets:
            row = self.o[k]
            z = sum([a * b for a, b in zip(row, h)])
            g = weight * ((sigmoid(z) if k in self.logit else z) - y)
            if self.w:
                back = [b + g * c for b, c in zip(back, row)]
            g *= lr
            self.o[k] = [a - g * b for a, b in zip(row, h)]
            self.updates += len(row)
        for i, b in enumerate(back):
            g = lr * b * (1 - h[i] * h[i])
            self.w[i] = [a - g * c for a, c in zip(self.w[i], x)]
            self.updates += len(x)


def train(net, seed, data, epochs):
    """data: list of (x, targets). Fixed step decay, no evaluation labels."""
    r = random.Random(f"{seed}/order")
    order = list(range(len(data)))
    total, n = epochs * len(data), 0
    for _ in range(epochs):
        r.shuffle(order)
        for i in order:
            net.step(data[i][0], data[i][1], 0.05 * (1 - 0.9 * n / total))
            n += 1
    return net


def risk_arm(seed, rows, hidden):
    net = Net(seed, 8, hidden, 1, [0])
    train(net, seed, [(x, [(0, fell, 1.0)]) for x, _, fell, _, _, _ in rows], EPOCHS)

    # Express the risk in the units of the rule's starting index over the log, so that the
    # threshold search starts at the same operating point and width as the rule's.
    level = [net.out(net.latent(r[0]), 0) for r in rows]
    a, b = RULE_START[0], RULE_START[1]
    index = [(r[0][0] + 0.6) / 3 + a * (r[0][1] + 0.3) / 1.5 + b * (r[0][4] + 1) / 2 for r in rows]
    n = len(rows)
    m0, m1 = sum(level) / n, sum(index) / n
    s0 = math.sqrt(sum((z - m0) ** 2 for z in level) / n)
    s1 = math.sqrt(sum((z - m1) ** 2 for z in index) / n)

    def build(p):
        return ladder(lambda o: m1 + s1 * (net.out(net.latent(scale(o)), 0) - m0) / s0, p)

    p = tune(build, RULE_START[4:], RULE_WIDTH[4:], seed, BUDGET // 2, BUDGET // 2)
    return build(p), net.updates, None


def outcome_net(seed, rows, epochs, forecast, hidden=HIDDEN):
    """Outputs per action: fall logit, progress. With forecast, also future lean and velocity."""
    width = 4 if forecast else 2
    net = Net(seed, 8, hidden, 4 * width, [a * width for a in range(4)])
    data = []
    for x, a, fell, gain, fx, fv in rows:
        k = a * width
        target = [(k, fell, 1.0), (k + 1, gain, 1.0)]
        if forecast:
            target += [(k + 2, fx, 0.5), (k + 3, fv, 0.25)]
        data.append((x, target))
    return train(net, seed, data, epochs)


VALUE_START = [3.0, 0.0, 0.0, 0.0]
VALUE_WIDTH = [1.2, 0.1, 0.1, 0.15]


def values(net, width, p, obs):
    h = net.latent(scale(obs))
    return [
        net.out(h, a * width + 1) - p[0] * sigmoid(net.out(h, a * width)) + (p[a] if a else 0.0)
        for a in range(4)
    ]


def best(q):
    return max(range(4), key=lambda a: (q[a], -a))


@lru_cache(maxsize=40)  # memo of a pure function: arm F reuses arm D's fitted model
def fit_outcomes(seed, shuffled=False, forecast=False):
    rows = gather(seed, BUDGET // 2)
    if shuffled:
        acts = [r[1] for r in rows]
        random.Random(f"{seed}/shuffle").shuffle(acts)
        rows = [(r[0], a) + r[2:] for r, a in zip(rows, acts)]
    net = outcome_net(seed, rows, EPOCHS, forecast)
    width = 4 if forecast else 2

    def build(p):
        return lambda obs: best(values(net, width, p, obs))

    return net, tune(build, VALUE_START, VALUE_WIDTH, seed, BUDGET // 2, BUDGET // 2)


DYN_START = [4.0, 0.05, -0.05, -0.08, -0.3]
DYN_WIDTH = [2.0, 0.05, 0.05, 0.05, 0.15]


def solve(a, b):
    n = len(b)
    m = [row[:] + [y] for row, y in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(i + 1, n):
            f = m[k][i] / m[i][i]
            m[k] = [u - f * v for u, v in zip(m[k], m[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def dynamics_arm(seed, rows):
    linear = []
    for a in range(4):
        part = [r for r in rows if r[1] == a]
        gram = [
            [sum(r[0][i] * r[0][j] for r in part) + (1.0 if i == j else 0.0) for j in range(8)]
            for i in range(8)
        ]
        linear.append([solve(gram, [sum(r[0][i] * r[y] for r in part) for i in range(8)]) for y in (4, 5)])

    def dot(u, v):
        return sum([a * b for a, b in zip(u, v)])

    net = Net(seed, 8, HIDDEN, 8, [])
    data = [
        (x, [(2 * a, fx - dot(linear[a][0], x), 1.0), (2 * a + 1, fv - dot(linear[a][1], x), 0.5)])
        for x, a, _, _, fx, fv in rows
    ]
    train(net, seed, data, EPOCHS)

    def build(p):
        def policy(obs):
            x = scale(obs)
            h = net.latent(x)
            q = []
            for a in range(4):
                fx = dot(linear[a][0], x) + net.out(h, 2 * a)
                fv = dot(linear[a][1], x) + net.out(h, 2 * a + 1)
                over = max(0.0, abs(fx + 0.45 * fv) - p[1])
                q.append((p[a + 1] if a else 0.0) - p[0] * over)
            return best(q)

        return policy

    start, width = DYN_START, DYN_WIDTH
    p = tune(build, start, width, seed, BUDGET // 2, BUDGET // 2)
    return build(p), net.updates, None


def ensemble_arm(seed, rows):
    """Three members on two thirds of the log each, same total updates as arm D within 20%. Defers to a rule tuned with half of the tuning episodes."""
    nets = [
        outcome_net(f"{seed}/m{i}", [r for j, r in enumerate(rows) if j % 3 != i], MEMBER_EPOCHS, False)
        for i in range(3)
    ]
    quarter = BUDGET // 4
    fallback = rule(fit_rule(seed, BUDGET // 2, quarter))
    stats = [0, 0]

    def build(p):
        def policy(obs):
            qs = [values(n, 2, p, obs) for n in nets]
            a = best([sum(c) / 3 for c in zip(*qs)])
            f = fallback(obs)
            stats[1] += 1
            if a != f:
                edge = [q[a] - q[f] for q in qs]
                m = sum(edge) / 3
                if m <= p[4] * math.sqrt(sum((e - m) ** 2 for e in edge) / 3):
                    stats[0] += 1
                    return f
            return a

        return policy

    p = tune(
        build, VALUE_START + [1.0], VALUE_WIDTH + [0.7], seed, BUDGET // 2 + quarter, BUDGET - BUDGET // 2 - quarter
    )
    stats[:] = [0, 0]
    return build(p), sum(n.updates for n in nets), stats


# ---------------------------------------------------------------- methods


def learn(method, seed):
    """Returns (policy, weight updates, [abstentions, decisions] or None)."""
    if method == "base":
        return rule(fit_rule(seed)), 0, None
    if method in "DEFG":
        forecast = method == "E"
        net, p = fit_outcomes(seed, method == "G", forecast)
        width = 4 if forecast else 2
        if method == "F":

            def swapped(obs):
                q = values(net, width, p, obs)
                return best([q[CONTINUE], q[STEP], q[BRACE], q[STOP]])

            return swapped, net.updates, None
        return (lambda obs: best(values(net, width, p, obs))), net.updates, None
    rows = gather(seed, BUDGET // 2)
    if method in "AB":
        return risk_arm(seed, rows, HIDDEN if method == "B" else 0)
    return dynamics_arm(seed, rows) if method == "C" else ensemble_arm(seed, rows)


def test(policy, world, seed, episodes=TESTS):
    return [rollout(draw(f"{seed}/test/{i}", world), policy) for i in range(episodes)]


@lru_cache(maxsize=None)  # memo of a pure function: the baseline is requested eight times per block
def _evaluate(method, regime, seed):
    policy, updates, stats = learn(method, seed)
    ws = test(policy, WORLDS[regime], seed)
    n = len(ws)
    return (
        sum(map(utility, ws)) / n,
        {
            "episodes": n,
            "falls": sum(w.fallen for w in ws),
            "stumbles": sum(w.stumbles for w in ws),
            "braces": sum(w.count[BRACE] for w in ws),
            "steps": sum(w.count[STEP] for w in ws),
            "stops": sum(w.count[STOP] for w in ws),
            "deferred": stats[0] if stats else 0,
            "train_episodes": BUDGET,
            "weight_updates": updates,
        },
    )


def evaluate(method, regime, seed):
    score, metrics = _evaluate(method, regime, seed)
    return {"score": score, "metrics": dict(metrics)}
