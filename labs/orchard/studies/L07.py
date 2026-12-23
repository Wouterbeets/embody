"""L07: should a contact the robot recovered from (a "save") change later routes?

Synthetic placement world, not physics. A robot walks repeated trips between placement stances on a known
floor plan with unmapped objects. Every arm, baseline included, handles a FAILED walk identically (a finite,
expiring cell penalty). Arms differ only in what they do with a SAVE.
World and scoring receive a policy object, never a method name. Policies receive the floor plan, their own
steps, and noisy contact reports; never object positions, object kinds, the regime or future draws.
"""

import heapq
import math
import random

W, H, CELL = 9, 7, 0.5
N = W * H
TRIPS, ATTEMPTS, EPISODES = 30, 3, 12
HALF = (0.26, 0.17)  # swept half width: walking forward, walking sideways
PACE = (1.0, 1.6)  # time per step in each mode
INF = float("inf")
PHYS = {
    "save_cost": 2.0, "fail_cost": 10.0, "probe_cost": 1.0,
    "fail_scale": 1.0,  # nuisance: multiplies P(fail | hard contact)
    "noise": 0.12,  # nuisance: sd in metres of the reported contact point
    "probe_hit": 0.85, "probe_soft": 0.5, "probe_false": 0.1,
}
REGIMES = {
    # hard objects, soft objects, random brush rate per step, whether objects are later removed
    "persistent blocker": (4, 0, 0.01, False),
    "harmless brush": (0, 4, 0.03, False),
    "blocker later removed": (4, 0, 0.01, True),
}


