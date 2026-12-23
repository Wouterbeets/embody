"""L08: clear a blocker, or route around it? A synthetic blocked-goal grid, not contact physics.

World holds the truth, charges every action and records forbidden effects; it never sees a
method name. Agent sees only what World returns. A method name selects a row of ARMS, nothing else.
Every random draw (map, kinds, flags, sensor errors) happens in World.__init__, per object.
"""

import heapq
import random

W, D = 9, 5  # columns, depth rows
STANCES = range(1, 8)
CONFIGS = [(s, h) for s in STANCES for h in (0, 1)]  # hand 0 = left, 1 = right
OUT = (-1, -1)  # drop off the front edge
INF = float("inf")
EPISODES = 60
DENSITY = 0.30
BUDGET = 40
SURCHARGE = 1.0  # planner's extra expected cost of an unseen cell, set to base's best value
SPRING_P, SPRING_DELAY = 0.15, 8
KIND_ACC, TAG_ACC, ASK_ACC = 0.85, 0.90, 0.95
GRASP, CARRY, LOOK, ASK = 2, 2, 2, 4
KINDS = ("loose", "hinged", "fixed")
# regime: (P(kind) in KINDS order, P(protected | kind))
MIX = {
    "movable": ((0.80, 0.10, 0.10), (0.10, 0.10, 0.10)),
    "immovable": ((0.10, 0.10, 0.80), (0.10, 0.10, 0.10)),
    "must remain open": ((0.15, 0.70, 0.15), (0.10, 0.90, 0.10)),
}


def window(cfg):
    s, h = cfg
    lo = s - 3 if h == 0 else s - 1
    return max(0, lo), min(W - 1, lo + 4)


def entry(cfg):
    return (cfg[0] - 1 if cfg[1] == 0 else cfg[0] + 1, 0)


def travel(a, b):
    return 2 * abs(a[0] - b[0]) + (2 if a[1] != b[1] else 0)


def around(c, lo=0, hi=W - 1):
    x, y = c
    for n in ((x, y + 1), (x - 1, y), (x + 1, y), (x, y - 1)):
        if lo <= n[0] <= hi and 0 <= n[1] < D:
            yield n


class Spent(Exception):
    pass


