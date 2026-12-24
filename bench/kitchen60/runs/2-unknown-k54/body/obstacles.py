"""What is in the way: a sparse 2D occupancy grid (ankle layer + waist layer), incremental A*, and arm-contact feel.

    obs = Obstacles(ctx); obs.observe(state)
    obs.route((x, y), (gx, gy))   -> [waypoints..., goal], or None while a detour is still being searched
    obs.snag(x, y, ux, uy)        -> a foot at (x, y) was arrested while moving along (ux, uy)
    obs.contact.l / .r            -> debounced arm contact (also state["derived"]["arm_contact"])
"""
import heapq
import math
from collections import deque

CELL = 0.05
FULL = 3.0                 # log-odds clamp
SOLID = 0.8                # above this a cell counts as occupied
BODY = 0.24                # half-width of the walking robot
SLICE = 120                # A* expansions per call: about half a millisecond of a 2 ms tick


def key(x, y, c=CELL):
    return int(math.floor(x / c)), int(math.floor(y / c))


class Grid:
    def __init__(self):
        self.low, self.waist = {}, {}          # cell -> log-odds; unknown cells are absent and treated as free
        self.rev = 0

    def bump(self, layer, k, d):
        old = layer.get(k, 0.0)
        new = max(-FULL, min(FULL, old + d))
        layer[k] = new
        if (old > SOLID) != (new > SOLID):
            self.rev += 1

    def ray(self, x, y, c, s, r, hit):
        k = None
        for i in range(int(max(0.0, r - 0.06) / CELL)):
            n = key(x + c * CELL * i, y + s * CELL * i)
            if n != k and n in self.waist:                       # unknown is already free: only known cells need clearing
                self.bump(self.waist, n, -0.35)
            k = n
        if hit:
            self.bump(self.waist, key(x + c * r, y + s * r), 0.9)

    def disc(self, layer, x, y, r, d):
        n = int(r / CELL) + 1
        i0, j0 = key(x, y)
        for i in range(i0 - n, i0 + n + 1):
            for j in range(j0 - n, j0 + n + 1):
                if math.hypot((i + 0.5) * CELL - x, (j + 0.5) * CELL - y) <= r:
                    self.bump(layer, (i, j), d)

    def solid(self):
        return [k for L in (self.low, self.waist) for k, v in L.items() if v > SOLID]


class Search:
    """A* on 10 cm cells, a slice at a time. Inflated cells are dear, never forbidden: the body can always back out."""
    C = 0.10

    def __init__(self, solid, start, goal):
        self.start, self.goal, self.path = start, goal, None
        n = int(BODY / self.C) + 1
        self.cost = cost = {}
        for i, j in solid:
            x, y = (i + 0.5) * CELL, (j + 0.5) * CELL
            a, b = key(x, y, self.C)
            for p in range(a - n, a + n + 1):
                for q in range(b - n, b + n + 1):
                    d = math.hypot((p + 0.5) * self.C - x, (q + 0.5) * self.C - y)
                    if d < BODY + 0.04:
                        cost[p, q] = max(cost.get((p, q), 0.0), 40.0 if d < 0.10 else 12.0)
        self.s, self.g = key(*start, self.C), key(*goal, self.C)
        m = 15
        self.box = (min(self.s[0], self.g[0]) - m, max(self.s[0], self.g[0]) + m, min(self.s[1], self.g[1]) - m, max(self.s[1], self.g[1]) + m)
        self.heap, self.best, self.back = [(0.0, 0.0, self.s)], {self.s: 0.0}, {}

    def work(self, n=SLICE):
        x0, x1, y0, y1 = self.box
        g = self.g
        while self.heap and n and self.path is None:
            n -= 1
            _, d, k = heapq.heappop(self.heap)
            if k == g:
                self.path = self._trace()
                break
            if d > self.best[k] + 1e-9:
                continue
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    m = (k[0] + i, k[1] + j)
                    if m == k or not (x0 <= m[0] <= x1 and y0 <= m[1] <= y1):
                        continue
                    e = d + (1.0 if i == 0 or j == 0 else 1.41421) * (1.0 + self.cost.get(m, 0.0))
                    if e < self.best.get(m, 1e18):
                        self.best[m], self.back[m] = e, k
                        h = math.hypot(m[0] - g[0], m[1] - g[1])
                        heapq.heappush(self.heap, (e + h, e, m))
        if self.path is None and not self.heap:
            self.path = [self.goal]
        return self.path

    def dear(self, a, b):
        """worst cell cost along a segment"""
        n = max(1, int(math.dist(a, b) / 0.05))
        return max(self.cost.get(key(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, self.C), 0.0) for i in range(n + 1))

    def _trace(self):
        k, P = self.g, []
        while k != self.s:
            P.append(((k[0] + 0.5) * self.C, (k[1] + 0.5) * self.C))
            k = self.back[k]
        P = [self.start] + P[::-1]
        P[-1] = self.goal
        dear = [self.cost.get(key(*p, self.C), 0.0) for p in P]
        out, i = [], 0
        while i < len(P) - 1:                                   # pull the string tight where the shortcut costs nothing extra
            j = i + 1
            while j + 1 < len(P) and self.dear(P[i], P[j + 1]) <= max(dear[i:j + 2]):
                j += 1
            out.append(P[j])
            i = j
        return out


