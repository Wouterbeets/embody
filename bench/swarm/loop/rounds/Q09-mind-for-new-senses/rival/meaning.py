"""Read telemetry whose names, nesting and units have changed, by what each number must mean.

The body doesn't change when its firmware does. So in the first message of an unknown format, every field must
  1. continue the last reading that was understood,
  2. be the integral of its speed, if it is a position or an angle, and
  3. be about as noisy as before.
Every pairing of a new number with a known quantity gets a cost from these three, and the cheapest one-to-one assignment
wins. It is made again as evidence grows, so a slip in the first tick is repaired a few ticks later.

Four things were added for changes that are more than a new label:
  - a quaternion, in any order, sign and scale, is turned into roll, pitch and yaw before anything else (_find_quaternion);
  - a quantity whose name is gone is cheap to call missing, and is carried on from its partner (_carry);
  - a message with the old names whose numbers break with their past is read like an unknown format, so its units are found again;
  - the first message of all is compared with the pose in which every trial starts, with names as a hint (names.py).
"""
import math

import numpy as np

from names import suggest
from tilt import rates

DT = .002
DOUBT = 25                                      # ticks in which a reading that jumps too far is not used
PATIENCE = 5                                    # but after this many refusals in a row it is believed after all
STRAY = 8.                                      # a number that doesn't sit with the others of its kind needs evidence
KEEP = 250                                      # ticks of evidence
AGAIN = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 25, 40, 60, 90, 130, 180, 250)      # when the assignment is made again
LENGTH = (1., 100., 1000., 1 / .3048)           # units per metre: m, cm, mm, ft
ANGLE = (1., 180 / math.pi, 1000., .5 / math.pi)                    # units per radian: rad, deg, mrad, turns
FAR = 40.                                       # most that one piece of evidence can count against a pairing
MISSING = 120.                                  # cost of leaving a quantity unread. At 60 it drops fields that are there
GONE = 8.                                       # the same for a quantity whose name is no longer there
OTHER = 40.                                     # cost of pairing a quantity with a number that has another quantity's name
ALONE = 15.                                     # cost of a position or speed whose partner is missing
STAND = [0., 0., .914, 0., 0., 0.] + [0., 0., -.12, .24, -.12, 0.] * 2       # the pose in which every trial starts
FLIP = 6.                                       # a changed sign needs evidence

# Each position with its speed. The first half of STATE are positions, the second half their speeds.
POS = ["x", "y", "z", "roll", "pitch", "yaw"] + [("q", i) for i in range(12)]
VEL = ["vx", "vy", "vz", "wx", "wy", "wz"] + [("dq", i) for i in range(12)]
N = len(POS)
GROUPS = ((slice(0, 3), LENGTH), (slice(3, 6), ANGLE), (slice(6, 18), ANGLE))
FLOOR = np.array([.002] * 3 + [.004] * 3 + [.003] * 12 + [.008] * 3 + [.015] * 15)      # noise of a healthy sensor


def get(s, k):
    return s[k] if isinstance(k, str) else s[k[0]][k[1]]


def name(k):
    return k if isinstance(k, str) else f"{k[0]}{k[1]}"


def native(s):
    """True for a complete message in the format the body was built for."""
    try:
        return all(isinstance(get(s, k), (int, float)) for k in POS + VEL) and len(s["q"]) == len(s["dq"]) == 12 and {"contact", "goal", "status"} <= set(s)
    except (KeyError, IndexError, TypeError):
        return False


def flatten(x, path=()):
    """Every number in a message with its path. Text is not a number, except text that spells one."""
    if isinstance(x, dict):
        for k in x:
            yield from flatten(x[k], path + (k,))
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            yield from flatten(v, path + (i,))
    else:
        try:
            v = float(x)
        except (TypeError, ValueError):
            v = math.nan
        yield path, v