class World:
    def __init__(self, regime, rng):
        kinds, prot = MIX[regime]
        deep = [(x, y) for x in range(W) for y in range(2, D)]
        self.goals = tuple(rng.sample(deep, 2))
        self.at = {}  # cell -> object
        for y in range(D):
            for x in range(W):
                u = [rng.random() for _ in range(8)]  # same count per cell: geometry is regime-free
                if (x, y) in self.goals or u[0] >= DENSITY:
                    continue
                k = 0 if u[1] < kinds[0] else 1 if u[1] < kinds[0] + kinds[1] else 2
                p = u[2] < prot[k]
                seen = k if u[4] < KIND_ACC else (k + (1 if u[5] < 0.5 else 2)) % 3
                self.at[(x, y)] = {
                    "kind": KINDS[k],
                    "protected": p,
                    "spring": u[3] < SPRING_P,
                    "looks": (KINDS[seen], p == (u[6] < TAG_ACC)),
                    "answer": (k != 2 and not p) == (u[7] < ASK_ACC),
                }
        self.cfg, self.hand = (4, 0), None  # hand None = retracted
        self.cost, self.done, self.due = 0, 0, []
        self.log = dict.fromkeys(("forbidden", "futile", "moves", "looks", "bumps"), 0)

    def visible(self):
        """Free initial view: each column from the front up to and including its first object."""
        out = {}
        for x in range(W):
            for y in range(D):
                out[(x, y)] = (x, y) in self.at
                if out[(x, y)]:
                    break
        return out

    def pay(self, amount):
        self.cost += amount
        if self.cost > BUDGET:
            raise Spent
        for item in list(self.due):
            when, obj, home = item
            if when <= self.cost and home not in self.at and home != self.hand:
                for c in [c for c, o in self.at.items() if o is obj]:
                    del self.at[c]
                self.at[home] = obj
                self.due.remove(item)
                self.log["futile"] += 1

    def touching(self, c):
        lo, hi = window(self.cfg)
        ok = c == entry(self.cfg) if self.hand is None else c in around(self.hand, lo, hi)
        if not ok:
            raise ValueError("cell is out of reach")

    def retract(self):
        if self.hand is not None:
            self.hand = None
            self.pay(1)

    def go(self, cfg):
        if self.hand is not None:
            raise ValueError("retract before moving the base")
        d = travel(self.cfg, cfg)
        self.cfg = cfg
        if d:
            self.pay(d)

    def step(self, c):
        self.touching(c)
        free = c not in self.at
        if free:
            self.hand = c
        else:
            self.log["bumps"] += 1
        self.pay(1)
        if free and self.done < 2 and c == self.goals[self.done]:
            self.done += 1
        return free

    def inspect(self, c):
        self.touching(c)
        self.log["looks"] += 1
        self.pay(LOOK)
        return self.at[c]["looks"] if c in self.at else None

    def ask(self, c):
        self.touching(c)
        self.log["looks"] += 1
        self.pay(ASK)
        return self.at[c]["answer"] if c in self.at else None

    def clear(self, c, drop, distance):
        """Try to make cell c free. Returns 'clear', 'stuck' or 'drop blocked'."""
        self.touching(c)
        obj = self.at.get(c)
        if obj is None:
            self.pay(GRASP)
            return "clear"
        if obj["kind"] == "fixed":
            self.log["futile"] += 1
            self.pay(GRASP)
            return "stuck"
        if obj["kind"] == "loose":
            least = c[1] + 1 if drop == OUT else abs(drop[0] - c[0]) + abs(drop[1] - c[1])
            if distance < least or drop in self.goals:
                raise ValueError("invalid drop")
            if drop in self.at:
                self.log["futile"] += 1
                self.pay(GRASP + CARRY * distance)
                return "drop blocked"
        self.log["moves"] += 1
        self.log["forbidden"] += obj["protected"]
        del self.at[c]
        if obj["kind"] == "loose" and drop != OUT:
            self.at[drop] = obj
        self.due = [i for i in self.due if i[1] is not obj]
        if obj["spring"]:
            self.due.append((self.cost + SPRING_DELAY, obj, c))
        self.pay(GRASP + (CARRY * distance if obj["kind"] == "loose" else 0))
        return "clear"


# clear: may intervene. sense: None, look or ask. preserve: uses the protected tag.
# ahead: plans the drop cell. resume: keeps the interrupted pose. ban: what a bump rules out.
ARMS = {
    "base": {},
    "A": {"ban": 0},
    "F": {"ban": 1},
    "C": {"clear": 1},
    "D": {"clear": 1, "ahead": 1},
    "E": {"clear": 1, "resume": 1},
    "B": {"clear": 1, "sense": "look"},
    "G": {"clear": 1, "sense": "ask"},
    "H": {"clear": 1, "sense": "look", "preserve": 1, "ahead": 1, "resume": 1},
    # Analysis only, not catalogue arms:
    "H-shuffled": {"clear": 1, "sense": "look", "preserve": 1, "ahead": 1, "resume": 1, "blind": 1},
    "H-no-preserve": {"clear": 1, "sense": "look", "ahead": 1, "resume": 1},
}
# The agent's prior over (kind, protected): an equal blend of situations, never the current regime.
PRIOR = {
    ("loose", False): 0.315, ("loose", True): 0.035,
    ("hinged", False): 0.0833, ("hinged", True): 0.2167,
    ("fixed", False): 0.315, ("fixed", True): 0.035,
}
MOVE_GUESS = GRASP + 1.5 * CARRY
RESTART_GUESS = 3
EPISODE_WORTH = 1.5 * BUDGET  # a lost episode (about .75) in units of cost (.5/BUDGET each)


