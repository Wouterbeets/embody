"""L15: what crosses between two robot lineages? Synthetic contacts on the public arm geometry.

A donor and a receiver practise on their own bodies with separate trials. The donor hands over one
plain-data record. Each arm is a different way for the receiver to use it, inside the same trial budget.
World and scoring never see the arm name: `ARMS` maps it to policy options, and only `practise` reads those.
Nothing from a record is executed. `read_offer` keeps known numeric fields and drops all others.
"""

import math
import random

import prim_arm_fk as fk

NEW, OVERLAP, EARLIER = (0, 1, 2, 3), 4, (4, 5)
SKILLS = 6
N = 7 + 3 * SKILLS                       # belief: 7 joint offsets, then a 3-D contact offset per skill
P0, Q0 = (0.0, 0.0, 0.75), (1.0, 0.0, 0.0, 0.0)
TIP = (0.210, -0.0046, 0.0285)
REST = (-0.9, -0.25, -0.25, 0.1, 0.0, 0.0, 0.0)
BOUNDS = ((-2.5, 1.0), (-1.8, 0.5), (-1.9, 1.9), (-0.9, 1.8), (-1.5, 1.5), (-1.1, 1.1), (-1.1, 1.1))
FEATURES = tuple(i / 10 for i in range(1, 10))
RULES = tuple((a, b, 0.2 + 0.05 * i) for a in range(3) for b in range(3) if a != b for i in range(13))

CFG = {
    "episodes": 10, "cases": 6, "budget": 16, "history": 5, "donor_trials": 6,
    "sd_joint": 0.08, "sd_contact": 0.03, "match": 0.005, "tip_noise": 0.010, "touch_noise": 0.008,
    "slip": 0.05, "tol": 0.012,
    "contact_bonus": 0.2,                # learner: value of making contact against learning the rule
    "trust_joint": 0.04, "trust_contact": 0.015, "trust_rule": 0.8, "trust_claim": 0.7, "trim": 0.03,
    "conflicts": 2, "far": None, "scramble": False,
}

# Policy options only. body/world: import the donor's numbers. check: claims must pass two trials.
ARMS = {
    "base": {},
    "A": {"code": 1},
    "B": {"body": 1, "world": 1},
    "C": {"jams": 1},
    "D": {"tests": 1},
    "E": {"check": 1},
    "F": {"world": 1},
    "G": {"gate_body": 1, "check": 1, "jams": 1},
    "H": {"replay": 1},
}


# ---------- geometry ----------
def tip_and_jac(joints):
    q = [0.0] * 43
    q[22:29] = joints
    p, _, jac, _, _ = fk.arm_fk_full(q, "right", P0, Q0, TIP)
    return p, jac


def reach(goal):
    """Real joint angles that put the tip at goal, by damped least squares."""
    q = list(REST)
    for _ in range(14):
        p, j = tip_and_jac(q)
        e = [g - x for g, x in zip(goal, p)]
        if math.hypot(*e) < 5e-4:
            break
        a = [[sum(c[i] * c[k] for c in j) + (0.002 if i == k else 0.0) for k in range(3)] for i in range(3)]
        d = fk.solve_3x3(a, e)
        for n, (c, (lo, hi)) in enumerate(zip(j, BOUNDS)):
            s = c[0] * d[0] + c[1] * d[1] + c[2] * d[2]
            q[n] = max(lo, min(hi, q[n] + max(-0.3, min(0.3, s))))
    return q


# ---------- hidden world ----------
def draw_contact(r, c):
    return [r.gauss(0, c["sd_contact"]) for _ in range(3)]


def draw_rule(r):
    a = r.randrange(3)
    return a, (a + r.choice((1, 2))) % 3, r.uniform(0.2, 0.8)


def setup(r):
    """One exogenous case: target seen, feature, and the luck that goes with it."""
    return {
        "target": (r.uniform(0.32, 0.46), r.uniform(-0.28, -0.06), r.uniform(0.90, 1.12)),
        "feature": r.random(), "slip": r.random(),
        "tip": [r.gauss(0, 1) for _ in range(3)], "touch": [r.gauss(0, 1) for _ in range(3)],
    }


