"""L13: which practice choice buys the most competence per unit of cost? Synthetic skill DAG.
The world, learner and scorer never see a method name; make_policy() is the only reader.
A policy sees the menu, prerequisites, appearance tags and its own outcomes. All luck is
indexed by (trial, step), so choices cannot re-roll it. Not evidence about a physical robot.
"""

import math
import random

SKILLS, DISTRACTORS, CONTEXTS, FAMILIES = 10, 2, 4, 3
GRIPS = AIMS = 3
MAX_CHAIN = 5
EPISODES = 120
RATE, TEMP = 0.2, 0.12
REGIMES = {  # trial cap, cost cap, cost per step of getting home after a fall, hold pairs out
    "easy reset": (80, 1e9, 0.25, False),
    "costly recovery": (80, 320.0, 3.0, False),
    "unseen combinations": (80, 1e9, 0.25, True),
}
KNOB = {"base": "skill", "A": None, "B": 0.4, "C": 0.5, "D": 0.5, "E": 0.8, "F": 0.9, "G": 0.6, "H": 0.25}


# ---------------------------------------------------------------- world

class World:
    def __init__(self, seed, hold_out, trap):
        r = random.Random(f"world/{seed}")
        ids = list(range(SKILLS + DISTRACTORS))
        r.shuffle(ids)
        self.real, self.noise = ids[:SKILLS], set(ids[SKILLS:])
        self.chain = {i: (i,) for i in ids}  # prerequisites in execution order, then the skill
        self.parents = {i: () for i in ids}
        for n, i in enumerate(self.real):
            if n < 2:
                continue
            want = 1 if r.random() < 0.65 else 2
            while True:
                ps = r.sample(self.real[:n], min(want, n))
                need = set().union(*(self.chain[p] for p in ps))
                if len(need) < MAX_CHAIN:
                    break
                want = 1
            self.parents[i] = tuple(sorted(ps))
            self.chain[i] = tuple(j for j in self.real[:n] if j in need) + (i,)
        fam_grip = [r.randrange(GRIPS) for _ in range(FAMILIES)]
        fam_aim = [[r.randrange(AIMS) for _ in range(CONTEXTS)] for _ in range(FAMILIES)]
        self.family = {i: r.randrange(FAMILIES) for i in self.real}
        self.family.update({i: FAMILIES + n for n, i in enumerate(sorted(self.noise))})
        self.odd = {i for i in self.real if r.random() < 0.25}
        self.grip, self.aim, self.slip = {}, {}, {}
        for i in self.real:
            f = self.family[i]
            self.grip[i], self.aim[i] = fam_grip[f], list(fam_aim[f])
            self.slip[i] = r.uniform(0.0, 0.08)
            shift, c, turn = r.randrange(1, GRIPS), r.randrange(CONTEXTS), r.randrange(1, AIMS)
            if i in self.odd:
                self.grip[i] = (self.grip[i] + shift) % GRIPS
                self.aim[i][c] = (self.aim[i][c] + turn) % AIMS
        self.held = set()
        picks = [(i, c) for i in self.real for c in range(CONTEXTS)]
        r.shuffle(picks)
        for i, c in picks[:14] if hold_out else ():
            grown = self.held | {(j, c) for j in self.real if i in self.chain[j]}
            if all(sum((j, k) in grown for k in range(CONTEXTS)) <= 2 for j in self.real):
                self.held = grown
        everything = [(i, c) for i in self.real for c in range(CONTEXTS)]
        self.test = sorted(self.held) if self.held else sorted(everything)
        self.menu = sorted((i, c) for i in ids for c in range(CONTEXTS) if (i, c) not in self.held)
        self.coin = {i: r.uniform(0.1, 0.9) for i in sorted(self.noise)}
        self.trap, self.visits = trap, 0

    def tag(self, task):
        """What a task looks like. In trap worlds a distractor never looks the same twice."""
        return (task, self.visits) if self.trap and task[0] in self.noise else task

    def step(self, i, c, grip, aim, luck):
        if i in self.noise:
            return luck < self.coin[i]
        return grip == self.grip[i] and aim == self.aim[i][c] and luck >= self.slip[i]


# ---------------------------------------------------------------- learner, identical in every arm

