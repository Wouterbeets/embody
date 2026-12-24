"""L11: when is paying for a visiting mind worth it? Synthetic job line, no model calls.

World draws all luck from (regime, seed) before the first policy call and never sees a method name.
Policies receive receipts, pooled progress, their own mail and public constants; never the world.
Score = (true successes - charges) / opportunities. notes/L11.md has the preregistration.
"""

import math
import random
from collections import deque

EPISODES = 100
C = dict(
    T=600, S=4, visit=8.0, extra=4.0, delay=16, fix=0.85, nudge=2.0, nudge_delay=4,
    probe=1.5, probe_delay=3, probe_acc=0.8, alt_cost=0.3, alt_rel=0.9, flip=0.05,
    report=12, hist=30, slumps=3.75,
)
# (P(any fault), P(second fault), P(fixable))
MIX = {
    "rare fixable fault": (0.45, 0.0, 0.90),
    "unfixable obstruction": (0.80, 0.0, 0.25),
    "two faults during one visit": (0.90, 1.0, 0.85),
}


class World:
    def __init__(self, regime, seed, c=C):
        any_fault, second, fixable = MIX[regime]
        r = random.Random(seed)
        T, S = c["T"], c["S"]
        self.p = [r.uniform(0.60, 0.97) for _ in range(S)]
        self.station = [r.randrange(S) for _ in range(T)]
        self.u = [r.random() for _ in range(T)]
        self.flip = [r.random() < c["flip"] for _ in range(T)]
        self.hist = [
            [int((r.random() < p) != (r.random() < c["flip"])) for _ in range(c["hist"])] for p in self.p
        ]
        order = r.sample(range(S), 2)
        first = r.randrange(10, T - 10)
        onsets = [first, first + r.randint(2, 24)]
        rolls = [r.random() < any_fault, r.random() < second]
        self.fault = {}
        for i, s in enumerate(order):
            f = dict(
                on=onsets[i], sev=r.uniform(0.05, 0.35), fixable=r.random() < fixable,
                shallow=r.random() < 0.4, alt=r.random() < 0.5,
            )
            if all(rolls[: i + 1]):
                self.fault[s] = f
        self.slump = [[0] * T for _ in range(S)]
        for t in range(T):
            hit, s, length = r.random() < c["slumps"] / T, r.randrange(S), r.randint(12, 40)
            if hit:
                self.slump[s][t : t + length] = [1] * len(self.slump[s][t : t + length])
        # indexed by station and ordinal, so asking later or in another order re-rolls nothing
        self.fix_u = [[r.random() for _ in range(40)] for _ in range(S)]
        self.nudge_u = [[r.random() for _ in range(40)] for _ in range(S)]
        self.probe_u = [[(r.random(), r.random()) for _ in range(40)] for _ in range(S)]


def simulate(world, policy, c=C):
    """Runs one episode. `policy` acts through (kind, station) orders and its `alt` flags only."""
    T, S = c["T"], c["S"]
    fault = {s: dict(f) for s, f in world.fault.items()}
    live = lambda s, t: s in fault and fault[s]["on"] <= t
    visitor = None  # [arrival, brief]
    mail = []  # (tick, kind, station, payload)
    counts = {k: [0] * S for k in ("wake", "nudge", "probe")}
    good = spend = missed = 0.0
    m = dict.fromkeys(("visits", "false_wakes", "unfixable_wakes", "repairs", "nudges", "probes"), 0)
    window = 0
    for t in range(T):
        if visitor and visitor[0] == t:
            for s in visitor[1]:
                u = world.fix_u[s][min(39, counts["wake"][s])]
                counts["wake"][s] += 1
                if live(s, t) and fault[s]["fixable"] and u < c["fix"]:
                    del fault[s]
                    m["repairs"] += 1
                policy.mail(t, "visit", s, None)
            visitor = None
        for due, kind, s, payload in [x for x in mail if x[0] == t]:
            if kind == "nudge" and payload and live(s, t) and fault[s]["fixable"] and fault[s]["shallow"]:
                del fault[s]
                m["repairs"] += 1
            policy.mail(t, kind, s, payload if kind == "probe" else None)
        mail = [x for x in mail if x[0] > t]

        s = world.station[t]
        alt = bool(policy.alt[s])
        rel = world.p[s] * (0.35 if world.slump[s][t] else 1.0) * (c["alt_rel"] if alt else 1.0)
        now = rel
        if live(s, t) and (not alt or fault[s]["alt"]):
            now = rel * fault[s]["sev"]
            if fault[s]["fixable"]:
                missed += rel - now
        ok = world.u[t] < now
        good += ok
        window += ok
        spend += c["alt_cost"] if alt else 0
        policy.see(t, s, int(ok != world.flip[t]))
        if (t + 1) % c["report"] == 0:
            policy.progress(t, window)
            window = 0

        for kind, s in policy.act(t):
            if kind == "wake":
                if visitor and s in visitor[1]:
                    continue
                spend += c["extra"] if visitor else c["visit"]
                visitor = visitor or [t + c["delay"], []]
                visitor[1].append(s)
                m["visits"] += 1
                fixable = live(s, t) and fault[s]["fixable"]
                m["false_wakes"] += not fixable
                m["unfixable_wakes"] += live(s, t) and not fixable
            elif kind == "nudge":
                u = world.nudge_u[s][min(39, counts["nudge"][s])]
                counts["nudge"][s] += 1
                spend += c["nudge"]
                m["nudges"] += 1
                mail.append((t + c["nudge_delay"], "nudge", s, u < c["fix"]))
            elif kind == "probe":
                u, w = world.probe_u[s][min(39, counts["probe"][s])]
                counts["probe"][s] += 1
                spend += c["probe"]
                m["probes"] += 1
                truth = (1 if fault[s]["fixable"] else 2) if live(s, t) else 0
                said = truth if u < c["probe_acc"] else (truth + (1 if w < 0.5 else 2)) % 3
                mail.append((t + c["probe_delay"], "probe", s, said))
            else:
                raise ValueError(kind)
    return dict(m, good=good, spend=spend, missed=missed)


