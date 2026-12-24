"""What is around me? Floor, counter fronts and heights, free floor, things in the way. Built from where.py's placed lidar frames.

    room = Room()
    room.tick(state, where)                 # every state line, after where.tick(state)
    room.fronts                             # list of Front: worktop edges, islands, with height
    room.obstacles()                        # list of dicts: middle, lo, hi, height, seen (tick)
    room.gap(p, low=0.06, high=1.3)         # metres from a floor point to the nearest thing in that height range (at most 1.5)
    room.ahead(p, heading, width=0.6)       # metres a body of that width can go straight on before it meets something
    room.known(p)                           # has the floor there been seen?
    room.yaw                                # direction of the room's walls, modulo 90 degrees

Everything is in where.py's frame. Without lidar the kitchen's eight waist-high range rays fill the same map, and nothing low is seen.
"""
import math

import numpy as np

CELL, HALF, BIN, BINS = 0.05, 8.0, 0.05, 44                # m; the map is 16 m wide and 2.2 m high
SIDE = int(2 * HALF / CELL)
BANDS = ((0.06, 0.35), (0.35, 1.05), (1.05, 2.0))          # ankle, waist, head
FULL = 60.0                                                # evidence per cell is capped here, so a moved thing is forgotten


class Front:
    """A long level edge one can stand at. normal points from the furniture to the robot's side."""
    __slots__ = ("normal", "along", "offset", "ends", "height", "lip", "recess", "sigma", "rays", "tick", "raw")

    def distance(self, p):
        """How far a floor point is in front of the edge."""
        return float(self.normal @ np.asarray(p)[:2] - self.offset)

    def points(self):
        return [self.offset * self.normal + e * self.along for e in self.ends]


