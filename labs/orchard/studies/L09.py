"""L09: failed catch or interrupted reach? Synthetic observation stream through the unmodified public Loop.

World and scorer never see the method name; it only selects a rule in make_rule. Rules see only the wire.
Primary score = balanced ledger accuracy over physical truth classes. See notes/L09.md.
"""

import random

from embody import Loop

SLOTS, TICKS = 160, 24
SKILLS = ("s0", "s1", "s2")
COMMON = dict(
    ext=0.15, reflex=0.15, unapplied=0.05, ack_loss=0.05, ack_delay=2, load_lag=1,
    cam_loss=0.20, cam_delay=8, cam_wrong=0.10, load_fn=0.08, load_fp=0.05,
    touch_bg=0.02, strike=0.5, ext_reflex=0.4, opens=0.4,
)
REGIMES = {
    "unrelated preemption": dict(COMMON, ext=0.45),
    "physical defeat": dict(COMMON, reflex=0.80),
    "late or missing receipt": dict(
        COMMON, ext=0.20, reflex=0.35, unapplied=0.30, ack_loss=0.30, ack_delay=10,
        load_lag=5, cam_loss=0.40, cam_delay=10,
    ),
}
# Filled from the scratch-seed grid (g, W); see notes section 9.
TUNED = {
    "base": (5, 16), "A": (5, 20), "B": (3, 16), "C": (5, 20), "D": (3, 20), "E": (5, 12),
    "F": (6, 16), "G": (0, 12), "H": (6, 12),
}


# ---------------------------------------------------------------- world
def world(cfg, seed):
    """All luck for a block, drawn before any policy call."""
    r = random.Random(seed)
    rates = {s: r.uniform(0.3, 0.9) for s in SKILLS}
    slots = []
    for i in range(SLOTS):
        slots.append(dict(
            index=i, luck=r.random(), retry=r.random(), applied=r.random() >= cfg["unapplied"],
            close=r.randint(5, 10), strike=r.random() < cfg["strike"],
            ext=r.randint(1, 18) if r.random() < cfg["ext"] else None,
            ext_reflex=r.random() < cfg["ext_reflex"], reflex=r.random() < cfg["reflex"],
            reflex_delay=r.randint(0, 2), reflex_named=r.random() < 0.9, hold=r.randint(3, 6),
            opens=r.random() < cfg["opens"], push_touch=r.random() < 0.4, touch_luck=r.random(),
            ack=None if r.random() < cfg["ack_loss"] else r.randint(0, cfg["ack_delay"]) + 1,
            stale=r.random() < 0.2, lag=r.randint(0, cfg["load_lag"]),
            cam=None if r.random() < cfg["cam_loss"] else r.randint(2, cfg["cam_delay"]),
            cam_luck=r.random(), cam_other=r.random(), noise=[(r.random(), r.random()) for _ in range(TICKS)],
        ))
    return rates, slots