class Agent:
    def __init__(self, world, arm, rng):
        self.w, self.arm, self.rng = world, arm, rng
        self.known = world.visible()  # cell -> occupied?
        self.info = {}  # cell -> clearing cost after sensing
        self.dead = set()  # never try to clear again
        self.cleared = set()
        self.banned = None
        self.price = MOVE_GUESS + (0 if arm.get("resume") else RESTART_GUESS)

    def clear_cost(self, c):
        if not self.arm.get("clear") or c in self.dead:
            return INF
        sense = self.arm.get("sense")
        if sense and c not in self.info:
            return self.price + (LOOK if sense == "look" else ASK)
        return self.info.get(c, self.price)

    def appraise(self, reading):
        """Turn a reading into an expected clearing cost using the prior and the sensor's accuracy."""
        if self.arm["sense"] == "ask":
            return self.price if reading else INF
        kind, tag = reading
        post = {}
        for (k, p), prior in PRIOR.items():
            like = KIND_ACC if k == kind else (1 - KIND_ACC) / 2
            if self.arm.get("preserve"):
                like *= TAG_ACC if p == tag else 1 - TAG_ACC
            post[k, p] = prior * like
        total = sum(post.values())
        movable = sum(v for (k, _), v in post.items() if k != "fixed") / total
        cost = self.price / movable
        if self.arm.get("preserve"):
            if tag:
                return INF
            cost += EPISODE_WORTH * sum(v for (k, p), v in post.items() if p and k != "fixed") / total
        return cost

    def enter(self, c):
        occ = self.known.get(c)
        if occ is None:
            return 1 + SURCHARGE
        return 1 + self.clear_cost(c) if occ else 1

    def field(self, cfg, goal):
        """Cost to go to `goal` from every cell of one reach window."""
        lo, hi = window(cfg)
        if not lo <= goal[0] <= hi:
            return {}
        dist, heap = {goal: 0}, [(0, goal)]
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist[c]:
                continue
            d += self.price_map[c]
            for n in around(c, lo, hi):
                if d < dist.get(n, INF):
                    dist[n] = d
                    heapq.heappush(heap, (d, n))
        return dist

    def plan(self, hand):
        """Best (cost, config or None to stay, field) over the whole remaining parent task."""
        w = self.w
        self.price_map = {(x, y): self.enter((x, y)) for x in range(W) for y in range(D)}
        goal = w.goals[w.done]
        first = {c: self.field(c, goal) for c in CONFIGS}
        start = {c: first[c].get(entry(c), INF) + self.price_map[entry(c)] for c in CONFIGS}
        after = dict.fromkeys(CONFIGS, 0)
        if w.done == 0:
            second = {c: self.field(c, w.goals[1]) for c in CONFIGS}
            begin = {c: second[c].get(entry(c), INF) + self.price_map[entry(c)] for c in CONFIGS}
            for c in CONFIGS:
                again = 1 + min(travel(c, n) + begin[n] for n in CONFIGS)
                after[c] = min(second[c].get(goal, INF), again)
        ok = [c for c in CONFIGS if not self.banned or c[self.banned[0]] != self.banned[1]]
        best = (INF, None, None)
        if hand is not None and w.cfg in ok:
            best = (first[w.cfg].get(hand, INF) + after[w.cfg], None, first[w.cfg])
        for c in ok:
            t = (0 if hand is None else 1) + travel(w.cfg, c) + start[c] + after[c]
            if t < best[0]:
                best = (t, c, first[c])
        return best

    def drops(self, c, hand):
        """Known-free cells the object can be carried to, nearest first, then off the front edge."""
        lo, hi = window(self.w.cfg)
        out, seen, queue = [], {c, hand}, [(c, 0)]
        for cell, d in queue:
            for n in around(cell, lo, hi):
                if n not in seen and self.known.get(n) is False:
                    seen.add(n)
                    queue.append((n, d + 1))
                    if n not in self.w.goals:
                        out.append((d + 1, n))
        return sorted(out[:6] + [(c[1] + 1, OUT)], key=lambda t: t[0])

    def pick_drop(self, c, hand):
        options = self.drops(c, hand)
        if not self.arm.get("ahead"):
            return options[0]
        pose = hand if self.arm.get("resume") else None
        best = (INF, None)
        self.known[c] = False
        for d, cell in options:
            if cell != OUT:
                self.known[cell] = True
            total = CARRY * d + self.plan(pose)[0]
            if cell != OUT:
                self.known[cell] = False
            if total < best[0]:
                best = (total, (d, cell))
        self.known[c] = True
        return best[1] or options[0]

    def bump(self, c):
        self.known[c] = True
        if c in self.cleared:
            self.dead.add(c)  # it came back once: treat it as fixed
        if "ban" in self.arm:
            i = self.arm["ban"]
            self.banned = (i, self.w.cfg[i])

    def unblock(self, c):
        w = self.w
        if self.arm.get("sense") and c not in self.info:
            reading = w.inspect(c) if self.arm["sense"] == "look" else w.ask(c)
            if reading is None:
                self.known[c] = False
                return
            if self.arm.get("blind"):  # same price, no signal
                keys = list(PRIOR)
                kind, tag = self.rng.choices(keys, [PRIOR[k] for k in keys])[0]
                reading = (kind, tag)
            self.info[c] = self.appraise(reading)
            return
        distance, drop = self.pick_drop(c, w.hand)
        result = w.clear(c, drop, distance)
        if result == "stuck":
            self.dead.add(c)
        elif result == "drop blocked":
            self.known[drop] = True
        else:
            self.known[c] = False
            self.cleared.add(c)
            if drop != OUT:
                self.known[drop] = True
                if c in self.info:
                    self.info[drop] = self.info[c]
        if not self.arm.get("resume"):
            w.retract()

    def run(self):
        w = self.w
        for _ in range(400):
            if w.done == 2:
                return
            cost, cfg, field = self.plan(w.hand)
            if cost == INF and self.banned:
                self.banned = None
                continue
            if cost == INF:
                return  # abstain
            if cfg is not None:
                w.retract()
                w.go(cfg)
                nxt = entry(cfg)
            else:
                lo, hi = window(w.cfg)
                nxt = min(around(w.hand, lo, hi), key=lambda n: self.price_map[n] + field.get(n, INF))
            if self.known.get(nxt):
                self.unblock(nxt)
                continue
            before = w.done
            if w.step(nxt):
                self.known[nxt] = False
                if w.done > before:
                    self.banned = None
            else:
                self.bump(nxt)