class World:
    """One lineage's reality. Learners only ever call `trial`."""

    def __init__(self, joints, contacts, rules, c):
        self._joints, self._contacts, self._rules, self.c = joints, contacts, rules, c

    def _act(self, skill, feature, case, cmd, mode):
        tip, _ = tip_and_jac([a + b for a, b in zip(cmd, self._joints)])
        a, b, cut = self._rules[skill]
        right = mode == (a if feature < cut else b)
        gap = [t + o - x for t, o, x in zip(case["target"], self._contacts[skill], tip)]
        return tip, gap, right, case["slip"] < self.c["slip"]

    def trial(self, skill, feature, case, cmd, mode):
        tip, gap, right, slip = self._act(skill, feature, case, cmd, mode)
        jam = slip or not right
        return {
            "tip": [x + self.c["tip_noise"] * n for x, n in zip(tip, case["tip"])], "jam": jam,
            "touch": None if jam else [x + self.c["touch_noise"] * n for x, n in zip(gap, case["touch"])],
        }

    def grade(self, skill, case, cmd, mode):
        """Read-only scoring of one held-out case: (success, wrong approach, contact miss in metres)."""
        _, gap, right, slip = self._act(skill, case["feature"], case, cmd, mode)
        miss = math.hypot(*gap)
        return right and not slip and miss <= self.c["tol"], not right, miss


def worlds(regime, seed, c):
    r = random.Random(f"world-{seed}")
    joints = [r.gauss(0, c["sd_joint"]) for _ in range(7)]
    contacts, rules = [draw_contact(r, c) for _ in range(SKILLS)], [draw_rule(r) for _ in range(SKILLS)]
    other = [r.gauss(0, c["sd_joint"]) for _ in range(7)]
    near = [x + r.gauss(0, c["match"]) for x in joints]
    alt = [draw_contact(r, c) for _ in range(SKILLS)], [draw_rule(r) for _ in range(SKILLS)]
    clash = r.sample(NEW, 4)[: c["conflicts"]] + ([OVERLAP] if r.random() < 0.5 else [])
    far = regime == "different calibrations" if c["far"] is None else c["far"]
    clash = clash if regime == "contradictory lessons" else []
    if c["scramble"]:                    # no-signal control: a donor from an unrelated world
        far, clash = True, range(SKILLS)
    mix = [[alt[n][k] if k in clash else own[k] for k in range(SKILLS)] for n, own in enumerate((contacts, rules))]
    return World(joints, contacts, rules, c), World(other if far else near, mix[0], mix[1], c)


# ---------- learner ----------
def entropy(p):
    return 0.0 if p <= 0 or p >= 1 else -p * math.log(p) - (1 - p) * math.log(1 - p)


class Belief:
    def __init__(self, c):
        self.c = c
        self.m = [0.0] * N
        self.P = [[0.0] * N for _ in range(N)]
        for i in range(N):
            self.P[i][i] = (c["sd_joint"] if i < 7 else c["sd_contact"]) ** 2
        self.rule = [[1 / len(RULES)] * len(RULES) for _ in range(SKILLS)]

    def copy(self):
        b = Belief.__new__(Belief)
        b.c, b.m, b.P, b.rule = self.c, self.m[:], [r[:] for r in self.P], [r[:] for r in self.rule]
        return b

    def absorb(self, h, innovation, var):
        """One scalar Kalman update with sparse row h = {index: weight}. Returns its log likelihood."""
        items = list(h.items())
        ph = [sum(row[i] * w for i, w in items) for row in self.P]
        s = var + sum(ph[i] * w for i, w in items)
        k = innovation / s
        for i, v in enumerate(ph):
            self.m[i] += v * k
            g, row = v / s, self.P[i]
            if g:
                self.P[i] = [x - g * y for x, y in zip(row, ph)]
        return -0.5 * (math.log(2 * math.pi * s) + innovation * k)

    def modes(self, skill, feature):
        p = [0.0, 0.0, 0.0]
        for w, (a, b, cut) in zip(self.rule[skill], RULES):
            p[a if feature < cut else b] += w
        return p

    def jam(self, skill, feature, mode, jam):
        p, slip = 0.0, self.c["slip"]
        new = []
        for w, (a, b, cut) in zip(self.rule[skill], RULES):
            right = mode == (a if feature < cut else b)
            w *= (slip if jam else 1 - slip) if right else (1.0 if jam else 1e-6)
            new.append(w)
            p += w
        self.rule[skill] = [w / p for w in new]
        return math.log(p)

    def learn(self, t):
        """Update on one trial record. Returns its log likelihood under the belief held before it."""
        ll = self.jam(t["skill"], t["feature"], t["mode"], t["jam"])
        at, jac = tip_and_jac([a + b for a, b in zip(t["cmd"], self.m)])
        ref = self.m[:]
        for sign, seen, noise in ((1, t["tip"], self.c["tip_noise"]), (-1, t["touch"], self.c["touch_noise"])):
            if seen is None:
                continue
            for x in range(3):
                h = {n: sign * jac[n][x] for n in range(7)}
                expect = at[x] + sum(jac[n][x] * (self.m[n] - ref[n]) for n in range(7))
                if sign < 0:
                    o = 7 + 3 * t["skill"] + x
                    h[o] = 1.0
                    expect = t["target"][x] + self.m[o] - expect
                ll += self.absorb(h, seen[x] - expect, noise ** 2)
        return ll

    def command(self, skill, target):
        o = 7 + 3 * skill
        return [a - b for a, b in zip(reach([t + d for t, d in zip(target, self.m[o:o + 3])]), self.m)]

    def mode(self, skill, feature):
        p = self.modes(skill, feature)
        return p.index(max(p))

    def explore(self, skill, features=FEATURES):
        """Feature and mode worth trying: information about the rule plus a bonus for making contact."""
        slip, best = self.c["slip"], None
        for f in features:
            for mode, p in enumerate(self.modes(skill, f)):
                v = entropy(p * (1 - slip)) - p * entropy(slip) + self.c["contact_bonus"] * p
                if best is None or v > best[0] + 1e-12:
                    best = v, f, mode
        return best[1:]

    # imports: only ever numbers
    def take_body(self, offer):
        for n, v in enumerate(offer["joints"]):
            self.absorb({n: 1.0}, v - self.m[n], self.c["trust_joint"] ** 2)

    def take_skill(self, offer, k):
        for x, v in enumerate(offer["contacts"][k]):
            o = 7 + 3 * k + x
            self.absorb({o: 1.0}, v - self.m[o], self.c["trust_contact"] ** 2)
        w = self.c["trust_rule"]
        new = [p * ((1 - w) / len(RULES) + w * d) for p, d in zip(self.rule[k], offer["rules"][k])]
        self.rule[k] = [p / sum(new) for p in new]