def physics(s, rate, cfg):
    """One slot for a chosen skill: truth label, tick-by-tick object place, and the wire."""
    c, ext = s["close"], s["ext"]
    resolved = s["applied"] and (ext is None or ext > c)
    caught = resolved and s["luck"] < rate
    truth = "caught" if caught else "failed" if resolved else "none"
    failed = truth == "failed"
    pre, named = ext, "reflex" if s["ext_reflex"] else "task"
    external = True
    if failed and s["reflex"] and (ext is None or c + s["reflex_delay"] < ext):
        pre, named, external = c + s["reflex_delay"], "reflex" if s["reflex_named"] else "task", False
    closes = caught or (failed and not s["strike"])
    contact = {"caught": 0.95, "failed": 0.85 if s["strike"] else 0.70, "none": 0.0}[truth]
    place, closed = [], []
    for t in range(TICKS):
        opened = s["opens"] and pre is not None and t > pre and t > c
        closed.append(closes and t >= c and not opened)
        place.append("rest" if t < c or truth == "none" else "hand" if caught and not opened else "displaced")
    report_at = None if s["cam"] is None else c + s["cam"]
    wire = []
    for t in range(TICKS):
        a, b = s["noise"][t]
        seen = place[max(0, t - s["lag"])] == "hand"
        touch = (c <= t <= c + 1 and s["touch_luck"] < contact) or b < cfg["touch_bg"]
        if pre is not None and external and named == "reflex" and pre <= t <= pre + 1:
            touch = touch or s["push_touch"]
        cam = None
        if report_at is not None and t >= report_at:
            names = {"hand": "held", "displaced": "gone", "rest": "there"}
            cam = names[place[min(report_at, TICKS - 1)]]
            if s["cam_luck"] < cfg["cam_wrong"]:
                others = [x for x in ("held", "gone", "there") if x != cam]
                cam = others[int(s["cam_other"] * 2)]
        ack = s["index"] - 1 if s["stale"] else -1
        if s["applied"] and s["ack"] is not None and t >= s["ack"]:
            ack = s["index"]
        wire.append(dict(
            owner=named if pre is not None and pre <= t < pre + s["hold"] else "self",
            closed=closed[t], load=(a >= cfg["load_fn"]) if seen else (a < cfg["load_fp"]),
            touch=touch, ack=ack, cam=cam,
        ))
    return truth, place, wire


# ---------------------------------------------------------------- rules: wire -> flags for Loop
KEPT, MISS, VOID = "kept", "miss", "void"
UNKNOWN = "unknown"  # Loop sees void; follow-up differs


class Rule:
    """Base: returns a verdict or None each tick. Loop itself applies void-first order and the timeout."""

    native_timeout = True

    def __init__(self, g, wait, attempt):
        self.g, self.wait, self.attempt = g, wait, attempt
        self.t = 0  # observations seen
        self.since = None  # ticks since first closure
        self.pre = None  # observation at which control was first lost
        self.pre_owner = None
        self.acked = self.touched = False
        self.loads = []
        self.cam = None

    def note(self, w):
        self.t += 1
        self.acked |= w["ack"] == self.attempt
        self.touched |= w["touch"]
        self.cam = w["cam"]
        if self.pre is None and w["owner"] != "self":
            self.pre, self.pre_owner = self.t, w["owner"]
        if w["closed"] and self.since is None:
            self.since = self.t
        if w["closed"]:
            self.loads.append(w["load"])

    def base(self, w):
        if w["owner"] != "self":
            return VOID
        if w["closed"] and w["load"]:
            return KEPT
        if self.since is not None and self.t - self.since >= self.g:
            return MISS
        return MISS if self.t >= self.wait else None

    def step(self, w):
        self.note(w)
        return self.base(w)


class FailFirst(Rule):  # A
    def step(self, w):
        self.note(w)
        v = self.base(w)
        if v == VOID and ((w["closed"] and not w["load"]) or self.t >= self.wait):
            return MISS  # the void flag is withheld from Loop
        return v


class Late(Rule):
    """Provisional verdict, then extra waiting. The rule owns the timeout; Loop's is the slot end."""

    native_timeout = False
    first = at = None

    def provisional(self, w):
        if self.first is None:
            self.first = self.base(w)
            self.at = self.t
        return self.first


class Outcome(Late):  # B
    def step(self, w):
        self.note(w)
        if self.cam:
            return {"held": KEPT, "gone": MISS, "there": VOID}[self.cam]
        v = self.provisional(w)
        return v if v and self.t - self.at >= 2 + 2 * self.g else None


class Handoff(Late):  # C
    clock = 0
    last = False
    back = None

    def step(self, w):
        self.note(w)
        if w["owner"] != "self":
            return None
        self.clock += 1
        if self.pre is None:
            self.last = w["load"] if w["closed"] else self.last
            if w["closed"] and w["load"]:
                return KEPT
            if self.since is not None and self.t - self.since >= self.g:
                return MISS
            return MISS if self.clock >= self.wait else None
        self.back = self.t if self.back is None else self.back
        if w["closed"]:
            return KEPT if w["load"] else MISS if self.t - self.back >= self.g else None
        if self.since is None:
            return VOID
        return KEPT if self.last else MISS