class Learner:
    def __init__(self, share=True):
        self.w, self.share, self.frozen = {}, share, False

    def rows(self, i, f, c):
        w = self.w
        g = [w.setdefault(("g", i), [0.0] * GRIPS)]
        a = [w.setdefault(("a", i, c), [0.0] * AIMS)]
        if self.share:
            g.append(w.setdefault(("G", f), [0.0] * GRIPS))
            a.append(w.setdefault(("A", f, c), [0.0] * AIMS))
        return g, a

    @staticmethod
    def draw(rows, u):
        e = [math.exp(sum(v) / TEMP) for v in zip(*rows)]
        u *= sum(e)
        for k, x in enumerate(e):
            u -= x
            if u < 0:
                return k
        return len(e) - 1

    def act(self, i, f, c, u, v):
        g, a = self.rows(i, f, c)
        return self.draw(g, u), self.draw(a, v)

    def update(self, i, f, c, grip, aim, ok):
        if self.frozen:
            raise RuntimeError("frozen learner")
        g, a = self.rows(i, f, c)
        miss = ok - sum(row[grip] for row in g) - sum(row[aim] for row in a)
        for row in g:
            row[grip] += RATE * miss
        for row in a:
            row[aim] += RATE * miss

    def greedy(self, i, f, c):
        """Sets of equally good (grip, aim) choices."""
        out = []
        for rows in self.rows(i, f, c):
            q = [sum(v) for v in zip(*rows)]
            out.append([k for k, x in enumerate(q) if x > max(q) - 1e-12])
        return out


# ---------------------------------------------------------------- what a policy may know

class Record:
    """Built only from the menu and observed outcomes."""

    def __init__(self, menu, chain, parents):
        self.menu, self.chain, self.parents = menu, chain, parents
        self.cell = {}  # (skill, context) -> decayed successes, trials
        self.pool = {i: [0.0, 0.0] for i in chain}
        self.fast = {i: 0.2 for i in chain}
        self.slow = {i: 0.2 for i in chain}
        self.last, self.failed, self.seen, self.t = {}, [], {}, 0
        self.memo = {}  # estimates since the last outcome

    def note(self, task, tag, oks):
        i, c = task
        self.memo.clear()
        for j, ok in zip(self.chain[i], oks):
            for table, key, keep in ((self.cell, (j, c), 0.85), (self.pool, j, 0.93)):
                s = table.setdefault(key, [0.0, 0.0])
                s[0], s[1] = keep * s[0] + ok, keep * s[1] + 1
            self.fast[j] += 0.3 * (ok - self.fast[j])
            self.slow[j] += 0.1 * (ok - self.slow[j])
        if task in self.failed:
            self.failed.remove(task)
        if not oks[-1]:
            self.failed.append(task)
        self.seen[tag] = self.seen.get(tag, 0) + 1
        self.t += 1
        self.last[task] = self.t

    def rate(self, j, c):
        if (j, c) not in self.memo:
            s, n = self.pool[j]
            prior = (s + 0.4) / (n + 2)
            s, n = self.cell.get((j, c), (0.0, 0.0))
            self.memo[j, c] = (s + 2 * prior) / (n + 2)
        return self.memo[j, c]

    def chance(self, task):
        p = 1.0
        for j in self.chain[task[0]]:
            p *= self.rate(j, task[1])
        return p

    def fall_steps(self, task):
        """Expected steps to walk home after a fall."""
        alive, total = 1.0, 0.0
        for k, j in enumerate(self.chain[task[0]], 1):
            p = self.rate(j, task[1])
            total += alive * (1 - p) * k
            alive *= p
        return total


def lowest(rng, items, key):
    vals = [key(x) for x in items]
    m = min(vals)
    return rng.choice([x for x, v in zip(items, vals) if v <= m + 1e-12])


def weighted(rng, items, weights):
    return rng.choices(items, weights)[0] if sum(weights) > 0 else rng.choice(items)