def assign(cost):
    """Cheapest one-to-one assignment of rows to columns (Hungarian method); needs rows <= columns."""
    n, m = cost.shape
    u, v, owner = np.zeros(n + 1), np.zeros(m + 1), np.zeros(m + 1, int)
    full = np.zeros((n + 1, m + 1))
    full[1:, 1:] = cost
    for i in range(1, n + 1):
        owner[0], j0 = i, 0
        least, used, way = np.full(m + 1, np.inf), np.zeros(m + 1, bool), np.zeros(m + 1, int)
        while True:
            used[j0] = True
            now = full[owner[j0]] - u[owner[j0]] - v
            better = ~used & (now < least)
            least[better], way[better] = now[better], j0
            j1 = int(np.argmin(np.where(used, np.inf, least)))
            step = least[j1]
            u[owner[used]] += step
            v[used] -= step
            least[~used] -= step
            j0 = j1
            if owner[j0] == 0:
                break
        while j0:
            owner[j0] = owner[way[j0]]
            j0 = way[j0]
    out = np.zeros(n, int)
    for j in range(1, m + 1):
        if owner[j]:
            out[owner[j] - 1] = j - 1
    return out


def euler(q, sign=1):
    """Roll, pitch, yaw of a quaternion w, x, y, z of any length. sign -1 reads its inverse."""
    n = math.sqrt(sum(v * v for v in q)) or 1.
    w, x, y, z = (v / n for v in q)
    x, y, z = sign * x, sign * y, sign * z
    return (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)), math.asin(max(-1., min(1., 2 * (w * y - z * x)))),
            math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