class Policy:
    """Never calls anyone. Knows public constants and the healthy record only."""

    def __init__(self, hist, c, **k):
        self.c, self.k = c, k
        S = c["S"]
        self.hist = hist
        self.alt = [False] * S
        self.out = []
        self.start()

    def start(self):
        pass

    def mail(self, t, kind, s, payload):
        pass

    def see(self, t, s, receipt):
        pass

    def progress(self, t, n):
        pass

    def act(self, t):
        out, self.out = self.out, []
        return out


class Alarm(Policy):
    """Base: k misses in the last n receipts, with cooldown, cap, last-call cutoff and lock scope."""

    def start(self):
        S = self.c["S"]
        self.win = [deque(maxlen=self.k.get("n", 1)) for _ in range(S)]
        self.quiet = [-1] * S
        self.calls = [0] * S
        self.pending = set()

    def tripped(self, s):
        w = self.win[s]
        return len(w) - sum(w) >= self.k["k"]

    def reset(self, s):
        self.win[s].clear()

    def allowed(self, t, s):
        if self.k.get("lock") and self.pending or s in self.pending:
            return False
        return t >= self.quiet[s] and self.calls[s] < self.k["cap"] and t < self.c["T"] - self.k["cut"]

    def call(self, t, s):
        self.calls[s] += 1
        self.pending.add(s)
        self.out.append(("wake", s))

    def mail(self, t, kind, s, payload):
        if kind == "visit":
            self.pending.discard(s)
            self.reset(s)
            self.quiet[s] = t + self.k["cool"]

    def note(self, t, s, x):
        self.win[s].append(x)

    def see(self, t, s, x):
        self.note(t, s, x)
        # with a shared lock, an alarm raised during a visit is taken up when the lock opens
        for q in range(self.c["S"]):
            if self.tripped(q) and self.allowed(t, q):
                self.alarm(t, q)

    def alarm(self, t, s):
        self.call(t, s)


class PreTrust(Alarm):  # A
    def start(self):
        super().start()
        self.hit = [sum(h) + 1 for h in self.hist]
        self.tot = [len(h) + 2 for h in self.hist]
        self.sus = [[] for _ in self.hist]  # receipts since evidence of trouble began
        self.ev = [0.0] * self.c["S"]

    def note(self, t, s, x):
        p = min(0.95, self.hit[s] / self.tot[s])  # frozen while trouble is suspected
        bad = max(0.05, p * self.k["bad"])
        self.ev[s] += math.log(bad / p) if x else math.log((1 - bad) / (1 - p))
        self.sus[s].append(x)
        if self.ev[s] <= 0:
            self.hit[s] += sum(self.sus[s])
            self.tot[s] += len(self.sus[s])
            self.reset(s)

    def reset(self, s):
        self.ev[s], self.sus[s] = 0.0, []

    def tripped(self, s):
        return self.ev[s] >= self.k["h"]