class Dwell(Rule):  # D
    def step(self, w):
        self.note(w)
        if w["owner"] != "self":
            return VOID
        n = 1 + self.g
        if len(self.loads) >= n:
            tail = self.loads[-n:]
            if all(tail):
                return KEPT
            if not any(tail):
                return MISS
        return MISS if self.t >= self.wait else None


class Applied(Late):  # E
    def step(self, w):
        self.note(w)
        v = self.provisional(w)
        if v is None or v == VOID or self.acked:
            return v
        return VOID if self.t - self.at >= 2 * self.g else None


class Window(Late):
    """Wait g ticks past the first of closure, preemption or timeout."""

    end = None

    def ready(self):
        if self.end is None and (self.since or self.pre or self.t >= self.wait):
            self.end = self.t
        return self.end is not None and self.t - self.end >= self.g


class Causes(Window):  # F
    PRIOR = dict(caught=0.50, slip=0.15, strike=0.15, unrelated=0.10, unapplied=0.10)
    # P(feature is true | cause): rounded guesses, deliberately not the generator's numbers
    LIKE = dict(
        closed=dict(caught=0.95, slip=0.95, strike=0.03, unrelated=0.03, unapplied=0.02),
        load=dict(caught=0.90, slip=0.10, strike=0.10, unrelated=0.10, unapplied=0.10),
        touch=dict(caught=0.90, slip=0.70, strike=0.80, unrelated=0.30, unapplied=0.15),
        acked=dict(caught=0.80, slip=0.80, strike=0.80, unrelated=0.70, unapplied=0.02),
        reflex=dict(caught=0.10, slip=0.40, strike=0.40, unrelated=0.50, unapplied=0.05),
        task=dict(caught=0.10, slip=0.10, strike=0.10, unrelated=0.45, unapplied=0.05),
    )
    CAM = dict(
        held=dict(caught=0.80, slip=0.10, strike=0.10, unrelated=0.10, unapplied=0.10),
        gone=dict(caught=0.10, slip=0.80, strike=0.80, unrelated=0.10, unapplied=0.10),
        there=dict(caught=0.10, slip=0.10, strike=0.10, unrelated=0.80, unapplied=0.80),
    )

    def step(self, w):
        self.note(w)
        if not self.ready():
            return None
        facts = dict(
            closed=self.since is not None, load=2 * sum(self.loads) > len(self.loads), touch=self.touched,
            acked=self.acked, reflex=self.pre_owner == "reflex", task=self.pre_owner == "task",
        )
        post = dict(self.PRIOR)
        for cause in post:
            for name, yes in facts.items():
                p = self.LIKE[name][cause]
                post[cause] *= p if yes else 1 - p
            if self.cam:
                post[cause] *= self.CAM[self.cam][cause]
        mass = {KEPT: post["caught"], MISS: post["slip"] + post["strike"],
                VOID: post["unrelated"] + post["unapplied"]}
        return max((KEPT, MISS, VOID), key=mass.get)


class Conservative(Window):  # G
    def step(self, w):
        self.note(w)
        if not self.ready():
            return None
        if self.pre or not self.acked or not self.loads or len(set(self.loads)) > 1:
            return UNKNOWN
        return KEPT if self.loads[-1] else MISS


class Hierarchy(Window):  # H
    def step(self, w):
        self.note(w)
        if not self.ready():
            return None
        if self.loads:
            child = KEPT if 2 * sum(self.loads) > len(self.loads) else MISS
        elif self.touched and self.pre_owner != "task":
            child = MISS
        elif self.pre:
            child = VOID
        else:
            child = MISS if self.acked else VOID
        if child == VOID and self.cam in ("held", "gone"):
            return KEPT if self.cam == "held" else MISS
        return child


