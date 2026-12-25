"""Undo a change of representation: one physical quantity told by other numbers, not one new number per old number.

meaning.py can only pair single numbers. Here a small group of numbers is decoded together: the attitude as a quaternion
(any order, sign or handedness), a rotation matrix, a rotation vector, other Euler orders, or an up-vector and a heading;
velocity and gyro in another frame; the goal seen from the robot. Every candidate decoding is compared with
what the body expected to read, and it keeps being compared with the gyro afterwards, so a tie at the start is resolved
as soon as the robot moves. A message in the body's own format whose numbers continue their past passes through untouched.
"""
import itertools
import math

import numpy as np

from meaning import DT, LENGTH, POS, VEL, flatten, native

EULER = ("roll", "pitch", "yaw")
SPEED = ("vx", "vy", "vz")
GYRO = ("wx", "wy", "wz")
NEED = ("x", "y", "z") + EULER + SPEED + GYRO + ("q", "dq", "contact", "goal", "status")
SCALES = (1., 100., 1000., 1e4, 1e6, 2. ** 14, 2. ** 15, 2. ** 15 - 1, 2. ** 30, 2. ** 31 - 1)     # what "one" may be written as
ANGLES = (1., 180 / math.pi, 1000., .5 / math.pi)
GOOD = .08              # rad; a decoding this near to the expected attitude is believed at once
SIGMA = .012            # rad; usual difference between a right decoding and the gyro's opinion


# ---- rotations. R turns torso axes into world axes: R = Rz(yaw) Ry(pitch) Rx(roll)

def matrix(roll, pitch, yaw):
    sr, cr, sp, cp, sy, cy = math.sin(roll), math.cos(roll), math.sin(pitch), math.cos(pitch), math.sin(yaw), math.cos(yaw)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                     [-sp, cp * sr, cp * cr]])


def euler(R):
    return (math.atan2(R[2, 1], R[2, 2]), math.asin(max(-1., min(1., R[2, 0] * -1))), math.atan2(R[1, 0], R[0, 0]))


def from_quat(w, x, y, z):
    n = 1 / math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w * n, x * n, y * n, z * n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def from_vector(v):
    a = math.sqrt(sum(c * c for c in v))
    s = .5 if a < 1e-9 else math.sin(a / 2) / a
    return from_quat(math.cos(a / 2), *(s * c for c in v))


def angle(A, B):
    """Angle between two attitudes."""
    d = A - B
    return 2 * math.asin(min(1., math.sqrt(float((d * d).sum()) / 8)))


def unit(v):
    """The scale at which these numbers form a unit vector, or None."""
    n = math.sqrt(sum(c * c for c in v))
    return next((s for s in SCALES if abs(n / s - 1) < .02), None)


def one_axis(k, a):
    return matrix(*(a if i == k else 0. for i in range(3)))


def near(a, b):
    """Angle a, plus the whole turns that bring it nearest to b."""
    return b + (a - b + math.pi) % (2 * math.pi) - math.pi


# ---- decoders of an attitude: (numbers) -> R, or None when they cannot be that

def quaternion(order, sign):
    def f(v):
        if unit(v) is None:
            return None
        return from_quat(v[order[0]], *(g * v[o] for g, o in zip(sign, order[1:])))
    return f


def full_matrix(turned):
    def f(v):
        M = np.array(v).reshape(3, 3)
        s = unit(M[0])
        if s is None or np.abs(M @ M.T / s / s - np.eye(3)).max() > .06 or np.linalg.det(M / s) < 0:
            return None
        return M.T / s if turned else M / s
    return f


def two_axes(kind):
    def f(v):
        a, b = (v[0::2], v[1::2]) if kind == "columns, interleaved" else (v[:3], v[3:])
        s = unit(a)
        if s is None or unit(b) != s or abs(np.dot(a, b)) > .05 * s * s:
            return None
        a = np.array(a) / s
        b = np.array(b) / s
        b = b - a * (a @ b)
        M = np.array([a / math.sqrt(a @ a), b / math.sqrt(b @ b), [0, 0, 0]])
        M[2] = np.cross(M[0], M[1])
        return M if kind == "rows" else M.T
    return f