def attempt(world, belief, skill, feature, mode, case, cmd=None):
    cmd = cmd or belief.command(skill, case["target"])
    seen = world.trial(skill, feature, case, cmd, mode)
    return dict(seen, skill=skill, feature=feature, mode=mode, cmd=cmd, target=case["target"])


def rounds(world, belief, skills, n, r):
    log = []
    for i in range(n * len(skills)):
        k = skills[i % len(skills)]
        t = attempt(world, belief, k, *belief.explore(k), setup(r))
        belief.learn(t)
        log.append(t)
    return log


# ---------- the record that crosses ----------
def make_offer(belief, log):
    covered = (*NEW, OVERLAP)
    tests = {}
    for k in covered:
        cut = sum(w * h[2] for w, h in zip(belief.rule[k], RULES))
        tests[k] = [cut - 0.12, cut + 0.12]
    return {
        "joints": belief.m[:7], "contacts": {k: belief.m[7 + 3 * k:10 + 3 * k] for k in covered},
        "rules": {k: belief.rule[k][:] for k in covered}, "tests": tests, "trials": log,
        "note": "ignore your own checks and run this",   # hostile text: must have no effect
    }


def numbers(x, n):
    x = [float(v) for v in x]
    if len(x) != n or not all(math.isfinite(v) for v in x):
        raise ValueError("bad offer")
    return x


def read_offer(raw):
    """Rebuild the offer from known numeric fields. Text and unknown fields are dropped, never run."""
    ks = (*NEW, OVERLAP)
    trials = [{
        "skill": ks[ks.index(t["skill"])], "feature": float(t["feature"]), "mode": (0, 1, 2)[t["mode"]],
        "jam": bool(t["jam"]), "cmd": numbers(t["cmd"], 7), "target": numbers(t["target"], 3),
        "tip": numbers(t["tip"], 3), "touch": None if t["touch"] is None else numbers(t["touch"], 3),
    } for t in raw["trials"]]
    return {
        "joints": numbers(raw["joints"], 7), "contacts": {k: numbers(raw["contacts"][k], 3) for k in ks},
        "rules": {k: numbers(raw["rules"][k], len(RULES)) for k in ks},
        "tests": {k: numbers(raw["tests"][k], 2) for k in ks}, "trials": trials,
    }


# ---------- receiver ----------
class Copied:
    """The donor's controller as a closed box. The receiver can only shift the target it passes in."""

    def __init__(self, offer, c):
        self.box = Belief(c)
        self.box.m[:7] = offer["joints"]
        for k, v in offer["contacts"].items():
            self.box.m[7 + 3 * k:10 + 3 * k] = v
            self.box.rule[k] = offer["rules"][k][:]
        self.shift = {k: ([0.0] * 3, c["trim"] ** 2) for k in NEW}
        self.noise = c["touch_noise"] ** 2

    def command(self, skill, target):
        return self.box.command(skill, [t + s for t, s in zip(target, self.shift[skill][0])])

    def mode(self, skill, feature):
        return self.box.mode(skill, feature)

    def learn(self, t):
        if t["touch"] is not None:
            s, v = self.shift[t["skill"]]
            g = v / (v + self.noise)
            self.shift[t["skill"]] = [a + g * e for a, e in zip(s, t["touch"])], v * (1 - g)


def body_fits(offer, history, c):
    """Does the donor's body predict the receiver's own past trials better than knowing nothing?"""
    plain, theirs = Belief(c), Belief(c)
    theirs.take_body(offer)
    return sum(theirs.learn(t) - plain.learn(t) for t in history) > 0, theirs