def xy(c):
    return (c % W + 0.5) * CELL, (c // W + 0.5) * CELL


def neighbours(c):
    x, y = c % W, c // W
    if x + 1 < W: yield c + 1, 0
    if x: yield c - 1, 0
    if y + 1 < H: yield c + W, 1
    if y: yield c - W, 1


# ------------------------------------------------------------------ planner shared by every arm


def plan(nav, goal, pen):
    """Cost-to-go. pen[2*axis+mode][cell] is the extra cost of entering cell in that stance."""
    best = [[min(PACE[0] + pen[2 * a][c], PACE[1] + pen[2 * a + 1][c]) for c in range(N)] for a in (0, 1)]
    dist, heap = [INF] * N, [(0.0, goal)]
    dist[goal] = 0.0
    while heap:
        d, c = heapq.heappop(heap)
        if d > dist[c]:
            continue
        for a, axis in nav[c]:  # walking a -> c pays for entering c
            v = d + best[axis][c]
            if v < dist[a] - 1e-9:
                dist[a] = v
                heapq.heappush(heap, (v, a))
    return dist


def next_step(nav, dist, pen, c):
    pick, low = None, INF
    for b, axis in nav[c]:
        for mode in (0, 1):
            v = PACE[mode] + pen[2 * axis + mode][b] + dist[b]
            if v < low - 1e-9:
                pick, low = (b, axis, mode), v
    return pick


def route(nav, dist, pen, c, goal):
    out = []
    while c != goal and len(out) < 80:
        b, axis, mode = next_step(nav, dist, pen, c)
        out.append((c, b, axis, mode))
        c = b
    return out


NOPEN = [[0.0] * N for _ in range(4)]

# ------------------------------------------------------------------ world


def lateral(a, b, p):
    """Position of p along the step a -> b (0 to 1) and its sideways distance in metres."""
    (ax, ay), (bx, by) = xy(a), xy(b)
    dx, dy = (bx - ax) / CELL, (by - ay) / CELL
    ux, uy = p[0] - ax, p[1] - ay
    return (ux * dx + uy * dy) / CELL, abs(ux * dy - uy * dx)


class World:
    """All chance is drawn here, before any policy exists, and indexed by trip, attempt and cell."""

    def __init__(self, regime, r, phys):
        self.phys = phys
        hard, soft, self.brush, removed = REGIMES[regime]
        while True:
            wall = set()
            for _ in range(5):
                w, h = r.choice(((3, 1), (1, 3), (2, 2), (3, 2), (2, 1)))
                x, y = r.randrange(W - w + 1), r.randrange(H - h + 1)
                wall |= {(y + j) * W + x + i for i in range(w) for j in range(h)}
            free = [c for c in range(N) if c not in wall]
            seen, todo = {free[0]}, [free[0]]
            while todo:
                for b, _ in neighbours(todo.pop()):
                    if b not in wall and b not in seen:
                        seen.add(b)
                        todo.append(b)
            beside = [c for c in free if any(b in wall for b, _ in neighbours(c))]
            if len(seen) == len(free) and len(free) >= 36 and len(beside) >= 5:
                break
        self.nav = [[(b, a) for b, a in neighbours(c) if b not in wall] if c not in wall else []
                    for c in range(N)]
        stations = r.sample(beside, 5)
        self.trips, at = [], stations[0]
        for _ in range(TRIPS):
            to = r.choice([s for s in stations if s != at])
            self.trips.append((at, to))
            at = to
        # Things get left where people walk: cells on nominal routes, never on a stance itself.
        used = sorted({b for s, g in self.trips
                       for _, b, _, _ in route(self.nav, plan(self.nav, g, NOPEN), NOPEN, s, g)}
                      - set(stations)) or free
        self.things = []
        for k in range(hard + soft):
            x, y = xy(r.choice(used))
            p = (x + r.uniform(-0.25, 0.25), y + r.uniform(-0.25, 0.25))
            gone = r.randrange(TRIPS // 3, 2 * TRIPS // 3)
            self.things.append((p, r.uniform(0.05, 0.15), k < hard, gone if removed else TRIPS))
        self.luck = [[[(r.random(), r.random(), r.random(), r.random(), r.gauss(0, 1), r.gauss(0, 1))
                       for _ in range(N)] for _ in range(ATTEMPTS)] for _ in range(TRIPS)]

    def risk(self, trip, a, b, mode):
        """P(contact with an object), P(fail | that contact), position of the deepest one."""
        clear, deep, share, where = 1.0, 0.0, 0.0, None
        for p, radius, is_hard, gone in self.things:
            if trip >= gone:
                continue
            t, side = lateral(a, b, p)
            d = HALF[mode] + radius - side
            if 0 < t <= 1 and d > 0:
                clear *= 1 - min(1.0, d / 0.12)
                if d > deep:
                    deep, where = d, p
                    share = min(0.95, self.phys["fail_scale"] * min(0.7, 0.15 + 1.5 * d)) if is_hard else 0.02
        return 1 - clear, share, where

    def step(self, trip, attempt, a, b, mode):
        """None, or (failed, reported point)."""
        u, v, w, _, nx, ny = self.luck[trip][attempt][b]
        p, share, where = self.risk(trip, a, b, mode)
        if u >= p:
            if w >= self.brush:
                return None
            share, where = 0.02, xy(b)
        s = self.phys["noise"]
        return v < share, (where[0] + s * nx, where[1] + s * ny)

    def probe(self, trip, attempt, c):
        """Noisy reading of 'something solid stands in cell c now'."""
        x, y = xy(c)
        near = [h for p, _, h, gone in self.things
                if trip < gone and max(abs(p[0] - x), abs(p[1] - y)) <= 0.25]
        rate = self.phys["probe_hit" if any(near) else "probe_soft" if near else "probe_false"]
        return self.luck[trip][attempt][c][3] < rate


# ------------------------------------------------------------------ policies

FAIL = {"w": 4.0, "ttl": 15}  # shared response to a failed walk


class Policy:
    """The baseline: learns from failed walks only."""

    def __init__(self, nav, **knobs):
        self.nav, self.k, self.now = nav, knobs, 0
        self.fails, self.marks, self.version = [], [], 0
        self.setup()

    def setup(self): pass
    def saved(self, cell, point, axis, mode): pass
    def clean(self, a, b, axis, mode): pass
    def contact(self, cell, failed): pass
    def wants_probe(self, cell): return False
    def probed(self, cell, solid): pass
    def extra(self, pen): pass

    def cell_of(self, point, stepped_into):
        x, y = int(point[0] // CELL), int(point[1] // CELL)
        c = y * W + x if 0 <= x < W and 0 <= y < H else stepped_into
        return c if self.nav[c] else stepped_into

    def new_trip(self, trip):
        self.now = trip
        self.version += 1

    def report(self, failed, point, a, b, axis, mode):
        c = self.cell_of(point, b)
        self.contact(c, failed)
        if failed:
            self.fails.append((c, self.now))
        else:
            self.saved(c, point, axis, mode)
        self.version += 1

    def penalties(self):
        pen = [[0.0] * N for _ in range(4)]
        for c, t in self.fails:
            if self.now - t <= FAIL["ttl"]:
                for row in pen:
                    row[c] = FAIL["w"]
        self.extra(pen)
        return pen


def add(pen, c, w):
    for row in pen:
        row[c] += w


class Blacklist(Policy):  # A
    def saved(self, c, *_): self.marks.append(c)
    def extra(self, pen):
        for c in self.marks: add(pen, c, INF)


class ShortTTL(Policy):  # B
    def saved(self, c, *_): self.marks.append((c, self.now))
    def extra(self, pen):
        for c in {c for c, t in self.marks if self.now - t <= self.k["ttl"]}: add(pen, c, self.k["w"])


class SoftRisk(Policy):  # C
    def saved(self, c, point, *_): self.marks.append(point)
    def extra(self, pen):
        for c in range(N):
            if self.nav[c] and self.marks:
                x, y = xy(c)
                s = sum(math.exp(-((x - p[0]) ** 2 + (y - p[1]) ** 2) / (2 * self.k["sigma"] ** 2))
                        for p in self.marks)
                add(pen, c, self.k["w"] * min(s, 3.0))


class PerStance(Policy):  # D
    def saved(self, c, point, axis, mode): self.marks.append((2 * axis + mode, c))
    def extra(self, pen):
        for s, c in self.marks: pen[s][c] += self.k["w"]


class TwoHit(Policy):  # E
    def saved(self, c, *_): self.marks.append((c, self.now))
    def extra(self, pen):
        for c in {c for c, _ in self.marks}:
            if sum(m == c and self.now - t <= self.k["window"] for m, t in self.marks) >= 2:
                add(pen, c, self.k["w"])


class Erasure(Policy):  # F
    def saved(self, c, point, *_): self.marks.append([c, point, 1.0])
    def clean(self, a, b, axis, mode):
        for m in self.marks:
            t, side = lateral(a, b, m[1])
            if 0 <= t <= 1 and side <= HALF[mode]:
                m[2] *= self.k["keep"]
                self.version += 1
    def extra(self, pen):
        for c, _, w in self.marks: add(pen, c, self.k["w"] * w)


class Probe(Policy):  # G
    def setup(self): self.suspect, self.solid = set(), {}
    def saved(self, c, *_): self.suspect.add(c)
    def known(self, c): return self.now - self.solid.get(c, -99) <= self.k["ttl"]
    def wants_probe(self, c): return c in self.suspect and not self.known(c)
    def probed(self, c, solid):
        if solid: self.solid[c] = self.now
        else: self.suspect.discard(c)
        self.version += 1
    def extra(self, pen):
        for c in self.suspect: add(pen, c, self.k["w"] if self.known(c) else PHYS["probe_cost"])


class Hierarchical(Policy):  # H
    """Cell contact rate shrunk to the pooled rate; old evidence fades, so avoided cells are revisited."""
    def setup(self):
        self.hit, self.ok, self.all = [0.0] * N, [0.0] * N, [0.5, 15.0, 1.0, 4.0]
    def new_trip(self, trip):
        super().new_trip(trip)
        self.hit = [v * self.k["fade"] for v in self.hit]
        self.ok = [v * self.k["fade"] for v in self.ok]
    def saved(self, c, *_): self.hit[c] += 1
    def contact(self, c, failed):  # pooled rates only; a failure adds no cell evidence beyond the shared rule
        self.all[0] += 1
        self.all[2 if failed else 3] += 1
    def clean(self, a, b, axis, mode):
        self.ok[b] += 1
        self.all[1] += 1
    def extra(self, pen):
        base = self.all[0] / (self.all[0] + self.all[1])
        share = self.all[2] / (self.all[2] + self.all[3])
        loss, k = PHYS["save_cost"] + share * (PHYS["fail_cost"] + 4), self.k["prior"]
        for c in range(N):
            if self.hit[c]:
                p = (self.hit[c] + k * base) / (self.hit[c] + self.ok[c] + k)
                add(pen, c, self.k["w"] * loss * max(0.0, p - base))


ARMS = {  # knobs tuned on scratch seeds with 15 settings per arm, baseline included; see notes/L07.md
    "base": (Policy, {}),
    "A": (Blacklist, {}),
    "B": (ShortTTL, {"w": 0.5, "ttl": 8}),
    "C": (SoftRisk, {"w": 0.5, "sigma": 0.2}),
    "D": (PerStance, {"w": 0.03}),
    "E": (TwoHit, {"w": 1.5, "window": 30}),
    "F": (Erasure, {"w": 0.5, "keep": 0.7}),
    "G": (Probe, {"w": 2.0, "ttl": 30}),
    "H": (Hierarchical, {"w": 1.0, "fade": 0.95, "prior": 2.0}),
}

# ------------------------------------------------------------------ episode and scoring

KEYS = ("trips", "completed", "failures", "saves", "repeat_hits", "paralysed", "false_detour", "probes")


def episode(world, policy, tally, log=None):
    """Adds to tally, returns the summed trip utility: ideal time / time spent, 0 if never completed."""
    phys, nav, total, contacts = world.phys, world.nav, 0.0, []
    for trip, (start, goal) in enumerate(world.trips):
        policy.new_trip(trip)
        free = plan(nav, goal, NOPEN)
        clock, done = 0.0, False
        for attempt in range(ATTEMPTS):
            at, steps, version, failed = start, 0, None, False
            while at != goal and steps < 80:
                if version != policy.version:
                    pen = policy.penalties()
                    dist, version = plan(nav, goal, pen), policy.version
                    if dist[at] == INF:
                        break
                    if attempt == 0 and at == start and not steps:
                        path = route(nav, dist, pen, at, goal)
                        ideal = route(nav, free, NOPEN, at, goal)
                        if not any(world.risk(trip, a, b, m)[0] * world.risk(trip, a, b, m)[1] > 0.03
                                   for a, b, _, m in ideal):
                            tally["false_detour"] += sum(PACE[m] for *_, m in path) - free[start]
                b, axis, mode = next_step(nav, dist, pen, at)
                if policy.wants_probe(b):
                    clock += phys["probe_cost"]
                    tally["probes"] += 1
                    policy.probed(b, world.probe(trip, attempt, b))
                    continue
                clock += PACE[mode]
                steps += 1
                hit = world.step(trip, attempt, at, b, mode)
                if log is not None:
                    log.append((trip, attempt, at, b, mode, hit))
                if hit is None:
                    policy.clean(at, b, axis, mode)
                    at = b
                    continue
                failed, point = hit
                # A repeat hit is a contact within one cell of an earlier contact of this episode.
                tally["repeat_hits"] += any(math.dist(point, p) <= CELL for p in contacts)
                contacts.append(point)
                policy.report(failed, point, at, b, axis, mode)
                clock += phys["fail_cost" if failed else "save_cost"]
                tally["failures" if failed else "saves"] += 1
                if failed:
                    break
                at = b
            done = at == goal and not failed
            if done or not failed:
                break
        tally["trips"] += 1
        tally["completed"] += done
        tally["paralysed"] += not done and not failed
        if done:
            total += free[start] / clock
    return total


def build(regime, seed, phys=None, episodes=EPISODES):
    """Worlds depend on regime, seed and physics only, and are never changed by a policy."""
    r, phys = random.Random(seed), {**PHYS, **(phys or {})}
    return [World(regime, random.Random(r.getrandbits(64)), phys) for _ in range(episodes)]


def run(worlds, make):
    """make(nav) builds a fresh policy for each episode."""
    tally = dict.fromkeys(KEYS, 0)
    total = sum(episode(w, make(w.nav), tally) for w in worlds)
    tally["false_detour"] = round(tally["false_detour"], 6)
    return {"score": total / tally["trips"], "metrics": tally}


def evaluate(method, regime, seed):
    cls, knobs = ARMS[method]
    return run(build(regime, seed), lambda nav: cls(nav, **knobs))