class Meaning:
    def __init__(self):
        self.shape = None                       # paths of the format in use
        self.known = True                       # True while messages come in the format the body was built for
        self.pos = self.vel = None              # smoothed last state
        self.push = np.zeros(N)                 # how much each speed changes per tick
        self.wobble = FLOOR * 1.5               # usual change of each quantity from tick to tick
        self.miss = FLOOR * 1.5                 # usual error of guessing the next reading
        self.last = None
        self.foreign = False                    # True once a message with the right names had impossible numbers
        self.quat = None
        self.est = None                         # smoothed positions and speeds for what has no source
        self.unread, self.cost = [], 0.
        self.broke, self.tick = {}, 0           # quantities that jumped as no body can, in a message that looked normal

    def read(self, raw):
        """One message in, the body's own format out."""
        self.tick += 1
        if native(raw) and not self.foreign:
            self._watch(raw)
            self.foreign = bool(self.broke)
        if native(raw) and not self.foreign:
            self.known = True
            self._learn(raw)
            return raw
        if self.pos is None:                    # every trial starts in the same pose
            self.pos, self.vel = np.array(STAND), np.zeros(N)
            self.last, self.contact, self.goal, self.status = np.concatenate([self.pos, self.vel]), [1, 1], None, "ok"
        leaves = list(flatten(raw))
        full = tuple(p for p, _ in leaves)
        if self.known or full != self.full:
            self.full = full
            self._find_quaternion(leaves)
        leaves = self._open_quaternion(leaves)
        shape = tuple(p for p, _ in leaves)
        now = np.array([v for _, v in leaves])
        if self.known or shape != self.shape:
            self._begin(shape, now)
        self.rows.append(now)
        self.rows = self.rows[:KEEP]
        self.count += 1
        self.lean = max(self.lean, np.abs(self.pos[3:5]).max())
        self.turned += DT * np.abs(self.vel[3:6]).max()
        if self.count in AGAIN:
            self._solve()
        s = self._translate(now)
        self._learn(s, s["status"] == "ok")
        return s

    # ---- what is known about the body

    def _watch(self, s):
        """Note every number that breaks with its own past though its name is the same. Nothing is repaired here."""
        if self.pos is None or s["status"] != "ok" or self.status != "ok":
            return
        now, guess = np.array([get(s, k) for k in POS + VEL], float), self._guess()
        limit = np.maximum(np.repeat([.1, 8.], N), 12 * self.miss)
        off = now - guess
        off[5] = (off[5] + math.pi) % (2 * math.pi) - math.pi       # heading may pass from pi to -pi
        for c in np.flatnonzero(np.abs(off) > limit):
            self.broke.setdefault(name((POS + VEL)[c]), {"tick": self.tick, "expected": round(float(guess[c]), 3), "got": round(float(now[c]), 3)})

    def _learn(self, s, moving=True):
        pos, vel = (np.array([get(s, k) for k in ks], float) for ks in (POS, VEL))
        if self.pos is None or not moving or np.abs(pos - self.pos).max() > .3:
            self.pos, self.vel, self.push = pos, vel, np.zeros(N)
        else:
            guess = self._guess()
            off = np.concatenate([pos, vel]) - guess
            change = np.concatenate([pos, vel]) - self.last
            self.pos = guess[:N] + .15 * off[:N]
            self.vel, self.push = guess[N:] + .6 * off[N:], self.push + .2 * off[N:]
            self.wobble = np.maximum(FLOOR, np.sqrt(.98 * self.wobble ** 2 + .02 * change ** 2))
            self.miss = np.maximum(FLOOR, np.sqrt(.98 * self.miss ** 2 + .02 * off ** 2))
        self.last = np.concatenate([pos, vel])
        self.contact, self.goal, self.status = list(s["contact"]), list(s["goal"]), s["status"]

    def _guess(self):
        """The next reading if nothing sudden happens."""
        vel = self.vel + self.push
        return np.concatenate([self.pos + DT * vel, vel])

    # ---- a quaternion

    def _find_quaternion(self, leaves):
        """Four numbers side by side whose length is 1, 1000 or a power of 2, in the order that continues the last angles."""
        self.quat, homes, least = None, {}, .15
        for i, (p, v) in enumerate(leaves):
            if math.isfinite(v):
                homes.setdefault(p[:-1], []).append(i)
        want = self._guess()[3:6]
        for ids in homes.values():
            size = math.sqrt(sum(leaves[i][1] ** 2 for i in ids))
            if len(ids) != 4 or not any(abs(size / k - 1) < .003 for k in [1, 1000, 10000, *(2 ** n - d for n in range(7, 32) for d in (0, 1))]):
                continue
            for order in ((0, 1, 2, 3), (3, 0, 1, 2)):
                for sign in (1, -1):                # -1: the turn is told the other way round
                    pick = [ids[o] for o in order]
                    off = np.abs((np.array(euler([leaves[i][1] for i in pick], sign)) - want + math.pi) % (2 * math.pi) - math.pi).max()
                    if off < least - .01:
                        least, self.quat = off, (pick, sign)

    def _open_quaternion(self, leaves):
        if not self.quat:
            return leaves
        pick, sign = self.quat
        angles = euler([leaves[i][1] for i in pick], sign)
        return [x for i, x in enumerate(leaves) if i not in pick] + [((k,), v) for k, v in zip(("roll", "pitch", "yaw"), angles)]

    # ---- a new format

    def _begin(self, shape, now):
        self.shape, self.known, self.rows, self.count = shape, False, [], 0
        self.first, self.goal0, self.contact0 = self._guess(), self.goal, self.contact
        self.wobble0, self.miss0, self.down = self.wobble.copy(), self.miss.copy(), self.status != "ok"
        self.believed = np.full(2 * N, -2)      # which number each quantity was read from, a tick ago
        self.unsure = np.zeros(2 * N)           # ticks since each quantity was last believed
        self.est, self.was = None, "ok"
        keys = POS + VEL
        hints = [suggest(p) for p in shape]
        for i, h in enumerate(hints):               # two numbers with one name: the name says nothing
            if h is not None and (hints.count(h) > 1 or not math.isfinite(now[i])):
                hints[i] = None
        self.hint = {h: i for i, h in enumerate(hints) if h is not None}
        self.named = np.array([self.hint.get(k, -1) for k in keys])
        if (self.named >= 0).sum() < N:             # too few names to trust any
            self.named[:] = -1
            self.hint = {}
        self.lean, self.turned = 0., 0.         # largest tilt, and angle turned, since the new format came

    def _solve(self):
        rows = np.array(self.rows)
        ok = np.isfinite(rows).all(0)
        ids = np.flatnonzero(ok)
        L = rows[:, ids]                        # ticks x numbers
        k, m = L.shape
        path = DT * np.cumsum(L, 0)             # integral of every number since the last understood tick
        spread = np.sqrt(np.mean(np.diff(L, axis=0) ** 2, 0)) if k >= 8 else None
        signs = np.array([1., -1.])
        # While the body leans, turning about one axis also changes the other angles, by about lean times turn.
        mixing = self.lean * self.turned if k > 1 else 0.

        def pair(units_p, units_v, group):
            """Costs for one group and one choice of units: number a is the position, number b its speed."""
            ks = np.arange(N)[group]
            A, B = L / units_p, path / units_v
            # start[a, b, sign of b relative to a]: where a must have begun if b is its speed
            ma, mb = A.mean(0), B.mean(0)
            va, vb = A.var(0), B.var(0)
            cov = (A - ma).T @ (B - mb) / k
            sd = FLOOR[ks[0]] * (1 if ks[0] != 3 else 2)            # tilt rates are only nearly the gyro's
            slack = (.02 * DT * k) ** 2 + (mixing ** 2 if ks[0] == 3 else 0)
            fit = np.minimum(FAR, np.stack([k * np.maximum(0, va[:, None] + vb[None] - 2 * g * cov) / (sd ** 2 + slack) / 4 for g in signs]))
            begin = np.stack([ma[:, None] - g * mb[None] for g in signs])        # g, a, b
            return ks, fit, begin

        def quantity(ks, units, half):
            """Cost of each number (with either sign) as each quantity, from its first value and its noise."""
            q = ks + half * N
            first = L[0] / units
            want, tol = self.first[q], self.miss0[q] * 1.2
            near = np.stack([np.minimum(FAR, ((g * first[:, None] - want) / tol) ** 2) for g in signs])       # g, a, i
            if spread is not None:
                ratio = np.log(np.maximum(spread, 1e-9)[:, None] / units / self.wobble0[q])
                near = near + np.minimum(FAR / 2, 2 * ratio ** 2)
            near[1] += FLIP
            has = self.named[q] >= 0
            theirs = np.isin(ids, list(self.hint.values()))                 # numbers that carry the name of something
            return near + np.where((has[None] | theirs[:, None]) & (ids[:, None] != self.named[q][None]), OTHER, 0.)[None]

        start = self.first[:N] - DT * self.first[N:]        # positions at the last understood tick
        big = np.full((2 * N, m), 4 * FAR)
        single = big.copy()
        parts, stray = [], np.zeros((len(GROUPS), 2, m))
        for again in (False, True):
            if again:
                stray = self._strays(ids, pick, m)
                parts = []
            for g, (group, units) in enumerate(GROUPS):
                best = None
                for up in units:
                    for uv in units:
                        ks, fit, begin = pair(up, uv, group)
                        cp, cv = quantity(ks, up, 0) + stray[g, 0][:, None], quantity(ks, uv, 1) + stray[g, 1][:, None]
                        tol = FLOOR[ks[0]] / math.sqrt(min(k, 12)) + .0015
                        # total[i, sign a, sign b, a, b]
                        total = np.empty((len(ks), 2, 2, m, m))
                        for i, c in enumerate(ks):
                            for ga in (0, 1):
                                for gb in (0, 1):
                                    rel = 0 if ga == gb else 1
                                    miss = np.minimum(FAR, ((signs[ga] * begin[rel] - start[c]) / tol) ** 2)
                                    total[i, ga, gb] = miss + fit[rel] + cp[ga][:, i][:, None] + cv[gb][:, i][None]
                                    total[i, ga, gb][np.arange(m), np.arange(m)] = 9 * FAR
                        price = np.minimum(total.reshape(len(ks), -1).min(1), MISSING).sum() + 2 * ((up != units[0]) + (uv != units[0]))
                        if best is None or price < best[0]:
                            best = price, up, uv, total
                parts.append((np.arange(N)[group], *best[1:]))
                for half, u in ((0, best[1]), (1, best[2])):
                    ks = np.arange(N)[group]
                    single[ks + half * N] = (quantity(ks, u, half) + stray[g, half][:, None]).min(0).T + ALONE
            # Alternate: positions given the speeds, then speeds given the positions, all quantities competing for numbers.
            cost = big.copy()
            for ks, _, _, total in parts:
                for i, c in enumerate(ks):
                    cost[c] = total[i].min((0, 1)).min(1)
                    cost[N + c] = total[i].min((0, 1)).min(0)
            nameless = m - np.isin(ids, list(self.hint.values())).sum()
            gone = (self.named < 0) & (self.named >= 0).any() & (nameless < (self.named < 0).sum())
            spare = np.where(gone, GONE, MISSING)[:, None].repeat(2 * N, 1)
            pick = assign(np.hstack([cost, spare]))
            for _ in range(6):
                cost = big.copy()
                for ks, _, _, total in parts:
                    for i, c in enumerate(ks):
                        a, b = pick[c], pick[N + c]
                        t = total[i].min((0, 1))
                        cost[c] = t[:, b] if b < m else np.minimum(t.min(1), single[c])
                        cost[N + c] = t[a] if a < m else np.minimum(t.min(0), single[N + c])
                new = assign(np.hstack([cost, spare]))
                if (new == pick).all():
                    break
                pick = new
        self.cost = float(np.hstack([cost, spare])[np.arange(2 * N), pick].sum() / 2)
        self.where, self.scale = np.full(2 * N, -1), np.ones(2 * N)
        for ks, up, uv, total in parts:
            for i, c in enumerate(ks):
                a, b = pick[c], pick[N + c]
                t = total[i][:, :, a if a < m else slice(None), b if b < m else slice(None)].reshape(2, 2, -1).min(2)
                ga, gb = np.unravel_index(int(t.argmin()), (2, 2))
                if a < m:
                    self.where[c], self.scale[c] = ids[a], signs[ga] / up
                if b < m:
                    self.where[N + c], self.scale[N + c] = ids[b], signs[gb] / uv
        self.unread = [(POS + VEL)[c] for c in range(2 * N) if self.where[c] < 0]
        self._solve_rest(rows, set(self.where.tolist()))

    def _strays(self, ids, pick, m):
        """Numbers of one kind usually sit side by side: in one list, or under the same key of many parts. Where most of a kind
        were found together, a number from elsewhere costs extra. Only the nesting is used, never a name."""
        homes = [[(d, p[:d] + p[d + 1:]) for d in range(len(p))] for p in (self.shape[i] for i in ids)]
        out = np.zeros((len(GROUPS), 2, m))
        for g, (group, _) in enumerate(GROUPS):
            for half in (0, 1):
                found = [a for a in pick[np.arange(N)[group] + half * N] if a < m]
                votes = {}
                for a in found:
                    for h in homes[a]:
                        votes[h] = votes.get(h, 0) + 1
                size = {h: sum(h in x for x in homes) for h in votes}
                if votes:
                    home = max(votes, key=lambda h: (votes[h], -size[h]))
                    if 2 * votes[home] > len(found):
                        out[g, half] = [0. if home in x else STRAY for x in homes]
        return out

    def _solve_rest(self, rows, taken):
        """The goal is the pair of numbers that still equals the old goal. The feet are the two on-off numbers left."""
        free = [i for i in range(rows.shape[1]) if i not in taken and np.isfinite(rows[:, i]).all()]
        self.goal_at = []
        if self.goal0 is None:
            self._first_goal(rows, free)
        for g in self.goal0 or ():
            hits = [(abs(rows[0, i] / u - g), i, u) for i in free for u in LENGTH if i not in [h[1] for h in self.goal_at]]
            good = [h for h in hits if h[0] < .006]
            if good:
                self.goal_at.append(min(good, key=lambda h: h[0]))
        gone = {h[1] for h in self.goal_at}
        onoff = [i for i in free if i not in gone and np.isin(rows[:, i], (0., 1.)).all()]
        height = np.array([self._feet_height(r) for r in rows])
        lower = height[:, 0] - height[:, 1]     # below zero: the left foot is lower, so it is the one that touches
        best = None
        for a in onoff:
            for b in onoff:
                if a != b:
                    # a constant pair says nothing, so agreement with the leg angles is what counts
                    fit = -np.sum((rows[:, a] - rows[:, b]) * np.clip(lower / .02, -1, 1))
                    fit += 2. * ((rows[0, a] == self.contact0[0]) + (rows[0, b] == self.contact0[1]))
                    if best is None or fit > best[0]:
                        best = fit, a, b
        self.feet_at = best[1:] if best else None
        named = [self.hint.get(("contact", i)) for i in (0, 1)]
        if None not in named:
            self.feet_at = named

    def _first_goal(self, rows, free):
        """Without an old goal: the pair with that name, or two constant numbers side by side that aren't switches. Its unit is that of the position."""
        pair = [self.hint.get(("goal", i)) for i in (0, 1)]
        if None in pair:
            still = [i for i in free if np.ptp(rows[:, i]) == 0 and rows[0, i] not in (0., 1.)]
            homes = {}
            for i in still:
                homes.setdefault(self.shape[i][:-1], []).append(i)
            pair = next((sorted(h, key=lambda i: -abs(rows[0, i])) for h in homes.values() if len(h) == 2), None)
        if pair:
            unit = 1 / abs(self.scale[2])
            self.goal_at = [(0., i, unit) for i in pair]

    def _value(self, row, c):
        i = self.where[c]
        return row[i] * self.scale[c] if i >= 0 else math.nan

    def _feet_height(self, row):
        roll, pitch = self._value(row, 3), self._value(row, 4)
        out = []
        for side, o in ((1, 6), (-1, 12)):
            hr, hp, kn = (self._value(row, o + j) for j in (1, 2, 3))
            x, down = .4 * (math.sin(hp) + math.sin(hp + kn)), .4 * (math.cos(hp) + math.cos(hp + kn))
            y = side * .105 + down * math.sin(hr)
            # the body leans by pitch (forward sinks) and roll (left rises)
            h = x * math.sin(pitch) + y * math.sin(roll) - down * math.cos(hr) * math.cos(pitch) * math.cos(roll)
            out.append(h if math.isfinite(h) else 0.)
        return out

    def _carry(self, pos, vel):
        """A missing speed follows from its position, a missing position from its speed."""
        no_pos, no_vel = np.isnan(pos), np.isnan(vel)
        if not (no_pos | no_vel).any():
            return pos, vel
        if self.est is None:
            self.est = self.first[:N] - DT * self.first[N:], self.first[N:].copy()
            self.turn = None
        p, v = self.est
        if self.was == "down" and self.status == "ok":      # somebody stood the robot up, which no speed shows
            p, v, self.turn = np.where(no_pos & (np.arange(N) != 5) & (np.arange(N) > 1), STAND, p), np.zeros(N), None
        self.was = self.status
        speed = np.where(no_vel, v, vel)
        turn = speed.copy()
        w, (roll, pitch) = speed[3:6], p[3:5]
        turn[3:5] = rates(roll, pitch, *w)
        turn[5] = (math.sin(roll) * w[1] + math.cos(roll) * w[2]) / math.cos(max(-1.2, min(1.2, pitch)))
        guess = p + DT * (turn if self.turn is None else (turn + self.turn) / 2)
        self.turn = turn
        off = np.where(no_pos, 0., pos - guess)
        off[5] = (off[5] + math.pi) % (2 * math.pi) - math.pi
        both = no_pos & no_vel
        self.est = np.where(no_pos, guess, guess + .3 * off), np.where(both, 0., np.where(no_vel, speed + .05 * off / DT, vel))
        return np.where(no_pos, self.est[0], pos), np.where(no_vel, self.est[1], vel)

    def _translate(self, row):
        """Numbers to the body's own format. What can't be read is carried on from what can."""
        pos, vel = (np.array([self._value(row, c + h) for c in range(N)]) for h in (0, N))
        pos, vel = self._carry(pos, vel)
        if self.count <= DOUBT:                 # a wrong pairing shows as a jump: carry on without that reading
            guess = self._guess()
            jump = np.abs(np.concatenate([pos, vel]) - guess) > 6 * self.miss0 * (1 + self.unsure)
            # A number that was believed a tick ago may jump: a heel strike does that to every joint at once.
            jump &= (self.unsure < PATIENCE) & (self.believed != self.where)
            self.unsure = np.where(jump, self.unsure + 1, 0)
            self.believed = np.where(jump, -2, self.where)
            self.push = self.push * np.where(jump[N:], .7, 1.)      # don't run away on an old guess
            pos, vel = np.where(jump[:N], guess[:N], pos), np.where(jump[N:], guess[N:], vel)
        # A robot that lies on the floor is down, whatever word the firmware uses for it.
        lying = pos[2] < .52 or abs(pos[3]) > 1.05 or abs(pos[4]) > 1.05
        if lying:
            self.down = True
        elif self.down and pos[2] > .85 and abs(pos[3]) < .3 and abs(pos[4]) < .3 and np.abs(pos[6:]).max() < .6:
            self.down = False
        if self.feet_at:
            contact = [int(row[i]) for i in self.feet_at]
        else:
            h = self._feet_height(row)
            contact = [int(pos[2] + v < .08) for v in h]
        goal = [row[h[1]] / h[2] for h in self.goal_at] if len(self.goal_at) == 2 else self.goal
        if goal is None or not all(map(math.isfinite, goal)):
            goal = self.goal or [pos[0] + 3 * math.cos(pos[5]), pos[1] + 3 * math.sin(pos[5])]
        s = {k: float(v) for k, v in zip(POS[:6] + VEL[:6], [*pos[:6], *vel[:6]])}
        s.update(q=[float(v) for v in pos[6:]], dq=[float(v) for v in vel[6:]], contact=contact, goal=list(goal),
                 status="down" if self.down else "ok")
        return s