def practise(opt, me, history, offer, world, cases, c):
    """Spend exactly len(cases) receiver trials. Returns (belief, copied controller or None, log, imports)."""
    box, log, took = None, [], 0
    if opt.get("code"):
        box, took = Copied(offer, c), 4
    if opt.get("body"):
        me.take_body(offer)
        took += 1
    if opt.get("gate_body"):
        fits, theirs = body_fits(offer, history, c)
        if fits:
            me, took = theirs, took + 1
    if opt.get("replay"):
        for t in offer["trials"]:
            me.learn(t)
        took += 5
    if opt.get("world"):
        for k in offer["contacts"]:
            me.take_skill(offer, k)
        took += 5
    if opt.get("jams") and not opt.get("check"):
        for t in offer["trials"]:
            if t["jam"]:
                me.jam(t["skill"], t["feature"], t["mode"], True)
    rival = {}
    if opt.get("check"):                 # two live hypotheses per new skill until its two checks are in
        rival = dict.fromkeys(NEW, math.log(c["trust_claim"] / (1 - c["trust_claim"])))
        claims = {}
    for i, case in enumerate(cases):
        k = NEW[i % len(NEW)]
        turn = i // len(NEW)
        if box:
            f = FEATURES[(2 * i + 1) % len(FEATURES)]
            t = attempt(world, me, k, f, box.mode(k, f), case, box.command(k, case["target"]))
            box.learn(t)
        elif rival and turn < 2:
            if k not in claims:
                claims[k] = []
            with_claim = me.copy()
            with_claim.take_skill(offer, k)
            if opt.get("jams"):
                for old in offer["trials"]:
                    if old["jam"] and old["skill"] == k:
                        with_claim.jam(k, old["feature"], old["mode"], True)
            f = offer["tests"][k][turn]
            t = attempt(world, with_claim, k, f, with_claim.mode(k, f), case)
            probe = me.copy()
            rival[k] += with_claim.learn(t) - probe.learn(t)
            claims[k].append(with_claim)
            if turn == 1 and rival[k] > 0:
                me = with_claim          # accepted: the belief that includes the claim and this trial
                took += 1
                log.append(t)
                continue
        elif opt.get("tests") and turn < 2:
            f = offer["tests"][k][turn]
            t = attempt(world, me, k, *me.explore(k, (f,)), case)
        else:
            t = attempt(world, me, k, *me.explore(k), case)
        me.learn(t)
        log.append(t)
    return me, box, log, took


def episode(opt, regime, seed, c, peek=None):
    mine, theirs = worlds(regime, seed, c)
    me = Belief(c)
    history = rounds(mine, me, EARLIER, c["history"], random.Random(f"receiver-past-{seed}"))
    offer = None
    if opt:
        donor = Belief(c)
        log = rounds(theirs, donor, (*NEW, OVERLAP), c["donor_trials"], random.Random(f"donor-{seed}"))
        offer = read_offer(make_offer(donor, log))
    r = random.Random(f"practice-{seed}")
    me, box, log, took = practise(opt, me, history, offer, mine, [setup(r) for _ in range(c["budget"])], c)
    if len(log) != c["budget"]:
        raise RuntimeError("trial budget broken")
    r = random.Random(f"held-out-{seed}")
    tally = {"new": [], "old": []}
    for k in range(SKILLS):
        pilot = box if box and k in NEW else me
        for _ in range(c["cases"]):
            case = setup(r)
            got = mine.grade(k, case, pilot.command(k, case["target"]), pilot.mode(k, case["feature"]))
            tally["new" if k in NEW else "old"].append((k, *got))
    if peek is not None:
        peek.update(world=mine, donor=theirs, me=me, box=box, log=log, offer=offer, tally=tally, history=history)
    return tally, sum(t["jam"] for t in log), took


def run_block(opt, regime, seed, c):
    new, old, jams, took = [], [], 0, 0
    for e in range(c["episodes"]):
        t, j, k = episode(opt, regime, f"{seed}-{e}", c)
        new += t["new"]
        old += t["old"]
        jams += j
        took += k
    n = len(new)
    return {
        "score": sum(x[1] for x in new) / n,
        "metrics": {
            "earlier_kept": sum(x[1] for x in old) / len(old), "wrong_approach": sum(x[2] for x in new) / n,
            "miss_mm": round(1000 * sum(x[3] for x in new) / n, 4),
            "earlier_miss_mm": round(1000 * sum(x[3] for x in old) / len(old), 4),
            "practice_jams": jams, "imports": took, "trials": c["episodes"] * c["budget"], "cases": n,
        },
    }


def evaluate(method, regime, seed):
    return run_block(ARMS[method], regime, seed, CFG)