class LiveTrust(Alarm):  # B
    def start(self):
        super().start()
        self.trust = [(sum(h) + 1) / (len(h) + 2) for h in self.hist]
        self.first = list(self.trust)

    def note(self, t, s, x):
        self.trust[s] += self.k["a"] * (x - self.trust[s])

    def reset(self, s):
        self.trust[s] = self.first[s]

    def tripped(self, s):
        return self.trust[s] < self.k["th"]


class Veto(Alarm):  # C
    def start(self):
        super().start()
        f = self.c["flip"]
        self.usual = sum((sum(h) / len(h) - f) / (1 - 2 * f) for h in self.hist) / self.c["S"]
        self.seen = deque(maxlen=self.k["reports"])

    def progress(self, t, n):
        self.seen.append(n / self.c["report"])

    def allowed(self, t, s):
        fine = self.seen and sum(self.seen) / len(self.seen) >= self.k["phi"] * self.usual
        return not fine and super().allowed(t, s)


class Decompose(Alarm):  # D
    def start(self):
        super().start()
        self.back = {}
        self.tries = [0] * self.c["S"]

    def see(self, t, s, x):
        for q in [q for q, due in self.back.items() if due <= t]:
            del self.back[q]
            self.alt[q] = False
            self.reset(q)
        super().see(t, s, x)

    def alarm(self, t, s):
        if self.alt[s] or (self.k["esc"] and self.tries[s]):
            self.call(t, s)
        else:
            self.alt[s] = True
            self.tries[s] += 1
            self.back[s] = t + self.k["R"]
            self.reset(s)

    def mail(self, t, kind, s, payload):
        super().mail(t, kind, s, payload)
        self.alt[s] = False
        self.back.pop(s, None)


class Debt(Alarm):  # E: the debt, not a cooldown or cap, decides when a station may be raised again
    def start(self):
        super().start()
        self.debt = {}

    def allowed(self, t, s):
        return s not in self.debt and s not in self.pending and t < self.c["T"] - self.k["cut"]

    def call(self, t, s):
        super().call(t, s)
        self.debt[s] = [None, deque(maxlen=self.k["r"] + 1)]

    def mail(self, t, kind, s, payload):
        super().mail(t, kind, s, payload)
        self.debt[s][0] = t

    def note(self, t, s, x):
        super().note(t, s, x)
        d = self.debt.get(s)
        if d and d[0] is not None:
            d[1].append(x)
            if sum(d[1]) >= self.k["r"] or t - d[0] >= self.k["expire"]:
                del self.debt[s]
                self.reset(s)


class Nudge(Alarm):  # F
    def start(self):
        super().start()
        self.last = [None] * self.c["S"]
        self.busy = set()

    def allowed(self, t, s):
        return s not in self.busy and super().allowed(t, s)

    def tripped(self, s):
        w = self.win[s]
        return len(w) - sum(w) >= self.k["k"] - (self.k["less"] if self.last[s] is not None else 0)

    def alarm(self, t, s):
        if self.last[s] is not None and t - self.last[s] <= self.k["memory"]:
            self.last[s] = None
            self.call(t, s)
        else:
            self.last[s] = t
            self.busy.add(s)
            self.out.append(("nudge", s))

    def mail(self, t, kind, s, payload):
        if kind == "nudge":
            self.busy.discard(s)
            self.reset(s)
            self.quiet[s] = t + self.k["grace"]
        else:
            super().mail(t, kind, s, payload)


class Diagnose(Alarm):  # G
    def start(self):
        super().start()
        self.busy = set()

    def allowed(self, t, s):
        return s not in self.busy and super().allowed(t, s)

    def alarm(self, t, s):
        self.busy.add(s)
        self.out.append(("probe", s))

    def mail(self, t, kind, s, payload):
        if kind != "probe":
            return super().mail(t, kind, s, payload)
        self.busy.discard(s)
        self.reset(s)
        if payload == 1:
            self.call(t, s)
        else:
            self.quiet[s] = t + (self.k["q_ok"] if payload == 0 else self.k["q_unfix"])


