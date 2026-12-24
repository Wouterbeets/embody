"""L14: does the order of lessons change the architecture a constructive learner finds?
Every arm gets the same lessons, exploration draws, sensors, steps and transfer test. A method name is
turned into an ORDER in `make_order`/`self_select` and is seen nowhere else. A synthetic proxy for
developmental order, not evidence about a robot.

World:   seven skills, each a random composition of sensor channels (see `World`).
Learner: a bounded shared library of binary units plus one sparse linear readout per skill.
"""

import random
from operator import mul

SKILLS = ("sight", "touch", "balance", "recovery", "reach", "grasp", "lift")
SENSES, TASK = SKILLS[:3], SKILLS[4:]
GOAL = "goal"
OPS = {
    "mul": lambda a, b: a * b,
    "max": lambda a, b: a if a > b else b,
    "min": lambda a, b: a if a < b else b,
    "gap": lambda a, b: abs(a - b),
}
OPNAMES = tuple(OPS)
COLUMN = {  # the same four, on whole columns
    "mul": lambda a, b: list(map(mul, a, b)),
    "max": lambda a, b: [u if u > v else v for u, v in zip(a, b)],
    "min": lambda a, b: [u if u < v else v for u, v in zip(a, b)],
    "gap": lambda a, b: [abs(u - v) for u, v in zip(a, b)],
}
CHANNELS = 16  # 0-3 sight, 4-7 touch, 8-11 balance, 12-15 the late sensor (reads 0 until it exists)
LESSONS, GOAL_LESSONS, BATCH = 12, 5, 24
LIVES, TESTS = 8, 60
CONFIG = {
    "share": 0.6,  # chance that an operand of a composite skill is a sensory part
    "capacity": 12,  # constructed units in the shared library
    "search": 80,  # new units tried per lesson
    "active": 5,  # inputs per readout
    "buffer": 3,  # lessons of one skill remembered for its own next practice
    "accept": 0.15,  # share of residual variance a new input must explain
    "label_noise": 0.05,
    "sensor_noise": 0.25,  # late-sensor regime only, on the noisy modality
    "tolerance": 0.25,
    "private": False,  # ablation: one library per skill
    "explore_draw": 0,  # noise floor: another exploration stream, same order
    "order_draw": 0,  # noise floor: another draw of the same ordering policy
    "rehearse": 0,  # sensitivity: extra passes over stored lessons at the end of life
}


def rng(*key):
    return random.Random("/".join(map(str, key)))  # str seeding is stable across processes


# ---------------------------------------------------------------- world: knows nothing about arms


class World:
    def __init__(self, regime, key, cfg):
        r = rng(key, "world")
        self.key, self.cfg, self.regime = key, cfg, regime
        self.parts, self.recipe = {}, {}
        for m, sense in enumerate(SENSES):
            a, b = r.sample(range(4 * m, 4 * m + 4), 2)
            self.recipe[sense] = (r.choice(OPNAMES), a, b)
        for skill in SKILLS[3:]:
            first = r.choice(SENSES) if r.random() < cfg["share"] else r.randrange(12)
            while True:
                second = r.choice(SENSES) if r.random() < cfg["share"] else r.randrange(12)
                if second != first:
                    break
            self.recipe[skill] = (r.choice(OPNAMES), first, second)
        self.recipe[GOAL] = (r.choice(OPNAMES), *r.sample(SKILLS, 2))
        self.noisy = r.randrange(3)
        total = LESSONS * len(SKILLS)
        self.arrival = total // 2 if regime == "late sensor addition" else None

    def truth(self, skill, x):
        op, a, b = self.recipe[skill]
        a = x[a] if isinstance(a, int) else self.truth(a, x)
        b = x[b] if isinstance(b, int) else self.truth(b, x)
        return OPS[op](a, b)

    def sense(self, x, noise, step):
        """What the learner receives: raw channels, plus the late sensor once it exists."""
        out = list(x) + [0.0] * 4
        if self.arrival is not None:
            lo = 4 * self.noisy
            for i in range(4):
                out[lo + i] += noise[i] * self.cfg["sensor_noise"]
                if step >= self.arrival:
                    out[12 + i] = x[lo + i]
        return out

    def lesson(self, skill, k, step):
        r = rng(self.key, "lesson", skill, k)
        xs, ys = [], []
        for _ in range(BATCH):
            x = [r.uniform(-1, 1) for _ in range(12)]
            noise = [r.gauss(0, 1) for _ in range(4)]
            label = r.gauss(0, 1) * self.cfg["label_noise"]
            xs.append(self.sense(x, noise, step))
            ys.append(self.truth(skill, x) + label)
        return xs, ys

    def exam(self):
        """Transfer inputs: every channel is larger than typical in practice."""
        r = rng(self.key, "exam")
        cases = []
        for _ in range(TESTS):
            x = [r.choice((-1, 1)) * r.uniform(0.4, 1.2) for _ in range(12)]
            cases.append((x, self.sense(x, [r.gauss(0, 1) for _ in range(4)], 10**9)))
        return cases


