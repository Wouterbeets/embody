"""Where is the microwave's start button? The eye's direction to it is good to half a centimetre, its distance is not, and seen from an angle a
wrong distance comes out as a button that is off to the side. So keep the directions and settle the distance here: by the one plane on which the
directions from different places agree, or, better, by the finger, which feels where that plane is.

    panel.add(cls, C, ray, r, score)     one sighting: camera place, unit ray, the net's own range (m)
    panel.think()                        a slice of the work per tick
    panel.place(cls, deep=None)          -> (x, y, z, sigma across (m)) or None; `deep` = the front's true depth, once a finger has felt it

Axes: a front is square to the room, so it is known by `into`, the direction (ux, uy) that points into it, and its depth along that.
"""
import math

PROUD = {"mw_start": 0.0, "mw_stop": 0.0, "mw_handle": 0.03}    # m each stands out of the front (handles: 0.02 to 0.045 in eight kitchens)
KEEP, CELL = 60, 0.05           # rays kept per class; m between camera places that count as different
TOL = 0.013                     # rad a sighting may miss by (3 pixels); beyond twice that it is a sighting of something else
RANGE = 0.12                    # share by which the net's range is off, all of a visit's pictures together
STEP, SPAN = 0.01, 0.24         # m between depths tried, and how far to each side of the net's own idea
FEW = 6                         # rays before a place is given
REACH = 0.45                    # m from the first sighting: beyond is another thing


def median(pairs):
    """weighted median of (value, weight)"""
    pairs = sorted(pairs)
    half, s = 0.5 * sum(w for _, w in pairs), 0.0
    for v, w in pairs:
        s += w
        if s >= half:
            return v


def crowd(marks, wide=TOL):
    """Where most of the marks (across, up, weight, distance) agree: the densest spot, not the middle, for the net now and then calls the stop button
    `start`, and the middle of two buttons is neither."""
    def pull(a, u):
        return [(w * max(0.0, 1.0 - ((x - a) ** 2 + (z - u) ** 2) / (2 * wide * t) ** 2), x, z) for x, z, w, t in marks]
    a, u = max(((x, z) for x, z, _, _ in marks), key=lambda p: sum(k for k, _, _ in pull(*p)))
    for _ in range(3):
        near = pull(a, u)
        s = sum(k for k, _, _ in near)
        a, u = sum(k * x for k, x, _ in near) / s, sum(k * z for k, _, z in near) / s
    return a, u


class Panel:
    def __init__(self, ux, uy):
        self.ux, self.uy = ux, uy
        self.rays, self.at = {}, None                   # class -> [(C, ray, range, score, cell)]
        self.job, self.deep, self.sharp = None, None, 0.0       # deep: best depth so far; sharp: its sigma (m)
        self.known = {}                                 # answers since the last new ray or depth

    def add(self, cls, C, ray, r, score):
        if ray[0] * self.ux + ray[1] * self.uy < 0.25:
            return                                      # nearly along the front: such a ray meets the plane anywhere
        p = [c + r * v for c, v in zip(C, ray)]
        self.at = self.at or p
        if math.dist(p, self.at) > REACH:
            return
        self.known.clear()
        L = self.rays.setdefault(cls, [])
        L.append((tuple(C), tuple(ray), r, score, tuple(round(c / CELL) for c in C)))
        if len(L) > KEEP:                               # the most crowded place gives up its oldest ray
            cells = [o[4] for o in L]
            full = max(set(cells), key=cells.count)
            L.pop(cells.index(full))

    def _depth(self, p):
        return p[0] * self.ux + p[1] * self.uy

    def _meet(self, cls, deep):
        """Where every ray of a class meets the front: [(across, up, weight, distance)]"""
        L, many, out = self.rays.get(cls, ()), {}, []
        for o in L:
            many[o[4]] = many.get(o[4], 0) + 1
        for C, ray, _, score, cell in L:
            t = (deep - PROUD[cls] - self._depth(C)) / (ray[0] * self.ux + ray[1] * self.uy)
            if t > 0.1:
                x, y = C[0] + t * ray[0], C[1] + t * ray[1]
                out.append((x * self.uy - y * self.ux, C[2] + t * ray[2], score / math.sqrt(many[cell]), t))
        return out

    def _spread(self, deep):
        """How badly the rays disagree if the front stands at this depth, in units of evidence"""
        cost = 0.0
        for cls in self.rays:
            m = self._meet(cls, deep)
            if len(m) < FEW:
                continue
            a, u = median([(o[0], o[2]) for o in m]), median([(o[1], o[2]) for o in m])
            cost += sum(w * min(4.0, ((x - a) ** 2 + (z - u) ** 2) / (TOL * t) ** 2) for x, z, w, t in m)
        return 0.5 * cost

    def _solve(self):
        every = [(self._depth(C) + r * (ray[0] * self.ux + ray[1] * self.uy) + PROUD[cls], s) for cls, L in self.rays.items() for C, ray, r, s, _ in L]
        if len(every) < FEW:
            return
        far = median([(r, 1.0) for L in self.rays.values() for _, _, r, _, _ in L])
        mid, n = median(every), round(SPAN / STEP)
        costs = []
        for i in range(-n, n + 1):
            d = mid + i * STEP
            costs.append((self._spread(d) + 0.5 * (i * STEP / (RANGE * far)) ** 2, d))
            yield
        low = min(costs)[0]
        w = [(math.exp(low - c), d) for c, d in costs]
        s = sum(k for k, _ in w)
        self.deep = sum(k * d for k, d in w) / s
        self.known.clear()
        self.sharp = math.hypot(0.008, math.sqrt(sum(k * (d - self.deep) ** 2 for k, d in w) / s))

    def think(self):
        """One depth per call; about 50 calls a round"""
        if self.job is None:
            self.job = self._solve()
        if next(self.job, self) is self:
            self.job = None

    def place(self, cls, deep=None):
        if (cls, deep) not in self.known:
            self.known[cls, deep] = self._place(cls, deep)
        return self.known[cls, deep]

    def _place(self, cls, deep):
        d, sharp = (deep, 0.004) if deep is not None else (self.deep, self.sharp)
        m = self._meet(cls, d) if d is not None else ()
        if len(m) < FEW:
            return None
        a, u = crowd(m)
        slant = median([(abs((a - (C[0] * self.uy - C[1] * self.ux)) / max(0.2, d - self._depth(C))), 1.0) for C, *_ in self.rays[cls]])
        return a * self.uy + d * self.ux, -a * self.ux + d * self.uy, u, math.hypot(0.006, sharp * slant)