class Value(Policy):  # H: states ok, slump, fixable, unfixable
    REL = (1.0, 0.35, 0.2, 0.2)

    def start(self):
        S, f = self.c["S"], self.c["flip"]
        self.b = [[0.97, 0.03, 0.0, 0.0] for _ in range(S)]
        self.at = [0] * S
        self.p = [min(0.97, max(0.4, ((sum(h) + 1) / (len(h) + 2) - f) / (1 - 2 * f))) for h in self.hist]
        self.like = [[f + (1 - 2 * f) * p * r for r in self.REL] for p in self.p]
        self.pending, self.busy = set(), set()

    def drift(self, s, t):
        dt, self.at[s] = t - self.at[s], t
        b, hz = self.b[s], self.k["hz"]
        ok, sl, fx, un = b
        out = 1 - (1 - hz) ** dt
        end = 1 - (1 - 0.04) ** dt
        dip = 1 - (1 - 0.0016) ** dt
        q = self.k["fixable"]
        move = (ok + sl) * out
        ok2, sl2 = ok * (1 - out), sl * (1 - out)
        self.b[s] = [
            ok2 * (1 - dip) + sl2 * end, sl2 * (1 - end) + ok2 * dip, fx + move * q, un + move * (1 - q)
        ]

    def worth(self, b, s, left):
        gain = b[2] * self.c["fix"] * self.p[s] * 0.8 / self.c["S"] * max(0, left)
        return gain - self.k["lam"] * (self.c["extra"] if self.pending else self.c["visit"])

    @staticmethod
    def scale(b, w):
        z = [x * y for x, y in zip(b, w)]
        n = sum(z)
        return n, [x / n for x in z]

    def told(self, said):
        a = self.c["probe_acc"]
        return [a if x == said else (1 - a) / 2 for x in (0, 0, 1, 2)]

    def see(self, t, s, x):
        self.drift(s, t)
        self.b[s] = self.scale(self.b[s], [q if x else 1 - q for q in self.like[s]])[1]
        self.decide(t, s)

    def decide(self, t, s):
        if s in self.pending or s in self.busy:
            return
        left = self.c["T"] - t - self.c["delay"]
        now = max(0.0, self.worth(self.b[s], s, left))
        look = 0.0
        for said in range(3):
            n, b = self.scale(self.b[s], self.told(said))
            look += n * max(0.0, self.worth(b, s, left - self.c["probe_delay"]))
        if look - now > self.c["probe"] + self.k["shy"]:
            self.busy.add(s)
            self.out.append(("probe", s))
        elif now > 0:
            self.pending.add(s)
            self.out.append(("wake", s))

    def mail(self, t, kind, s, payload):
        self.drift(s, t)
        if kind == "visit":
            self.pending.discard(s)
            b = self.b[s]
            self.b[s] = [b[0] + b[2] * self.c["fix"], b[1], b[2] * (1 - self.c["fix"]), b[3]]
        elif kind == "probe":
            self.busy.discard(s)
            self.b[s] = self.scale(self.b[s], self.told(payload))[1]
            self.decide(t, s)


KIND = dict(base=Alarm, A=PreTrust, B=LiveTrust, C=Veto, D=Decompose, E=Debt, F=Nudge, G=Diagnose, H=Value)
TUNED = {  # scratch-seed tuning only, see notes/L11.md
    "base": {"k": 12, "n": 16, "cool": 0, "cap": 2, "cut": 150, "lock": 0},
    "A": {"h": 10, "bad": 0.2, "cool": 0, "cap": 2, "cut": 150},
    "B": {"a": 0.12, "th": 0.25, "cap": 2, "cut": 150, "cool": 12},
    "C": {"k": 12, "n": 16, "cool": 0, "cap": 2, "cut": 150, "lock": 0, "phi": 0.8, "reports": 6},
    "D": {"k": 8, "n": 10, "cool": 0, "cap": 2, "cut": 150, "lock": 0, "R": 12, "esc": 1},
    "E": {"k": 12, "n": 16, "cool": 0, "cap": 99, "cut": 150, "lock": 0, "r": 12, "expire": 120},
    "F": {"k": 8, "n": 10, "cool": 0, "cap": 2, "cut": 150, "lock": 0, "memory": 120, "less": 0, "grace": 0},
    "G": {"k": 8, "n": 10, "cool": 0, "cap": 3, "cut": 180, "lock": 0, "q_ok": 0, "q_unfix": 60},
    "H": {"lam": 1.25, "shy": 3, "hz": 0.0001, "fixable": 0.8},
}


def block(cls, k, regime, seed, c=C, episodes=EPISODES):
    r = random.Random(seed)
    total = {}
    for _ in range(episodes):
        w = World(regime, r.getrandbits(48), c)
        for key, v in simulate(w, cls(w.hist, c, **k), c).items():
            total[key] = total.get(key, 0) + v
    mean = {key: round(v / episodes, 6) for key, v in total.items()}
    raw = (total["good"] - total["spend"]) / (episodes * c["T"])
    return raw, mean


def evaluate(method, regime, seed):
    raw, mean = block(KIND[method], TUNED[method], regime, seed)
    return {"score": max(0.0, min(1.0, raw)), "metrics": dict(mean, clipped=int(not 0 <= raw <= 1))}