class ArmContact:
    """One arm: is it pushing on something? Low-passed hand speed relative to the pelvis + joint tracking error, debounced."""
    LP = 0.18              # ~10 ms at 500 Hz

    def __init__(self, first):
        self.J, self.prev, self.v, self.fast, self.on, self.off, self.hit = range(first, first + 7), None, 0.0, 0.0, 0, 0, False

    def update(self, q, want, live, hand, pelvis):
        rel = (hand[0] - pelvis[0], hand[1] - pelvis[1], hand[2] - pelvis[2])
        raw = math.dist(rel, self.prev) / 0.002 if self.prev else 0.0
        self.prev = rel
        self.v += self.LP * (min(raw, 5.0) - self.v)
        self.fast = max(self.v, self.fast * 0.96)              # how fast it was moving over the last ~50 ms
        miss = max(abs(want[j] - q[j]) for j in self.J) if live else 0.0
        push = (miss > 0.16 and self.v < 0.10) or (miss > 0.10 and self.fast > 0.25 and self.v < 0.4 * self.fast)
        self.on = self.on + 1 if push else 0
        self.off = 0 if push or miss > 0.08 else self.off + 1
        if self.on >= 8:
            self.hit = True
        elif self.off >= 20:
            self.hit = False
        return self.hit


class ArmContactDetector:
    def __init__(self):
        self.reset()

    def reset(self):
        self.left, self.right, self.l, self.r = ArmContact(15), ArmContact(22), False, False

    def observe(self, state):
        b, a, q = state["body"], state.get("applied") or {}, state["motors"]["q"]
        want, kp = a.get("q") or q, a.get("kp") or ()
        live = bool(a.get("active")) and len(want) == len(q) and len(kp) == len(q)
        self.l = self.left.update(q, want, live and kp[15] > 1.0, b["l_hand"], b["pelvis_pos"])
        self.r = self.right.update(q, want, live and kp[22] > 1.0, b["r_hand"], b["pelvis_pos"])