class Room:
    def __init__(self):
        n = SIDE * SIDE
        self.floor, self.hit, self.miss = np.zeros(n), np.zeros((3, n)), np.zeros((3, n))
        self.tall = np.zeros((n, BINS), np.float32)        # returns per 5 cm of height
        self.first = np.zeros(n, np.int64)                 # tick a cell was first called blocked
        self.yaw, self.fronts, self.last, self.count, self.ring_tick = 0.0, [], None, 0, -1
        self.keep = np.zeros((40000, 7), np.float32)       # rays that ended near worktop height
        self.kept = 0
        self._blocked = None

    # ---- input
    def tick(self, state, where):
        scan = where.scan
        if scan is not None and scan.tick != self.last:
            self.last = scan.tick
            self._scan(scan)
            self.count += 1
            if self.count % 5 == 3 and self.count > 5:
                self._axes(where.map)
                self._find()
            elif self.fronts:
                self._refine(self.fronts[self.count % len(self.fronts)], scan.tick)
        elif scan is None or state["tick"] - scan.tick > 250:
            self._ring(state, where)

    @staticmethod
    def cells(x, y):
        i, j = np.floor((x + HALF) / CELL).astype(np.int64), np.floor((y + HALF) / CELL).astype(np.int64)
        good = (i >= 0) & (i < SIDE) & (j >= 0) & (j < SIDE)
        return np.where(good, i * SIDE + j, 0), good

    def _scan(self, s):
        P, n = s.end, SIDE * SIDE
        i, good = self.cells(P[:, 0], P[:, 1])
        P, i = P[good], i[good]
        cells, z = i, P[:, 2]
        self.floor += np.bincount(i[(z < BANDS[0][0]) & (z > -0.12)], minlength=n)
        for b, (lo, hi) in enumerate(BANDS):
            self.hit[b] += np.bincount(i[(z >= lo) & (z < hi)], minlength=n)
        k = np.floor(z / BIN).astype(np.int64)
        k = np.where((z > -0.12) & (k < 0), 0, k)
        g = (k >= 0) & (k < BINS)
        np.add.at(self.tall, (i[g], k[g]), 1.0)
        # where rays passed: every third ray, a sample per cell width or so, stopping short of the end
        r, ray, o = s.reach[::3], s.ray[::3], s.start[::3]
        t = np.arange(0.25, 6.0, 0.08)
        on = t[None] < (r - 0.12)[:, None]
        a, b = np.nonzero(on)
        Q = o[a] + t[b][:, None] * ray[a]
        i, good = self.cells(Q[:, 0], Q[:, 1])
        for k, (lo, hi) in enumerate(BANDS):
            m = good & (Q[:, 2] >= lo) & (Q[:, 2] < hi)
            self.miss[k] += np.bincount(i[m], minlength=n)
        self._cap(cells)
        P, o, ray, r = s.end, s.start, s.ray, s.reach
        g = np.flatnonzero((P[:, 2] > 0.4) & (P[:, 2] < 1.25) & (r < 4.0))
        self._store(np.concatenate([o[g], ray[g], r[g, None]], 1))
        self._judge(s.tick)

    def _cap(self, cells):
        for k in range(3):
            t = self.hit[k] + self.miss[k]
            over = np.flatnonzero(t > FULL)
            f = FULL / t[over]
            self.hit[k, over] *= f
            self.miss[k, over] *= f
        over = np.flatnonzero(self.floor > FULL)
        self.floor[over] = FULL
        cells = np.unique(cells)                           # only what was just touched: the whole table takes 12 ms
        t = self.tall[cells].max(1)
        over = t > FULL
        self.tall[cells[over]] *= (FULL / t[over])[:, None]

    def _store(self, rows):
        k = (self.kept + np.arange(len(rows))) % len(self.keep)
        self.keep[k] = rows
        self.kept += len(rows)

    def _ring(self, state, where):
        """Fallback: eight level range rays 15 cm above the pelvis, every 45 degrees of the room the robot was laid down in."""
        t, ring = state["tick"], (state.get("spatial") or {}).get("clearance_8")
        if not ring or t // 50 == self.ring_tick or not where.past:
            return
        R, p = where.past[-1][1:]
        if p[2] < 0.6 or R[2, 2] < 0.9:
            return
        self.ring_tick = t // 50
        z, turn = p[2] + 0.15, where.ring_yaw if hasattr(where, "ring_yaw") else 0.0
        a = np.arange(8) * math.pi / 4 + turn
        d, u = np.array(ring, float), np.stack([np.cos(a), np.sin(a)], 1)
        b = next(k for k, (lo, hi) in enumerate(BANDS) if lo <= z < hi)
        q, near = p[:2] + d[:, None] * u, d < 2.99
        i, g = self.cells(q[near, 0], q[near, 1])
        cells = i[g]
        np.add.at(self.hit[b], i[g], 3.0)
        np.add.at(self.tall, (i[g], int(z / BIN)), 3.0)
        for k in range(8):
            s = np.arange(0.3, d[k] - 0.12, CELL)
            i, g = self.cells(p[0] + s * u[k, 0], p[1] + s * u[k, 1])
            np.add.at(self.miss[b], i[g], 1.0)
        self._cap(cells)
        self._judge(t)
        self._ring_front(p, d, u, t)

    # ---- things in the way
    def _judge(self, tick):
        """A cell is blocked in a band when enough of what the lidar saw there came back from that band."""
        ankle = (self.hit[0] >= 3) & (self.hit[0] > 0.35 * (self.hit[0] + self.floor))
        waist = (self.hit[1] >= 3) & (self.hit[1] > 0.12 * (self.hit[1] + self.miss[1]))
        head = (self.hit[2] >= 3) & (self.hit[2] > 0.12 * (self.hit[2] + self.miss[2]))
        self._blocked = np.stack([ankle, waist, head])
        self.first[(self.first == 0) & (ankle | waist)] = tick
        self.first[~(ankle | waist)] = 0

    def _mask(self, low, high):
        out = np.zeros(SIDE * SIDE, bool)
        if self._blocked is not None:
            for k, (a, b) in enumerate(BANDS):
                if low < b and high > a:
                    out |= self._blocked[k]
        return out

    def gap(self, p, low=0.06, high=1.3):
        i, j, r = int((p[0] + HALF) / CELL), int((p[1] + HALF) / CELL), int(1.5 / CELL)
        i0, j0 = max(i - r, 0), max(j - r, 0)
        a, b = np.nonzero(self._mask(low, high).reshape(SIDE, SIDE)[i0:i + r + 1, j0:j + r + 1])
        if not len(a):
            return 1.5
        x, y = np.abs((a + i0 + 0.5) * CELL - HALF - p[0]) - CELL / 2, np.abs((b + j0 + 0.5) * CELL - HALF - p[1]) - CELL / 2
        return float(min(1.5, np.sqrt(np.maximum(x, 0) ** 2 + np.maximum(y, 0) ** 2).min()))

    def ahead(self, p, heading, width=0.6, low=0.06, high=1.3):
        i = np.flatnonzero(self._mask(low, high))
        x, y = (i // SIDE + 0.5) * CELL - HALF - p[0], (i % SIDE + 0.5) * CELL - HALF - p[1]
        c, s = math.cos(heading), math.sin(heading)
        f, l = c * x + s * y, c * y - s * x
        f = f[(f > 0) & (np.abs(l) < width / 2)]
        return float(f.min() - CELL / 2) if len(f) else 5.0

    def known(self, p):
        i, g = self.cells(np.array([p[0]]), np.array([p[1]]))
        return bool(g[0] and (self.floor[i[0]] >= 2 or self._blocked[:2, i[0]].any()))

    def obstacles(self, low=0.06, high=1.05):
        """Blocked cells joined into things. A thing that touches a wall or counter is part of it."""
        mask = self._mask(low, high).reshape(SIDE, SIDE)
        out, left = [], mask.copy()
        for i, j in zip(*np.nonzero(mask)):
            if not left[i, j]:
                continue
            left[i, j], stack, got = False, [(i, j)], []
            while stack:
                a, b = stack.pop()
                got.append(a * SIDE + b)
                for c in range(max(a - 1, 0), min(a + 2, SIDE)):
                    for d in range(max(b - 1, 0), min(b + 2, SIDE)):
                        if left[c, d]:
                            left[c, d] = False
                            stack.append((c, d))
            got = np.array(got)
            if len(got) < 2:
                continue
            x, y = (got // SIDE) * CELL - HALF, (got % SIDE) * CELL - HALF
            col = self.tall[got].sum(0)
            col[0] = 0                                     # the floor around it
            up = np.cumsum(col[::-1])[::-1]
            top = np.flatnonzero(up > 0.08 * col.sum())
            lo, hi = np.array([x.min(), y.min()]), np.array([x.max(), y.max()]) + CELL
            out.append({"mid": (lo + hi) / 2, "lo": lo, "hi": hi, "height": (top[-1] + 1) * BIN if len(top) else 0.0, "cells": len(got),
                        "seen": int(self.first[got][self.first[got] > 0].min(initial=2 ** 60))})
        return out

    # ---- the room's axes
    def _axes(self, m):
        i = np.flatnonzero(m.ok & (np.abs(m.normal[:, 2]) < 0.12) & (m.w > 20))
        if len(i) < 8:
            return
        a = 4 * np.arctan2(m.normal[i, 1], m.normal[i, 0])
        c = self.yaw * 4
        for _ in range(4):
            e = (a - c + math.pi) % (2 * math.pi) - math.pi
            w = 1 / (1 + (e / 0.12) ** 2) if _ else np.ones(len(a))
            c = math.atan2((w * np.sin(a)).sum(), (w * np.cos(a)).sum()) if not _ else c + (w * e).sum() / w.sum()
        self.yaw = ((c / 4 + math.pi / 4) % (math.pi / 2)) - math.pi / 4

    # ---- worktop fronts
    def _find(self):
        """Edges of level surfaces 0.6 to 1.15 m high with floor or nothing in front, along the room's axes."""
        a, b = int(0.6 / BIN), int(1.15 / BIN)
        band = self.tall[:, a:b]
        k = band.argmax(1)
        h = (k + a + 0.5) * BIN
        n = np.arange(len(k))
        two = band[n, k] + band[n, np.minimum(k + 1, b - a - 1)] + band[n, np.maximum(k - 1, 0)]
        above = np.zeros(len(k))
        for u in range(3, 6):
            above += self.tall[n, np.minimum(k + a + u, BINS - 1)]
        top = np.flatnonzero((two >= 4) & (two > 0.6 * band.sum(1)) & (above < 0.25 * two))
        if len(top) < 20:
            return
        P = np.stack([(top // SIDE + 0.5) * CELL - HALF, (top % SIDE + 0.5) * CELL - HALF], 1)
        new = []
        for q in range(4):
            c, s = math.cos(self.yaw + q * math.pi / 2), math.sin(self.yaw + q * math.pi / 2)
            out, along = np.array([c, s]), np.array([-s, c])
            d, l = P @ out, np.floor(P @ along / CELL).astype(int)
            base = l.min()
            edge = np.full(l.max() - base + 1, -np.inf)
            # the outermost cell of each strip that has two more behind it: a lone stray cell is no worktop
            order = np.argsort(-d)
            seen = {}
            for i in order:
                seen.setdefault(l[i], []).append(d[i])
            for key, v in seen.items():
                for i in range(len(v) - 2):
                    if v[i] - v[i + 2] < 0.17:
                        edge[key - base] = v[i]
                        break
            i = 0
            while i < len(edge):
                if not np.isfinite(edge[i]):
                    i += 1
                    continue
                j, level, bad = i, [edge[i]], 0
                while j + 1 < len(edge) and bad < 4:
                    j += 1
                    if abs(edge[j] - np.median(level)) < 0.08:
                        level.append(edge[j])
                        bad = 0
                    else:
                        bad += 1
                j -= bad
                if len(level) >= 7:
                    at = float(np.median(level))
                    mid = at * out + (base + (i + j + 1) / 2) * CELL * along
                    m = (np.abs(d - at) < 0.3) & (l - base >= i) & (l - base <= j)
                    if self._open(mid, out, along, (j - i + 1) * CELL):
                        new.append((out, along, at + CELL / 2, ((base + i) * CELL, (base + j + 1) * CELL), float(np.median(h[top[m]]))))
                i = j + 1
        old, self.fronts = self.fronts, []
        for out, along, at, ends, height in new:
            f = Front()
            f.normal, f.along, f.raw, f.ends, f.offset, f.height, f.lip, f.recess, f.sigma, f.rays, f.tick = out, along, at, ends, at, height, 0.04, 0.02, 0.05, 0, 0
            for g in old:                                  # the same edge as before keeps its fitted numbers
                if g.normal @ out > 0.99 and abs(g.offset - at) < 0.12 and min(g.ends[1], ends[1]) - max(g.ends[0], ends[0]) > 0.2 and g.rays:
                    f.offset, f.height, f.lip, f.recess, f.sigma, f.rays, f.tick = g.offset, g.height, g.lip, g.recess, g.sigma, g.rays, g.tick
                    break
            self.fronts.append(f)

    def _open(self, mid, out, along, length):
        """Is there floor to stand on in front of the edge?"""
        s = np.arange(-0.5, 0.51, 0.1) * min(length, 1.5) * 0.8
        q = (mid + 0.35 * out)[None] + s[:, None] * along
        i, g = self.cells(q[:, 0], q[:, 1])
        return bool((g & ((self.floor[i] > 0) | (self.miss[1][i] > 2)) & (self.tall[i, 12:23].sum(1) < 3)).mean() > 0.4)

    def _refine(self, f, tick):
        """Fit the edge's cross-section (front, height, lip, recess below it) to the measured ranges themselves, ray by ray."""
        n = -f.normal                                      # y runs into the furniture
        m = min(self.kept, len(self.keep))
        rows = self.keep if m < len(self.keep) else np.roll(self.keep, -(self.kept % m), 0)       # oldest first
        rows = rows[:m]
        dy = rows[:, 3:5] @ n
        # choose rays by where they point, never by where they ended: that would pick the noise as well
        y0, dy = rows[:, :2] @ n + f.offset, np.maximum(dy, 1e-3)
        slope, side = rows[:, 5] / dy, rows[:, 3:5] @ f.along / dy
        z, l = rows[:, 2] - y0 * slope, rows[:, :2] @ f.along - y0 * side          # height and place at which it crosses the front
        rough = np.abs(y0 + rows[:, 6] * dy) < 0.45
        good = rough & (dy > 0.1) & (l > f.ends[0] + 0.04) & (l < f.ends[1] - 0.04) & (z < f.height + 0.15 * np.maximum(-slope, 0.05))
        some = [np.flatnonzero(good & (z > f.height - 0.10))[-4000:], np.flatnonzero(good & (z <= f.height - 0.10) & (z > f.height - 0.3))[-700:]]
        if len(some[0]) < 150:                             # the many rays that end on the cabinet below must not outvote the few on the lip
            return
        rows = rows[np.concatenate(some)].astype(float)
        o, u, r = rows[:, :3], rows[:, 3:6], rows[:, 6]
        dy, k = u[:, :2] @ n, np.arange(len(r))
        y0, z0, dy, dz, r = o[k][:, :2] @ n + f.offset, o[k, 2], dy[k], u[k, 2], r[k]
        go = y0 < -0.12
        y0, z0, dy, dz, r = y0[go], z0[go], dy[go], dz[go], r[go]
        if len(r) < 150:
            return
        s = 0.03 - 0.01 * np.clip((r - 0.2) / 9.8, 0, 1)

        def miss(x):
            return np.clip((profile(y0, z0, dy, dz, x) - r) / s, -6, 6)

        def cost(x):
            return np.log1p(miss(x) ** 2 / 6).sum()
        best = min(((cost((a, f.height + b, t, c)), (a, f.height + b, t, c)) for a in (-0.06, -0.04, -0.02, 0, 0.02, 0.04, 0.06) for b in (-0.02, 0, 0.02)
                    for t, c in ((0.04, 0.03), (0.06, 0.0))), key=lambda v: v[0])
        x, now = np.array(best[1]), best[0]
        H = np.eye(4)
        for _ in range(8):
            m = miss(x)
            w = 1 / (1 + m * m / 6)
            J = np.stack([(miss(x + d) - miss(x - d)) / 0.008 for d in np.eye(4) * 0.004], 1)
            H = (J * w[:, None]).T @ J + np.diag([1.0, 1.0, 1 / 0.03 ** 2, 1 / 0.03 ** 2])
            dx = np.linalg.solve(H, -(J * w[:, None]).T @ m - np.array([0, 0, (x[2] - 0.04) / 0.03 ** 2, (x[3] - 0.025) / 0.03 ** 2]))
            y = x + np.clip(dx, -0.02, 0.02)
            y[2], y[3] = np.clip(y[2], 0.01, 0.3), np.clip(y[3], 0.0, 0.3)
            c = cost(y)
            if c > now - 1e-3:
                break
            x, now = y, c
        g = 0.25 if f.rays else 1.0                        # each view errs its own way: average them
        f.offset, f.height, f.lip, f.recess = f.offset - g * x[0], f.height + g * (x[1] - f.height), f.lip + g * (x[2] - f.lip), f.recess + g * (x[3] - f.recess)
        f.sigma, f.rays, f.tick = float(math.sqrt(np.linalg.inv(H)[0, 0])), len(r), tick

    def _ring_front(self, p, d, u, tick):
        """Fallback: a front from the level rays, good to about the ring's own rounding. Height is unknown (nan)."""
        self.hits = getattr(self, "hits", [])
        self.hits += [(*(p[:2] + d[k] * u[k]), k) for k in range(8) if d[k] < 2.99]
        self.hits = self.hits[-1200:]
        if tick // 50 % 5:
            return
        H, out = np.array(self.hits), []
        for k in (0, 2, 4, 6):                             # the four rays that run square to walls the robot was laid down along
            n, a = -u[k], np.array([-u[k][1], u[k][0]])
            y, l = H[:, :2] @ n, H[:, :2] @ a
            h, e = np.histogram(y, np.arange(y.min(), y.max() + 0.05, 0.025))
            for i in np.argsort(-h)[:2]:
                m = np.abs(y - e[i] - 0.0125) < 0.03
                if m.sum() >= 8 and np.ptp(l[m]) > 0.25:
                    f = Front()
                    f.normal, f.along, f.offset, f.raw, f.ends, f.height, f.lip, f.recess = n, a, float(np.median(y[m])), e[i], (l[m].min(), l[m].max()), math.nan, math.nan, math.nan
                    f.sigma, f.rays, f.tick = 0.02, int(m.sum()), tick
                    out.append(f)
        self.fronts = out


def profile(y0, z0, dy, dz, x):
    """Range along rays (from y0, z0 towards dy, dz) to a worktop edge: front y, height, lip thickness, recess of the cabinet below."""
    y, h, t, c = x
    down = np.where(np.abs(dz) < 1e-6, -1e-6, dz)
    lip = (y - y0) / dy
    z = z0 + lip * dz
    top, under, back = (h - z0) / down, (h - t - z0) / down, (y + c - y0) / dy
    out = np.where(z > h, np.where((down < 0), top, 9.0), np.where(z >= h - t, lip, back))
    passed = (z < h - t) & (down > 0) & (under > lip) & (under < back)      # from below, up against the overhang
    return np.where(passed, under, out)