# ---------------------------------------------------------------- learner: sees sensors and labels only


def solve(a, b):
    n = len(b)
    m = [row[:] + [v] for row, v in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(i + 1, n):
            f = m[k][i] / m[i][i]
            if f:
                for j in range(i, n + 1):
                    m[k][j] -= f * m[i][j]
    out = [0.0] * n
    for i in reversed(range(n)):
        out[i] = (m[i][n] - sum(m[i][j] * out[j] for j in range(i + 1, n))) / m[i][i]
    return out


def ridge(cols, y):
    cols = [[1.0] * len(y)] + cols
    n = len(cols)
    a = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i, n):
            a[i][j] = a[j][i] = sum(map(mul, cols[i], cols[j]))
        a[i][i] += 1e-3 * len(y)
    return solve(a, [sum(map(mul, c, y)) for c in cols])


def spread(v):
    m = sum(v) / len(v)
    return [u - m for u in v]


def variation(col):
    return sum(map(mul, col, col)) - sum(col) ** 2 / len(col)


def explained(col, power, res, res_power):
    """Squared correlation with the residual, which is already centred."""
    if power < 1e-6 * len(col) or res_power < 1e-12:
        return 0.0
    dot = sum(map(mul, col, res))
    return dot * dot / (power * res_power)


class Learner:
    def __init__(self, key, cfg, library=None):
        self.key, self.cfg = key, cfg
        self.units = dict(library or {})  # id -> (op, node, node); ids grow, parents precede children
        self.locked = set(self.units)  # only the oracle has locked units
        self.next = max(self.units, default=CHANNELS - 1) + 1
        self.heads = {}  # skill -> [nodes, weights]
        self.worth = {}  # (skill, node) -> variance the node carries in that readout
        self.memory = {}  # skill -> recent lessons
        self.steps = self.evicted = 0

    def columns(self, xs, nodes):
        """Values of the wanted nodes on a batch, computing parents as needed."""
        cols = {}

        def value(n):
            if n not in cols:
                if n < CHANNELS:
                    cols[n] = [x[n] for x in xs]
                else:
                    op, a, b = self.units[n]
                    cols[n] = COLUMN[op](value(a), value(b))
            return cols[n]

        for n in nodes:
            value(n)
        return cols

    def predict(self, skill, xs):
        nodes, w = self.heads.get(skill, ([], [0.0]))
        cols = self.columns(xs, nodes)
        out = [w[0]] * len(xs)
        for n, v in zip(nodes, w[1:]):
            out = [o + v * c for o, c in zip(out, cols[n])]
        return out

    def fit(self, skill, nodes, cols, y):
        w = ridge([cols[n] for n in nodes], y)
        self.heads[skill] = [list(nodes), w]
        for key in [k for k in self.worth if k[0] == skill]:
            del self.worth[key]
        for n, v in zip(nodes, w[1:]):
            c = spread(cols[n])
            self.worth[skill, n] = v * v * sum(u * u for u in c) / len(c)
        pred = [w[0]] * len(y)
        for n, v in zip(nodes, w[1:]):
            pred = [p + v * c for p, c in zip(pred, cols[n])]
        return spread([a - b for a, b in zip(y, pred)])

    def sweep(self):
        """Forget units that no readout uses, directly or through a descendant."""
        keep, todo = set(self.locked), [n for nodes, _ in self.heads.values() for n in nodes]
        while todo:
            n = todo.pop()
            if n >= CHANNELS and n not in keep:
                keep.add(n)
                todo += self.units[n][1:]
        self.units = {n: u for n, u in self.units.items() if n in keep}

    def room(self, gain, needed):
        """Make room for a unit worth `gain`; may overwrite a less valuable one of any skill."""
        if len(self.units) - len(self.locked) < self.cfg["capacity"]:
            return True
        parents = {p for u in self.units.values() for p in u[1:]} | set(needed) | self.locked
        value = {n: 0.0 for n in self.units if n not in parents}
        for (_, n), w in self.worth.items():
            if n in value:
                value[n] += w
        if not value:
            return False
        n = min(value, key=lambda k: (value[k], k))
        if value[n] >= gain:
            return False
        for skill, (nodes, w) in self.heads.items():
            if n in nodes:
                i = nodes.index(n)
                del nodes[i], w[i + 1]
                self.worth.pop((skill, n), None)
        del self.units[n]
        self.evicted += 1
        return True

    def practise(self, skill, k, xs, ys):
        self.steps += 1
        self.memory[skill] = (self.memory.get(skill, []) + [(xs, ys)])[-self.cfg["buffer"] :]
        r = rng(self.key, "explore", skill, k, self.cfg["explore_draw"])
        return self.study(skill, r)

    def study(self, skill, r):
        xs = [x for b in self.memory[skill] for x in b[0]]
        y = [v for b in self.memory[skill] for v in b[1]]
        nodes = list(self.heads.get(skill, ([], []))[0])
        pool = list(range(CHANNELS)) + list(self.units)
        cols = self.columns(xs, pool)
        res = self.fit(skill, nodes, cols, y)
        live = [n for n in pool if max(cols[n]) - min(cols[n]) > 1e-9]
        trial = {}
        for _ in range(self.cfg["search"]):
            a, b = sorted(r.sample(live, 2))
            unit = (r.choice(OPNAMES), a, b)
            if unit not in trial and unit not in self.units.values():
                trial[unit] = COLUMN[unit[0]](cols[a], cols[b])
        size = {n: variation(cols[n]) for n in live}
        size.update((u, variation(c)) for u, c in trial.items())
        for _ in range(2):  # at most two new inputs per lesson
            power = sum(v * v for v in res)
            scored = [(explained(cols[n], size[n], res, power), 1, n) for n in live if n not in nodes]
            scored += [(explained(c, size[u], res, power), 0, u) for u, c in trial.items()]
            gain, old, pick = max(scored, key=lambda t: (t[0], t[1], str(t[2])))
            if gain < self.cfg["accept"]:
                break
            if not old:
                if not self.room(gain * power / len(y), [*nodes, *pick[1:]]):
                    break
                n, self.next = self.next, self.next + 1
                self.units[n], cols[n], size[n] = pick, trial.pop(pick), size[pick]
                live.append(n)
                pick = n
                exists = lambda v: v < CHANNELS or v in self.units  # one may have been overwritten
                live = [v for v in live if exists(v)]
                trial = {u: c for u, c in trial.items() if exists(u[1]) and exists(u[2])}
            nodes = nodes + [pick]
            res = self.fit(skill, nodes, cols, y)
            if len(nodes) > self.cfg["active"]:
                nodes.remove(min(nodes, key=lambda n: (self.worth[skill, n], n)))
                res = self.fit(skill, nodes, cols, y)
        self.sweep()