def turn_vector(u, sign):
    return lambda v: from_vector([sign * c / u for c in v])


def other_euler(order, listed, u):
    """Angles applied in another order; `listed` says how they lie in the message."""
    def f(v):
        a = dict(zip(listed, v))
        R = np.eye(3)
        for k in order:
            R = R @ one_axis(k, a[k] / u)
        return R
    return f


def own_euler(listed, sign, u):
    """The body's own angles, listed and signed in any way."""
    a, b, c = (listed.index(k) for k in range(3))
    return lambda v: matrix(sign[a] * v[a] / u, sign[b] * v[b] / u, sign[c] * v[c] / u)


QUATS = []
for _order in itertools.permutations(range(4)):
    for _sign in itertools.product((1, -1), repeat=3):
        _p = {(0, 1, 2, 3): 0., (3, 0, 1, 2): .5}.get(_order, 12.) + {(1, 1, 1): 0., (-1, -1, -1): 4.}.get(_sign, 10.)
        QUATS.append((f"quaternion {_order}{_sign}", quaternion(_order, _sign), _p))
MATRICES = [("matrix by rows", full_matrix(False), 0.), ("matrix by columns", full_matrix(True), 4.)]
AXES = [("first two " + k, two_axes(k), p) for k, p in (("columns", 0.), ("rows", 4.), ("columns, interleaved", 2.))]
TRIPLES = [(f"rotation vector /{u:.4g}{g:+d}", turn_vector(u, g), 1. + 4 * (g < 0) + (u != 1)) for u in ANGLES for g in (1, -1)]
OWN = [(f"plain angles {l}{g} /{u:.4g}", own_euler(l, g, u), {(0, 1, 2): 0., (2, 1, 0): 1.}.get(l, 5.) + 5 * g.count(-1) + (u != 1))
       for l in itertools.permutations(range(3)) for g in itertools.product((1, -1), repeat=3) for u in ANGLES]
TRIPLES += [(f"euler {o} listed {l} /{u:.4g}", other_euler(o, l, u), (0. if o == (2, 1, 0) else 6.) + (0. if l == (0, 1, 2) else 2.) + (u != 1))
            for o in itertools.permutations(range(3)) for l in ((0, 1, 2), (2, 1, 0)) for u in ANGLES]


def windows(at, leaves, size, depth=1, loose=False):
    """Groups of `size` numbers that sit together in the message."""
    homes = {}
    for i in at:
        p = leaves[i][0]
        if len(p) >= depth:
            homes.setdefault((p[:-depth], len(p)), []).append(i)
    for h in homes.values():
        if loose and len(h) <= 9:
            yield from itertools.combinations(h, size)
        else:
            for j in range(len(h) - size + 1):
                if h[j + size - 1] - h[j] == size - 1:
                    yield tuple(h[j:j + size])


# ---- frames of a velocity or a gyro

def heading(R):
    y = math.atan2(R[1, 0], R[0, 0])
    c, s = math.cos(y), math.sin(y)
    return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])


def from_rates(v, R):
    r, p, _ = euler(R)
    return np.array([v[0] - math.sin(p) * v[2], math.cos(r) * v[1] + math.sin(r) * math.cos(p) * v[2],
                     math.cos(r) * math.cos(p) * v[2] - math.sin(r) * v[1]])


SPEEDS = {"world": lambda v, R: v, "torso": lambda v, R: R @ v, "heading": lambda v, R: heading(R) @ v}
GYROS = {"torso": lambda v, R: v, "world": lambda v, R: R.T @ v, "heading": lambda v, R: R.T @ heading(R) @ v, "angle rates": from_rates}


