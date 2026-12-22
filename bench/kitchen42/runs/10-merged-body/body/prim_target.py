"""Layer 1 target choice: which of the things the cortex sees is the one this task is about.

The body always begins centred on its fixture, so the nearest one of the right class on that line is meant.
Uses only the instruction, where the body lay when the task began (feet point at the fixture) and the cortex tracks
{class: [(x, y, z, nx, ny, votes), ...]}, and how many passes were in vain. Returns (kind, Frame): the kind picks the skill group, the frame is where it runs.
"""
import math

from prim_frame import Frame

QUARTER = 0.25 * math.pi
MATES = {"mw_start": ("mw_handle",), "mw_handle": ("mw_start", "mw_stop"), "faucet": ("spout", "sink")}
NEAR_MATE = {"mw_start": 0.27}      # m, else 0.55: start button and handle share one narrow panel; an oven stacked below has buttons of its own


def _seen(tracks, cls, spawn, votes):
    """[(right, forward, track)] of one class whose front faces the spawn place."""
    out = []
    for t in tracks.get(cls, ()):
        if t[5] < votes:
            continue
        nx, ny = spawn.turn_in((t[3], t[4], 0.0))[:2]
        r, f = spawn.into(t[0], t[1])
        if ny < -0.6 and f > 0.0:
            out.append((r, f, t))
    return out


def _frame(t):
    """Fronts stand along or diagonal to the room axes: the seen normal (good to ~12 deg) only picks which."""
    a = round(math.atan2(-t[4], -t[3]) / QUARTER) * QUARTER
    return Frame.facing(t[0], t[1], t[2], math.cos(a), math.sin(a))


class FrontRange:
    """Depth of a closed drawer's handle from the range ring. The ring sees the worktop edge or, when the body dips below the overhang, the
    drawer face 5 cm behind it: the nearest cluster of readings is the edge, the handle sits `BACK` behind that. If the cortex sees the
    handle well before this plane the drawer stands open and the ring says nothing about it."""
    BACK = 0.030

    def __init__(self):
        self.ring, self.seen = None, []

    def apply(self, f, d, ring):
        if ring != self.ring:                       # 10 Hz
            self.ring = list(ring)
            x, y = f.into(d["px"], d["py"])
            k, r = max((math.cos(QUARTER * i) * -f.s + math.sin(QUARTER * i) * f.c, r) for i, r in enumerate(ring))
            if abs(x) < 0.32 and -1.3 < y < -0.2 and d["z"] > 0.6 and d["upright"] > 0.9 and k > 0.98 and abs(y + k * r) < 0.14:
                self.seen = (self.seen + [f.out(0.0, y + k * r)])[-40:]
        if len(self.seen) < 3:
            return f
        v = [f.into(*p)[1] for p in self.seen]
        near = [e for e in v if e < min(v) + 0.012]
        e = sum(near) / len(near) + self.BACK
        return Frame(*f.out(0.0, e), f.z, f.yaw) if abs(e) < 0.07 else f


def _alike(c, best, passes):
    """Identical buttons in a row: the eye cannot tell which one matters, the hand can. After every vain pass the next one near `best`.
    Same thing or its neighbour is judged across the front only, depth is vague."""
    L = [best]
    for o in sorted(c, key=lambda o: math.dist(o[2][:3], best[2][:3])):
        if o[2][5] > 0.15 * best[2][5] and math.dist(o[2][:3], best[2][:3]) < 0.20 and all(math.hypot(o[0] - k[0], o[2][2] - k[2][2]) > 0.03 for k in L):
            L.append(o)
    return L[passes % len(L)]


def choose(task, lang, spawn, tracks, votes=3.0, passes=0):
    if "Drawer" in task:
        c = [o for o in _seen(tracks, "drawer", spawn, votes) if 0.66 < o[2][2] < 0.95 and abs(o[0]) < 0.35]
        if not c:
            return None
        near = min(c, key=lambda o: abs(o[0]))
        if task.startswith("Close"):
            near = min(c, key=lambda o: o[1])       # the one that sticks out
            return "drawer_open", _frame(near[2])
        return "drawer", _frame(near[2])
    if task == "OpenCabinet":
        c = [o for o in _seen(tracks, "door", spawn, votes) if o[2][2] > 1.25 and abs(o[0]) < 0.6]
        if not c:
            return None
        a = min(c, key=lambda o: abs(o[0]))
        for b in c:
            if b is not a and 0.05 < abs(b[0] - a[0]) < 0.17 and abs(b[2][2] - a[2][2]) < 0.06:
                p, q = a[2], b[2]
                return "door_pair", _frame([0.5 * (p[k] + q[k]) for k in range(5)])
        if "doors" in lang:
            return None                              # two leaves announced, one handle seen so far
        return ("door_left" if a[0] > 0 else "door_right"), _frame(a[2])
    cls = {"TurnOnSinkFaucet": "faucet", "StartCoffeeMachine": "coffee", "OpenMicrowave": "mw_handle", "TurnOnMicrowave": "mw_start", "PickPlaceCounterToSink": "sink"}.get(task)
    c = [o for o in _seen(tracks, cls, spawn, votes) if abs(o[0]) < 1.2]
    if cls in MATES:             # part of a bigger thing: believe it only next to another part of the same thing
        mates = [m[2] for k in MATES[cls] for m in _seen(tracks, k, spawn, 0.5 * votes)]
        c = [o for o in c if any(math.dist(o[2][:3], m[:3]) < NEAR_MATE.get(cls, 0.55) for m in mates)]
    if not c:
        return None
    if cls == "sink":
        return cls, _frame(max(c, key=lambda o: o[2][5])[2])     # an opening, not a part: the best supported sighting
    near = min(abs(o[0]) for o in c)
    best = max((o for o in c if abs(o[0]) < near + 0.05), key=lambda o: o[2][2])      # stacked buttons: the upper one
    return cls, _frame(_alike(c, best, passes)[2])


def beside_sink(f, tracks, last=None, leave=False, votes=1.0):
    """The thing to be put into the sink. First choice: of the things on the worktop left and right of it the one nearest the front edge, where
    things are laid out for a person (what stands further back is furnishing). Then whatever lies nearest to where it was seen `last` (world
    x, y): it only moves towards the sink. The eye does not know names, so after a few vain passes `leave` that one and take the next.
    f: sink frame. Returns (x, y, world z)."""
    c = []
    for t in tracks.get("object", ()):
        x, y = f.into(t[0], t[1])
        if t[5] >= votes and 0.15 < abs(x) < 1.0 and abs(y) < 0.42 and -0.10 < t[2] - f.z < 0.12:
            c.append((x, y, t[2]))
    if last:
        x, y = f.into(*last)
        same = [o for o in c if math.hypot(o[0] - x, o[1] - y) < 0.36 and o[0] * x > 0.0]
        if same and not leave:
            return min(same, key=lambda o: math.hypot(o[0] - 0.7 * x, o[1] - y))
        c = [o for o in c if o not in same]
    c = [o for o in c if abs(o[0]) > 0.24]      # nearer things may lie in the basin already
    return min(c, key=lambda o: o[1]) if c else None