class PrivateLearner:
    """No-signal ablation: skills cannot share or overwrite anything, so order cannot matter."""

    def __init__(self, key, cfg):
        self.own = {s: Learner(key, cfg) for s in SKILLS + (GOAL,)}

    def practise(self, skill, k, xs, ys):
        self.own[skill].practise(skill, k, xs, ys)

    def study(self, skill, r):
        self.own[skill].study(skill, r)

    def predict(self, skill, xs):
        return self.own[skill].predict(skill, xs)


# ---------------------------------------------------------------- policies: the only use of `method`


def interleave(skills, r):
    order = []
    for _ in range(LESSONS):
        order += r.sample(skills, len(skills))
    return order


def make_order(method, key):
    r = rng(key, "order")
    first = {"A": ("sight",), "B": TASK, "C": ("touch",), "D": ("balance",), "E": ("recovery",)}
    if method == "base":
        return interleave(SKILLS, r)
    if method in first:
        head = first[method]
        return interleave(head, r) + interleave([s for s in SKILLS if s not in head], r)
    if method == "F":
        blocks = r.sample(SKILLS, len(SKILLS))
    elif method == "H":
        blocks = ("lift", "grasp", "reach", "recovery", "balance", "touch", "sight")
    else:
        raise ValueError(method)
    return [s for s in blocks for _ in range(LESSONS)]


def self_select(key):
    """Practise what is improving or getting worse fastest, by the learner's own pre-lesson error."""
    first = rng(key, "order").sample(SKILLS, len(SKILLS))
    left, errors = dict.fromkeys(SKILLS, LESSONS), {s: [] for s in SKILLS}

    def pick(skill_error):
        if skill_error:
            errors[skill_error[0]].append(skill_error[1])
        options = [s for s in first if left[s]]
        for s in options:
            if len(errors[s]) < 2:
                left[s] -= 1
                return s
        s = max(options, key=lambda s: abs(errors[s][-1] - errors[s][-2]))
        left[s] -= 1
        return s

    return pick