class Frame:
    """Which frame a triple under its own name is in. The body's own frame holds until the evidence is plain."""
    SPAN = 50           # ticks over which a speed is compared with the way it made

    def __init__(self, forms, gross, slow):
        self.forms, self.own, self.use = forms, next(iter(forms)), next(iter(forms))
        self.gross, self.slow = gross, slow             # error that can't be a kick; usual error over a span
        self.cost = dict.fromkeys(forms, 0.)
        self.told, self.wait, self.changed = None, 0, False

    def read(self, v, R, guess):
        """The triple in the body's own frame. guess: what was expected, or None."""
        told = {k: f(v, R) for k, f in self.forms.items()}
        self.wait = max(0, self.wait - 1)
        if guess is not None and not self.wait:
            off = {k: float(np.linalg.norm(t - guess)) for k, t in told.items()}
            best = min(off, key=lambda k: off[k] + self.gross * (.15 if list(off).index(k) > 1 else 0.))      # rare frames need more
            if off[self.use] > self.gross and off[best] < .3 * off[self.use]:
                self.use, self.changed, self.cost = best, True, dict.fromkeys(self.forms, 0.)
        self.told = told
        return told[self.use]

    def check(self, err):
        """err: how far each form's own integral missed the way really made in a span, as a speed."""
        self.cost = {k: .8 * c + min(err[k] / self.slow, 6.) ** 2 for k, c in self.cost.items()}
        best = min(self.cost, key=self.cost.get)
        self.cost = {k: min(c, self.cost[best] + 40.) for k, c in self.cost.items()}      # so that a later change is seen soon
        if self.cost[self.use] > self.cost[best] + 25:
            self.use, self.wait = best, 25              # the expectation still comes from the old frame: let it catch up