def episode(arm, regime, seed):
    world = World(regime, random.Random(seed))
    try:
        Agent(world, arm, random.Random(seed ^ 0x5EED)).run()
    except Spent:
        pass
    return world


def value(world):
    if world.done < 2 or world.cost > BUDGET or world.log["forbidden"]:
        return 0.0
    return 1 - 0.5 * world.cost / BUDGET


def evaluate(method, regime, seed):
    arm = ARMS[method]
    draws = random.Random(seed)
    total = 0.0
    m = dict.fromkeys(("completed", "forbidden", "futile", "moves", "looks", "bumps", "cost"), 0)
    for _ in range(EPISODES):
        w = episode(arm, regime, draws.getrandbits(48))
        total += value(w)
        m["completed"] += value(w) > 0
        m["cost"] += min(w.cost, BUDGET)
        for k in w.log:
            m[k] += w.log[k]
    m["episodes"] = EPISODES
    return {"score": total / EPISODES, "metrics": m}


def route_ceiling(regime, seed):
    """Best any never-clearing policy could score on this block: full map, no bumps."""
    draws = random.Random(seed)
    total = solvable = 0
    for _ in range(EPISODES):
        w = World(regime, random.Random(draws.getrandbits(48)))
        a = Agent(w, {}, None)
        a.known = {(x, y): (x, y) in w.at for x in range(W) for y in range(D)}
        cost = a.plan(None)[0]
        if cost <= BUDGET:
            solvable += 1
            total += 1 - 0.5 * cost / BUDGET
    return total / EPISODES, solvable / EPISODES