class Obstacles:
    def __init__(self, ctx=None):
        self.contact, self.seq = ArmContactDetector(), None
        self.reset()

    def reset(self, reason="episode"):
        if reason == "episode":
            self.grid, self.treads, self.job, self.tag = Grid(), deque(maxlen=200), None, None
        self.contact.reset()

    def propose(self, state):
        return None

    def observe(self, state):
        self.contact.observe(state)
        state.setdefault("derived", {})["arm_contact"] = [self.contact.l, self.contact.r]
        b, seq = state["body"], (state.get("retina") or {}).get("seq", state.get("tick", 0) // 50)
        p = b["pelvis_pos"]
        if seq != self.seq:                                       # the ring is refreshed together with the camera, at 10 Hz
            self.seq = seq
            ring = (state.get("spatial") or {}).get("clearance_8")
            if ring and p[2] > 0.60 and b.get("upright", 0) > 0.93:
                for k, r in enumerate(ring):
                    self.grid.ray(p[0], p[1], math.cos(k * math.pi / 4), math.sin(k * math.pi / 4), r, r < 2.95)
        elif state.get("tick", 0) % 25 == 0 and b.get("upright", 0) > 0.97:
            for f, load in ((b["l_foot"], b["foot_fn"][0]), (b["r_foot"], b["foot_fn"][1])):
                if load > 150 and f[2] < 0.045 and math.hypot(f[0] - p[0], f[1] - p[1]) < 0.30:
                    self.tread(f[0], f[1])

    def tread(self, x, y):
        """a planted, loaded foot proves this floor is free"""
        k = key(x, y)
        if not self.treads or self.treads[-1][2] != k:
            self.treads.append((x, y, k))
        if self.grid.low:
            self.grid.disc(self.grid.low, x, y, 0.10, -1.0)

    def snag(self, x, y, ux, uy, ahead=0.18, deep=0.30, wide=0.50):
        """the swing foot was stopped: something low stands ahead of it. Floor trodden before stays free."""
        n = math.hypot(ux, uy) or 1.0
        ux, uy, cells = ux / n, uy / n, set()
        for i in range(int(deep / 0.025) + 1):
            for j in range(int(wide / 0.025) + 1):
                a, s = ahead + i * 0.025, j * 0.025 - wide / 2
                cells.add(key(x + ux * a - uy * s, y + uy * a + ux * s))
        for k in cells:
            cx, cy = (k[0] + 0.5) * CELL, (k[1] + 0.5) * CELL
            if all(math.hypot(cx - tx, cy - ty) > 0.12 for tx, ty, _ in self.treads):
                self.grid.bump(self.grid.low, k, 1.6)

    def clear(self, a, b, ends=0.30):
        """is the straight walk free? Contact range around both ends is the caller's business (counters are meant to be close)."""
        L = math.dist(a, b)
        if L < 1e-6:
            return True
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        for i, j in self.grid.solid():
            dx, dy = (i + 0.5) * CELL - a[0], (j + 0.5) * CELL - a[1]
            s = dx * ux + dy * uy
            if ends < s < L - ends and abs(dy * ux - dx * uy) < BODY:
                return False
        return True

    def walled(self, start, goal, half=0.16, least=2):
        """has the waist ring already seen furniture on the way to `goal`, or where the body would stand there?"""
        L, n = math.dist(start, goal), 0
        ux, uy = ((goal[0] - start[0]) / L, (goal[1] - start[1]) / L) if L > 1e-6 else (1.0, 0.0)
        for (i, j), v in self.grid.waist.items():
            if v > SOLID:
                dx, dy = (i + 0.5) * CELL - start[0], (j + 0.5) * CELL - start[1]
                s = dx * ux + dy * uy
                if s > 0.0 and math.hypot(s - min(s, L), dy * ux - dx * uy) < half:      # what stands beside or behind us is no obstacle to leaving
                    n += 1
        return n >= least

    def route(self, start, goal):
        tag = (self.grid.rev, key(*start, 0.2), key(*goal, 0.05))
        if self.job is None or tag != self.tag:
            if self.clear(start, goal):
                self.job = None
                return [goal]
            if self.job is None or self.job.path is not None or tag[2] != self.tag[2]:
                self.job, self.tag = Search(self.grid.solid(), start, goal), tag
        return self.job.work()