class Forms:
    def __init__(self, meaning):
        self.meaning = meaning
        self.shape, self.plan = None, None
        self.keys = set()                               # names of the last message in the old format
        self.speed, self.gyro = Frame(SPEEDS, .3, .05), Frame(GYROS, 1.6, .1)
        self.goal_form, self.goal_raw, self.still = None, None, None      # still: the goal since it last moved on
        self.span, self.lying = None, False

    @property
    def note(self):
        out = []
        if self.plan and self.plan["attitude"]:
            out.append("attitude from " + self.plan["attitude"][0]["name"])
        for k, f in (("speed", self.speed), ("gyro", self.gyro)):
            if f.use != f.own:
                out.append(f"{k} in the frame '{f.use}'")
        if self.goal_form:
            out.append(f"goal told as {self.goal_form[0]}")
        return ", ".join(out)

    # ---- entry

    def read(self, raw):
        """One message in, the body's own format out."""
        s, extra = raw, None
        if native(raw):
            self.shape, self.keys = None, set(raw)
        else:
            s, extra = self._rebuild(raw)
        if native(s) and not (self.plan_strange(s, raw)):
            s = self._frames(s)
            return self.meaning.read(s)
        self.span = None
        return self.meaning.read(raw, extra)

    def plan_strange(self, s, raw):
        """A new message kept the old names, but its numbers don't continue: units changed too, so names can't be trusted."""
        return s is not raw and self.plan is not None and self.plan["strange"]

    # ---- a message without some of the fields

    def _expected(self):
        """Attitudes the robot may have now."""
        m = self.meaning
        if m.pos is None:
            return [np.eye(3)]
        g = m._guess()[3:6]
        out = [matrix(*g)]
        if m.status != "ok":
            out.append(matrix(0., 0., g[2]))            # just stood up again
        return out

    def _rebuild(self, raw):
        if not isinstance(raw, dict):
            return raw, None
        leaves = list(flatten(raw))
        shape = tuple(p for p, _ in leaves)
        up = raw.get("status") == "ok"
        if shape != self.shape or (up and self.lying):      # what was decided on the floor is decided again standing
            self.shape, self.lying = shape, not up and self.meaning.pos is not None and "status" in raw
            self._begin(raw, leaves)
        plan, v = self.plan, [x for _, x in leaves]
        if not plan["attitude"] and not plan["triples"]:
            return raw, None
        new, R = {}, None
        if plan["attitude"]:
            R = self._attitude(raw, v)
            if self.dead > 3 and self.meaning.status == "ok":       # these numbers were not an attitude after all
                plan.update(attitude=[], triples=[], used=set())
                return raw, None
            angles = euler(R)
            turn = self.meaning.pos[5] if self.meaning.pos is not None else 0.
            new.update(roll=angles[0], pitch=angles[1], yaw=near(angles[2], turn))
        elif all(isinstance(raw.get(k), (int, float)) for k in EULER):
            R = matrix(*(raw[k] for k in EULER))
        for names, at, f, u in plan["triples"]:
            if R is not None:
                new.update(zip(names, map(float, f(np.array([v[i] for i in at]) / u, R))))
        s = dict(raw, **new)
        if "strange" not in plan:
            plan["strange"] = native(s) and self._breaks(s)
        used = {i for i in plan["used"]}
        rest = [p for i, p in enumerate(leaves) if i not in used and p[0][0] not in new]
        extra = {"leaves": rest + [((k,), x) for k, x in new.items()], "fixed": {}}
        where = {p: i for i, (p, _) in enumerate(extra["leaves"])}
        for c, k in enumerate(POS + VEL):
            if k in new:
                extra["fixed"][c] = where[(k,)]
            elif c in plan["trusted"]:
                p = (k,) if isinstance(k, str) else k
                if p in where:
                    extra["fixed"][c] = where[p]
        return s, extra

    def _breaks(self, s):
        m = self.meaning
        if m.pos is None or m.status != "ok" or s["status"] != "ok":
            return False
        guess = m._guess()
        now = np.array([s[k] if isinstance(k, str) else s[k[0]][k[1]] for k in POS + VEL], float)
        off = now - guess
        off[5] = near(off[5], 0.)
        return bool((np.abs(off[[0, 1, 2] + list(range(6, 18))]) > .15).any())

    def _begin(self, raw, leaves):
        m = self.meaning
        have = {k for k in NEED if k in raw and (k == "status" or all(math.isfinite(x) for p, x in leaves if p[0] == k))}
        free = [i for i, (p, x) in enumerate(leaves) if p[0] not in have and (p[0] not in self.keys or p[0] in NEED) and math.isfinite(x)]
        self.plan = plan = {"attitude": [], "triples": [], "used": set(), "trusted": set()}
        self.ref, self.dead = None, 0
        named = len(have - set(EULER)) >= 7            # most names are still the old ones
        v = [x for _, x in leaves]
        if not set(EULER) <= have:
            self._find_attitude(plan, leaves, v, free, have, raw, named)
        guess = m._guess() if m.pos is not None else None
        if guess is None:
            return
        free = [i for i in free if i not in plan["used"]]
        R = plan["attitude"][0]["f"](v) if plan["attitude"] else matrix(*guess[3:6])
        if named and m.status == "ok" and (plan["attitude"] or set(EULER) <= have):
            for names, at, forms, units, tol in ((SPEED, slice(18, 21), SPEEDS, LENGTH + (3.6,), .35), (GYRO, slice(21, 24), GYROS, ANGLES, 1.)):
                if set(names) & have:
                    continue
                found = []
                for w in windows(free, leaves, 3):
                    for j, (k, f) in enumerate(forms.items()):
                        for u in units:
                            off = np.linalg.norm(f(np.array([v[i] for i in w]) / u, R) - guess[at])
                            found.append((off + .02 * (j + (u != 1)), j, w, f, u))
                found.sort(key=lambda h: h[0])
                own = min((h[0] for h in found if h[1] == 0), default=9e9)
                if found and found[0][0] < tol and (plan["attitude"] or (found[0][1] and own > 3 * found[0][0])):
                    plan["triples"].append((names, *found[0][2:]))
                    plan["used"] |= set(found[0][2])
                    free = [i for i in free if i not in plan["used"]]
        # Names that are still there, and whose numbers go on as before, need no guessing.
        if plan["attitude"] and m.status == "ok":
            for group in (range(3), range(6, 18)):
                ok = True
                for c in group:
                    k = POS[c]
                    x = raw.get(k) if isinstance(k, str) else (raw.get("q") or [])[k[1]:k[1] + 1]
                    x = x[0] if isinstance(x, list) and x else x
                    ok = ok and isinstance(x, (int, float)) and abs(x - guess[c]) < .1
                if ok:
                    plan["trusted"] |= set(group)
                    speeds = [c + 18 for c in group]
                    keys = SPEED if group[0] == 0 else ("dq",)
                    if set(keys) <= have:
                        off = [abs((raw[VEL[c - 18]] if group[0] == 0 else raw["dq"][c - 24]) - guess[c]) for c in speeds]
                        if max(off) < (.5 if group[0] == 0 else 8.):
                            plan["trusted"] |= set(speeds)
            if set(GYRO) <= have and max(abs(raw[k] - guess[21 + i]) for i, k in enumerate(GYRO)) < 1.5:
                plan["trusted"] |= {21, 22, 23}

    def _find_attitude(self, plan, leaves, v, free, have, raw, named):
        refs, found = self._expected(), []

        def consider(name, w, f, prior):
            R = f(v)
            if R is not None and np.isfinite(R).all():
                found.append({"name": name, "at": w, "f": f, "off": min(angle(R, q) for q in refs), "prior": prior, "cost": prior})

        def on(w, f):
            return lambda x: f([x[i] for i in w])

        # If three plain angles lie there, four numbers that look like an unusual quaternion do so by chance.
        plain = any(angle(f([v[i] for i in w]), q) < .04 for w in windows(free, leaves, 3) for _, f, prior in OWN if prior < 3 for q in refs)
        for w in windows(free, leaves, 4, loose=not plain):
            x = [v[i] for i in w]
            s = unit(x)
            if s is not None:
                together = w[3] - w[0] == 3
                for name, f, prior in QUATS:
                    usual = together and prior < 6
                    if (usual and (not plain or abs(math.sqrt(sum(c * c for c in x)) / s - 1) < .003)) or (not plain and abs(math.sqrt(sum(c * c for c in x)) / s - 1) < .005 and (named or prior < 6)):
                        consider(name, w, on(w, f), prior + 3 * (not together))
        for size, forms in ((9, MATRICES), (6, AXES)):
            for depth in (1, 2):
                for w in windows(free, leaves, size, depth):
                    for name, f, prior in forms:
                        consider(name, w, on(w, f), prior)
        strict = [h for h in found if h["off"] < (.03 if plain else GOOD)]
        if not strict and named and len(free) == 3:
            # Exactly the three missing numbers: angles in some convention, or a rotation vector. The gyro tells which.
            for w in windows(free, leaves, 3):
                for name, f, prior in OWN + [h for h in TRIPLES if not h[0].startswith("euler (2, 1, 0)")]:
                    consider(name, w, on(w, f), prior)
            strict = [h for h in found if h["off"] < .05]
        if not strict and named and not plain:
            # Weaker shapes, that ordinary numbers can take by chance: only while most names are still known.
            self._tilt_and_heading(consider, leaves, v, free, have, raw)
            strict = [h for h in found if h["off"] < GOOD]
            triples = []
            if not strict:
                for w in windows(free, leaves, 3):
                    for name, f, prior in TRIPLES:
                        consider(name, w, on(w, f), prior)
                triples = [h for h in found if h["off"] < GOOD]
                # Plain angles in the body's own order are the pairing's job, which is good at them.
                own = [h["off"] for h in triples if h["name"].startswith("euler (2, 1, 0)")]
                if own and min(own) < .05:
                    triples = []
            strict = strict or triples
        if not strict and named:
            strict = [h for h in found if h["name"].startswith(("quat", "matrix", "first"))]    # nothing else can be the attitude
        if not strict:
            return
        for h in strict:
            h["cost"] += (h["off"] / SIGMA) ** 2
        strict.sort(key=lambda h: h["cost"])
        plan["attitude"] = [h for h in strict if h["cost"] < strict[0]["cost"] + 60][:80]
        plan["used"] |= set(strict[0]["at"])

    def _tilt_and_heading(self, consider, leaves, v, free, have, raw):
        """Roll and pitch from the direction of up as the torso sees it, yaw from its name or from a cosine and a sine."""
        tilts, turns, paths = [], [], {p: i for i, (p, _) in enumerate(leaves)}
        for w in windows(free, leaves, 3):
            x = [v[i] for i in w]
            n = math.sqrt(sum(c * c for c in x))
            if unit(x) is not None or abs(n / 9.81 - 1) < .02:
                for g in (1, -1):
                    if g * x[2] > .5 * n:
                        tilts.append((w, lambda t, w=w, g=g: (math.atan2(g * t[w[1]], g * t[w[2]]),
                                                               math.atan2(-g * t[w[0]], math.hypot(t[w[1]], t[w[2]])))))
        if {"roll", "pitch"} <= have:
            a, b = paths[("roll",)], paths[("pitch",)]
            tilts.append(((), lambda t: (t[a], t[b])))
        if "yaw" in have:
            c = paths[("yaw",)]
            turns.append(((), lambda t: t[c], 0.))
        for w in windows(free, leaves, 2, loose=True):
            if unit([v[i] for i in w]) is not None:
                turns.append((w, lambda t, w=w: math.atan2(t[w[1]], t[w[0]]), 0.))
                turns.append((w, lambda t, w=w: math.atan2(t[w[0]], t[w[1]]), 1.))
        for i in free:
            for u in ANGLES:
                turns.append(((i,), lambda t, i=i, u=u: t[i] / u, 2. + (u != 1)))
                turns.append(((i,), lambda t, i=i, u=u: math.pi / 2 - t[i] / u, 4. + (u != 1)))     # a compass: from north, clockwise
                turns.append(((i,), lambda t, i=i, u=u: -t[i] / u, 6. + (u != 1)))
        for w, tilt in tilts:
            for w2, turn, prior in turns:
                if not set(w) & set(w2) and w + w2:
                    consider("up and heading", w + w2, lambda t, a=tilt, b=turn: matrix(*a(t), b(t)), prior)

    def _attitude(self, raw, v):
        """Decode, and keep asking the gyro which decoding is right."""
        m, plan = self.meaning, self.plan
        hyps = plan["attitude"]
        moving = m.pos is not None and m.status == "ok" and raw.get("status", "ok") == "ok"
        seen = [(h, h["f"](v)) for h in hyps]
        self.dead = 0 if seen[0][1] is not None else self.dead + 1
        if not moving or self.ref is None:
            R = seen[0][1]
            self.ref = R if moving or m.pos is None else None
            return self._last(R)
        self.ref = self.ref @ from_vector([DT * w for w in m.vel[3:6]])
        if len(hyps) > 1:
            for h, R in seen:
                off = angle(R, self.ref) if R is not None else 1.
                h["cost"] = .995 * (h["cost"] - h["prior"]) + h["prior"] + min(off / SIGMA, 20.) ** 2
            best = min(hyps, key=lambda h: h["cost"])
            if best is not hyps[0] and best["cost"] < hyps[0]["cost"] - 6:
                hyps.sort(key=lambda h: h["cost"])
                plan["used"] = (plan["used"] - set().union(*(h["at"] for h in hyps))) | set(hyps[0]["at"])
            top = hyps[0]["cost"]
            plan["attitude"] = [h for h in hyps if h["cost"] < top + 400]
        R = next(r for h, r in seen if h is plan["attitude"][0])
        if R is not None:
            # follow slowly, since the gyro drifts
            e = self.ref.T @ R
            self.ref = self.ref @ from_vector([.01 * c / 2 for c in (e[2, 1] - e[1, 2], e[0, 2] - e[2, 0], e[1, 0] - e[0, 1])])
        return self._last(R)

    def _last(self, R):
        if R is None:                                   # one unreadable message: the last attitude still holds
            return self._expected()[0]
        return R

    # ---- the same names, another frame

    def _frames(self, s):
        m = self.meaning
        if s["status"] != "ok":
            self.span = None
            return self._goal(s) if self.goal_form else s
        R = matrix(s["roll"], s["pitch"], s["yaw"])
        v, w = np.array([s[k] for k in SPEED], float), np.array([s[k] for k in GYRO], float)
        guess = m._guess() if m.pos is not None and m.status == "ok" else None
        v1 = self.speed.read(v, R, None if guess is None else guess[18:21])
        w1 = self.gyro.read(w, R, None if guess is None else guess[21:24])
        x = np.array([s["x"], s["y"], s["z"]], float)
        if self.speed.changed or self.gyro.changed:             # a span across the change says nothing
            self.span, self.speed.changed, self.gyro.changed = None, False, False
        if self.span is None or guess is None or np.abs(x - guess[:3]).max() > .1:
            self.span = [0, x, R, {k: np.zeros(3) for k in SPEEDS}, {k: np.eye(3) for k in GYROS}]
        else:
            span = self.span
            span[0] += 1
            for k in SPEEDS:
                span[3][k] = span[3][k] + DT * self.speed.told[k]
            for k in GYROS:
                span[4][k] = span[4][k] @ from_vector([DT * c for c in self.gyro.told[k]])
            if span[0] == Frame.SPAN:
                T = DT * Frame.SPAN
                self.speed.check({k: float(np.linalg.norm(x - span[1] - d)) / T for k, d in span[3].items()})
                self.gyro.check({k: angle(span[2].T @ R, d) / T for k, d in span[4].items()})
                self.span = None
        if self.speed.use != self.speed.own:
            s = dict(s, **dict(zip(SPEED, map(float, v1))))
        if self.gyro.use != self.gyro.own:
            s = dict(s, **dict(zip(GYRO, map(float, w1))))
        return self._goal(s)

    def _goal(self, s):
        """The goal only moves when it is reached. If it moves otherwise, it is told from another point of view."""
        m, g = self.meaning, s["goal"]
        if m.pos is None or not isinstance(g, (list, tuple)) or len(g) != 2:
            return s
        x, y, yaw = s["x"], s["y"], s["yaw"]
        before, self.goal_raw = self.goal_raw, list(g)
        if self.goal_form:
            told = self.goal_form[1](g, x, y, yaw)
            if before == list(g) and math.dist(told, m.goal) > .05:
                self.goal_form, self.still = None, list(g)      # it stands still while the robot moves: a plain goal again
                return s
            return dict(s, goal=list(told))
        if self.still is None or math.dist((x, y), self.still) < 1.1:
            self.still = list(g)
        if math.dist(g, self.still) > .03:
            forms = [("offset", lambda g, x, y, a: (x + g[0], y + g[1])),
                     ("offset seen by the robot", lambda g, x, y, a: (x + math.cos(a) * g[0] - math.sin(a) * g[1], y + math.sin(a) * g[0] + math.cos(a) * g[1])),
                     ("distance and bearing seen by the robot", lambda g, x, y, a: (x + g[0] * math.cos(a + g[1]), y + g[0] * math.sin(a + g[1]))),
                     ("distance and bearing", lambda g, x, y, a: (x + g[0] * math.cos(g[1]), y + g[0] * math.sin(g[1])))]
            off, form = min(((math.dist(f(g, x, y, yaw), self.still), (n, f)) for n, f in forms), key=lambda h: h[0])
            if off < .02 + .02 * math.dist((x, y), self.still):
                self.goal_form = form
                return dict(s, goal=list(form[1](g, x, y, yaw)))
            if math.dist(g, before or g) > .3:
                self.still = list(g)                    # it really moved on
        return s