RULES = dict(base=Rule, A=FailFirst, B=Outcome, C=Handoff, D=Dwell, E=Applied, F=Causes, G=Conservative,
             H=Hierarchy)


def make_rule(method, setting=None):
    g, wait = setting or TUNED[method]
    return lambda attempt: RULES[method](g, wait, attempt)


# ---------------------------------------------------------------- one block through Loop
FLAGS = {KEPT: dict(caught=True), MISS: dict(done=True), VOID: dict(void=True), UNKNOWN: dict(void=True), None: {}}


def view(subject, verdict=None):
    return dict(dict(subject=subject, caught=False, done=False, void=False), **FLAGS[verdict])


def follow_up(verdict, place, retry_same, retry_best):
    if verdict == KEPT:
        return 1.0 if place == "hand" else 0.0
    if verdict == MISS:
        return 0.75 * retry_best
    if verdict == UNKNOWN:
        return 0.65 * (1 if place == "hand" else retry_best)
    return float(retry_same) if place == "rest" else 0.0


def simulate(rule_for, cfg, seed, tamper=None, trace=None):
    """rule_for builds a per-attempt rule. tamper(i, wires) may alter the wire for controls only."""
    rates, slots = world(cfg, seed)
    loop = Loop()
    right = dict(caught=0, failed=0, none=0)
    total = dict(right)
    blamed = 0
    utility = settle = 0.0
    for s in slots:
        subject = f"obj{s['index']}"
        rule = rule_for(s["index"])
        within = rule.wait if rule.native_timeout else TICKS
        offer = {k: dict(act=k, expect=dict(caught=True), until=dict(done=True), void=dict(void=True),
                         within=within) for k in SKILLS}
        bet = loop.tick(view(subject), lambda _: offer)["bet"]
        skill = bet["id"]
        truth, place, wire = physics(s, rates[skill], cfg)
        if tamper:
            wire = tamper(s["index"], wire)
        verdict, at = VOID, TICKS - 1
        for t in range(1, TICKS):
            said = rule.step(dict(wire[t]))
            out = loop.tick(view(subject, said), lambda _: None)
            if subject not in loop.pending:
                result = out["result"]
                verdict = said if result is None else KEPT if result["kept"] else MISS
                at = t
                break
        else:
            loop.tick(view(subject, VOID), lambda _: None)  # slot over, still unsettled: no credit
        best = max(SKILLS, key=lambda k: loop.score[k][0] / sum(loop.score[k]))
        gain = follow_up(verdict, place[at], s["retry"] < rates[skill], s["retry"] < rates[best])
        utility += gain * (1 - 0.01 * at)
        settle += at
        total[truth] += 1
        credit = verdict if verdict in (KEPT, MISS) else "none"
        right[truth] += credit == {"caught": KEPT, "failed": MISS, "none": "none"}[truth]
        blamed += truth == "none" and verdict == MISS
        if trace is not None:
            trace.append(dict(slot=s["index"], skill=skill, truth=truth, verdict=verdict, at=at, gain=gain, wire=wire))
    present = [k for k in total if total[k]]
    return {
        "score": round(sum(right[k] / total[k] for k in present) / len(present), 9),
        "metrics": {
            "utility": round(utility / SLOTS, 6),
            "false_blame": round(blamed / max(1, total["none"]), 6),
            "excused_failures": round(1 - right["failed"] / max(1, total["failed"]), 6),
            "settle_tick": round(settle / SLOTS, 4),
            "n_caught": total["caught"], "n_failed": total["failed"], "n_none": total["none"],
            "ok_caught": right["caught"], "ok_failed": right["failed"], "ok_none": right["none"],
            "slots": SLOTS,
        },
    }


def evaluate(method, regime, seed):
    return simulate(make_rule(method), REGIMES[regime], seed)