def make_policy(method, seed, knob=None):
    """The only place that reads a method name. Returns choose(record, tag_of) -> task."""
    knob = KNOB[method] if knob is None else knob
    rng = random.Random(f"policy/{seed}")
    deck = []

    def uniform(rec):
        kind = knob if method == "base" else KNOB["base"]
        if kind == "iid":
            return rng.choice(rec.menu)
        if kind == "skill":
            i = rng.choice(sorted({i for i, _ in rec.menu}))
            return rng.choice([x for x in rec.menu if x[0] == i])
        if not deck:
            deck.extend(rec.menu)
            rng.shuffle(deck)
        return deck.pop()

    def frontier(rec, width):
        """Chain estimates already include prerequisites, so no separate readiness gate."""
        return weighted(rng, rec.menu, [math.exp(-abs(rec.chance(x) - 0.5) / width) for x in rec.menu])

    def hardest(rec, tag):
        return lowest(rng, rec.menu, rec.chance)

    def novelty(rec, tag):
        return weighted(rng, rec.menu, [(1 + rec.seen.get(tag(x), 0)) ** -float(knob) for x in rec.menu])

    def uncertainty(rec, tag):
        w = []
        for x in rec.menu:
            p, n = rec.chance(x), rec.cell.get(x, (0.0, 0.0))[1]
            w.append(math.sqrt(p * (1 - p) / (n + 3)) ** knob)
        return weighted(rng, rec.menu, w)

    def progress(rec, tag):
        if rng.random() < knob:
            return uniform(rec)
        return weighted(rng, rec.menu, [abs(rec.fast[i] - rec.slow[i]) for i, _ in rec.menu])

    def tethered(rec, tag):
        order = sorted((rec.fall_steps(x), rng.random(), x) for x in rec.menu)
        return rng.choice(order[: max(1, round(knob * len(order)))])[2]

    def replay(rec, tag):
        return rec.failed[-1] if rec.failed and rng.random() < knob else uniform(rec)

    def mixed(rec, tag):
        if rng.random() < knob:
            known = [x for x in rec.menu if rec.chance(x) >= 0.5]
            if known:
                return lowest(rng, known, lambda x: rec.last.get(x, 0))
        return frontier(rec, KNOB["B"])

    return {
        "base": lambda rec, tag: uniform(rec),
        "A": hardest,
        "B": lambda rec, tag: frontier(rec, knob),
        "C": novelty,
        "D": uncertainty,
        "E": progress,
        "F": tethered,
        "G": replay,
        "H": mixed,
    }[method]


# ---------------------------------------------------------------- practice, then a frozen test

def competence(world, learner):
    """Exact success of each test task under greedy action, ties split evenly."""
    step = {}
    for i, c in {(j, c) for i, c in world.test for j in world.chain[i]}:
        g, a = learner.greedy(i, world.family[i], c)
        right = (world.grip[i] in g) / len(g) * (world.aim[i][c] in a) / len(a)
        step[i, c] = right * (1 - world.slip[i])
    return {(i, c): math.prod(step[j, c] for j in world.chain[i]) for i, c in world.test}


def practise(world, choose, budget, seed, share=True, record=None):
    trials, purse, home, _ = budget
    learner = Learner(share)
    rec = record or Record(world.menu, world.chain, world.parents)
    luck = random.Random(f"luck/{seed}")
    cost, falls, done, wasted, half = 0.0, 0, 0, 0, None
    for t in range(trials):
        draws = [(luck.random(), luck.random(), luck.random()) for _ in range(MAX_CHAIN)]
        if half is None and (t >= trials / 2 or cost >= purse / 2):
            half = competence(world, learner)
        task = choose(rec, world.tag)
        i, c = task
        lived = []
        for j, (u, v, z) in zip(world.chain[i], draws):
            grip, aim = learner.act(j, world.family[j], c, u, v)
            ok = world.step(j, c, grip, aim, z)
            lived.append((j, grip, aim, ok))
            if not ok:
                break
        k, ok = len(lived), lived[-1][3]
        price = k + (1 if ok else home * k)
        if cost + price > purse:
            cost = purse  # the last trial does not finish in time and teaches nothing
            break
        cost += price
        for j, grip, aim, good in lived:
            learner.update(j, world.family[j], c, grip, aim, int(good))
        rec.note(task, world.tag(task), [int(x[3]) for x in lived])
        world.visits += 1
        falls += not ok
        done += 1
        wasted += i in world.noise
    learner.frozen = True
    return learner, half or competence(world, learner), {
        "cost": cost, "falls": falls, "trials": done, "distractor": wasted}


def episode(choose, regime, seed, trap, share=True, record=None, budget=None):
    budget = budget or REGIMES[regime]
    world = World(seed, budget[3], trap)
    learner, half, out = practise(world, choose, budget, seed, share, record and record(world))
    end = competence(world, learner)
    mean = lambda xs: sum(xs) / len(xs) if xs else None
    out["score"] = mean(list(end.values()))
    out["odd"] = mean([p for (i, _), p in end.items() if i in world.odd])
    out["lost"] = mean([max(0.0, half[x] - end[x]) for x in end])
    return out


def evaluate(method, regime, seed, knob=None, episodes=EPISODES, **options):
    rows = []
    for n in range(episodes):
        s = f"{seed}/{n}"
        rows.append(episode(make_policy(method, s, knob), regime, s, n % 2 == 1, **options))
    mean = lambda k, rs: sum(r[k] for r in rs) / len(rs)
    odd = [r for r in rows if r["odd"] is not None]
    m = {k: mean(k, rows) for k in ("lost", "cost", "falls", "trials", "distractor")}
    m.update(odd=mean("odd", odd) if odd else 0.0, plain=mean("score", rows[::2]),
             trap=mean("score", rows[1::2]), episodes=episodes)
    return {"score": mean("score", rows), "metrics": {k: round(v, 6) for k, v in m.items()}}