def scheduler(method, key, draw=0):
    key = f"{key}/{draw}"
    if method == "G":
        return self_select(key)
    order = iter(make_order(method, key))
    return lambda _: next(order)


# ---------------------------------------------------------------- one life and its exam


def live(pick, world, learner):
    seen, last = dict.fromkeys(SKILLS, 0), None
    for step in range(LESSONS * len(SKILLS)):
        skill = pick(last)
        xs, ys = world.lesson(skill, seen[skill], step)
        guess = learner.predict(skill, xs)
        last = (skill, sum((a - b) ** 2 for a, b in zip(guess, ys)) / len(ys))
        learner.practise(skill, seen[skill], xs, ys)
        seen[skill] += 1
    assert set(seen.values()) == {LESSONS}
    if world.regime == "new goal after practice":
        for k in range(GOAL_LESSONS):
            learner.practise(GOAL, k, *world.lesson(GOAL, k, 10**9))
    for i in range(world.cfg["rehearse"]):
        for skill in SKILLS:
            learner.study(skill, rng(world.key, "rehearse", skill, i))
    return learner


def grade(world, learner):
    cases = world.exam()
    xs = [c[1] for c in cases]
    goal = world.regime == "new goal after practice"
    ok = {}
    for skill in SKILLS + ((GOAL,) if goal else ()):
        truth = [world.truth(skill, c[0]) for c in cases]
        ok[skill] = [abs(p - t) <= world.cfg["tolerance"] for p, t in zip(learner.predict(skill, xs), truth)]
    done = ok[GOAL] if goal else [all(v) for v in zip(*(ok[s] for s in TASK))]
    rate = {s: sum(v) / len(v) for s, v in ok.items()}
    return sum(done) / len(done), rate


def anatomy(learner):
    """Architecture: canonical unit names, users per unit (through descendants), depth."""
    units = learner.units

    def name(n):
        if n < CHANNELS:
            return str(n)
        op, a, b = units[n]
        return f"{op}({','.join(sorted((name(a), name(b))))})"

    def depth(n):
        return 0 if n < CHANNELS else 1 + max(depth(units[n][1]), depth(units[n][2]))

    users = {n: set() for n in units}
    for skill, (nodes, _) in learner.heads.items():
        todo = list(nodes)
        while todo:
            n = todo.pop()
            if n >= CHANNELS:
                users[n].add(skill)
                todo += units[n][1:]
    return {name(n): (len(users[n]), depth(n)) for n in units}


def world_parts(world):
    """Canonical names of the true sensory parts (clean copies count when the late sensor exists)."""
    found = []
    for m, s in enumerate(SENSES):
        op, a, b = world.recipe[s]
        names = {f"{op}({','.join(sorted((str(a), str(b))))})"}
        if world.arrival is not None and m == world.noisy:
            names.add(f"{op}({','.join(sorted((str(a % 4 + 12), str(b % 4 + 12))))})")
        found.append(names)
    return found


def grow(method, regime, seed, life, cfg):
    key = f"{seed}/{regime}/{life}"
    world = World(regime, key, cfg)
    learner = (PrivateLearner if cfg["private"] else Learner)(key, cfg)
    live(scheduler(method, key, cfg["order_draw"]), world, learner)
    return world, learner


def evaluate(method, regime, seed, **overrides):
    cfg = dict(CONFIG, **overrides)
    total = dict.fromkeys(
        ("score", "retention", "worst", "units", "shared", "depth", "parts", "evicted"), 0.0
    )
    for life in range(LIVES):
        world, learner = grow(method, regime, seed, life, cfg)
        score, rate = grade(world, learner)
        total["score"] += score
        total["retention"] += sum(rate[s] for s in SKILLS[:4]) / 4
        total["worst"] += min(rate[s] for s in SKILLS)
        if not cfg["private"]:
            body = anatomy(learner)
            total["units"] += len(body)
            total["shared"] += sum(u > 1 for u, _ in body.values()) / max(1, len(body))
            total["depth"] += max((d for _, d in body.values()), default=0)
            total["parts"] += sum(bool(p & set(body)) for p in world_parts(world)) / 3
            total["evicted"] += learner.evicted
    out = {k: round(v / LIVES, 6) for k, v in total.items()}
    out["lessons"] = LESSONS * len(SKILLS) + GOAL_LESSONS * (regime == "new goal after practice")
    return {"score": out.pop("score"), "metrics": out}
