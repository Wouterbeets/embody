"""L10: remember a new failure without forgetting old expertise.

One skill, 240 opportunities per episode, attempt or withhold. Withholding costs a little and reveals nothing.
make_world() and play() never see a method name. make_policy() is the only place where one is read.
Synthetic: no contact, perception or physics.
"""

import math
import random

REGIMES = ("clean noisy skill", "abrupt reversal", "alternating contexts")
EPISODES, WARM, STEPS = 60, 30, 240
KEPT, MISSED, WITHHELD = 1.0, -1.0, -0.2
BREAK_EVEN = 0.4
CUE_ACCURACY, BLOCK = 0.9, (10, 40)
MAX_GAP = 120

# Chosen by tune.py on development episodes only, with an equal budget per arm.
PARAMS = {
    "base": {"rate": 0.4438, "boost": 0.0, "threshold": 0.11, "cool": 3, "backoff": 1.0},
    "A": {"threshold": 0.625, "cool": 2, "backoff": 1.5},
    "B": {"threshold": 0.381, "cool": 3, "backoff": 1.0, "size": 5},
    "C": {"threshold": 0.22, "cool": 12, "backoff": 2.0, "keep": 0.7071, "prior": 0.309, "strength": 0.5758},
    "D": {"threshold": 0.398, "cool": 12, "backoff": 1.0, "hazard": 0.0694, "prior": 0.681, "strength": 2.4124},
    "E": {"rate": 0.2936, "boost": 0.0, "threshold": 0.177, "cool": 8, "backoff": 1.0},
    "F": {"limit": 4, "threshold": 0.001, "cool": 8, "backoff": 1.0},
    "G": {"threshold": 0.322, "cool": 5, "backoff": 1.0},
    "H": {"rate": 0.3167, "boost": 0.0, "threshold": 0.202, "debounce": 1},
}
# Logistic weights for G, fitted on outcomes attempted in the same development episodes.
WEIGHTS = [-1.3385, 0.4082, 1.1863, 2.0526, -0.2513, -0.6209, -0.9283]


# ---------- world: every random draw happens here, before any policy exists ----------
def make_world(regime, rng, cue_accuracy=CUE_ACCURACY, block=BLOCK):
    good, bad = rng.uniform(0.65, 0.95), rng.uniform(0.05, 0.25)
    t1 = rng.randint(30, 120)
    t2 = t1 + rng.randint(40, 160)
    context, left, contexts = 0, rng.randint(*block), []
    for _ in range(STEPS):
        if not left:
            context, left = 1 - context, rng.randint(*block)
        contexts.append(context)
        left -= 1
    if regime == "clean noisy skill":
        chance = [good] * STEPS
    elif regime == "abrupt reversal":
        chance = [bad if t1 <= t < t2 else good for t in range(STEPS)]
    elif regime == "alternating contexts":
        chance = [bad if c else good for c in contexts]
    else:
        raise ValueError(regime)
    contexts = [0] * WARM + contexts
    chance = [good] * WARM + chance
    cues = [c if rng.random() < cue_accuracy else 1 - c for c in contexts]
    kept = [rng.random() < p for p in chance]
    return chance, cues, kept


# ---------- memories: trust value from attempted outcomes only ----------
class Recency:
    """Exponentially weighted success rate; boost is the trust floor after a kept probe."""

    def __init__(self, rate, boost=0.0):
        self.v, self.rate, self.boost = 0.75, rate, boost

    def value(self):
        return self.v

    def learn(self, ok, probe):
        self.v += self.rate * (ok - self.v)
        if probe and ok:
            self.v = max(self.v, self.boost)

    def idle(self):
        pass


class Lifetime(Recency):
    def __init__(self):
        self.kept, self.missed = 1, 1  # as in embody.Loop

    def value(self):
        return self.kept / (self.kept + self.missed)

    def learn(self, ok, probe):
        if ok:
            self.kept += 1
        else:
            self.missed += 1


class Window(Recency):
    def __init__(self, size):
        self.size, self.last = size, []

    def value(self):
        return sum(self.last) / len(self.last) if self.last else 0.75

    def learn(self, ok, probe):
        self.last.append(int(ok))
        if len(self.last) > self.size:
            self.last.pop(0)


class Fading(Recency):
    """Beta counts; evidence fades at every opportunity, so an old verdict relaxes to the prior."""

    def __init__(self, keep, prior, strength):
        self.keep, self.a0, self.b0 = keep, prior * strength, (1 - prior) * strength
        self.k = self.m = 0.0

    def value(self):
        a, b = self.a0 + self.k, self.b0 + self.m
        return a / (a + b)

    def learn(self, ok, probe):
        self.idle()
        if ok:
            self.k += 1
        else:
            self.m += 1

    def idle(self):
        self.k *= self.keep
        self.m *= self.keep


class ChangePoint(Recency):
    """Run-length posterior with Beta-Bernoulli segments. Tiny hypotheses are dropped."""

    def __init__(self, hazard, prior, strength):
        self.h, self.a0, self.n0 = hazard, prior * strength, strength
        self.fresh = 1.0  # probability that no outcome has been seen since the last change
        self.runs = []  # (probability, kept + a0, outcomes + n0) for older segments
        self.old = 0.0  # their summed probability * success rate

    def value(self):
        return self.fresh * self.a0 / self.n0 + self.old

    def idle(self):
        stay = 1 - self.h
        self.fresh = self.fresh * stay + self.h
        self.old *= stay
        self.runs = [(w * stay, a, n) for w, a, n in self.runs]

    def learn(self, ok, probe):
        # The chance of a change is applied before this outcome is weighed.
        stay = 1 - self.h
        segments = [(self.fresh + self.h / stay, self.a0, self.n0)] + self.runs
        if ok:
            runs = [(w * a / n, a + 1, n + 1) for w, a, n in segments]
        else:
            runs = [(w * (n - a) / n, a, n + 1) for w, a, n in segments]
        total = sum([r[0] for r in runs])
        runs = [r for r in runs if r[0] > 0.001 * total]
        total = sum([r[0] for r in runs])
        self.runs = [(w / total, a, n) for w, a, n in runs]
        self.fresh, self.old = 0.0, sum([w * a / n for w, a, n in self.runs])


class Streak(Recency):
    def __init__(self, limit):
        self.limit, self.n = limit, 0

    def value(self):
        return 1 - self.n / self.limit

    def learn(self, ok, probe):
        self.n = 0 if ok else self.n + 1


# ---------- shell: closed, open, one probe ----------
class Shell:
    def __init__(self, memory, threshold, cool, backoff):
        self.memory, self.threshold = memory, threshold
        self.cool, self.backoff = cool, backoff
        self.open, self.gap, self.wait = False, cool, 0

    def act(self, cue):
        if self.open and self.memory.value() >= self.threshold:
            self.open = False  # only memories that change while idle get here
        return not self.open or self.wait <= 0

    def learn(self, cue, attempted, ok):
        if not attempted:
            self.memory.idle()
            self.wait -= 1
            return
        probe = self.open
        self.memory.learn(ok, probe)
        if ok:
            self.open = False
        elif probe:
            self.gap = min(MAX_GAP, self.gap * self.backoff)
            self.wait = self.gap
        elif self.memory.value() < self.threshold:
            self.open, self.gap, self.wait = True, self.cool, self.cool


class Keyed:
    """One complete shell per cue value."""

    def __init__(self, build):
        self.shells = (build(), build())

    def act(self, cue):
        return self.shells[cue].act(cue)

    def learn(self, cue, attempted, ok):
        self.shells[cue].learn(cue, attempted, ok)


class Rearm(Keyed):
    """Keyed trust; a probe is released once per debounced re-entry into a context, never by time."""

    def __init__(self, build, debounce):
        super().__init__(build)
        self.debounce, self.place, self.last, self.run = debounce, 0, 0, 0
        self.missed = False  # already missed during the current run of equal cues

    def act(self, cue):
        if cue == self.last:
            self.run += 1
        else:
            self.last, self.run, self.missed = cue, 1, False
        if cue != self.place and self.run >= self.debounce:
            self.place = cue
            if not self.missed:
                self.shells[cue].wait = 0
        return self.shells[cue].act(cue)

    def learn(self, cue, attempted, ok):
        shell = self.shells[cue]
        shell.learn(cue, attempted, ok)
        if attempted and not ok:
            self.missed = True
            if shell.open:
                shell.wait = math.inf


class Forecast(Recency):
    """Frozen logistic forecast of the next outcome from keyed and unkeyed summaries."""

    def __init__(self, weights):
        self.w, self.cue = weights, 0
        self.fast = self.slow = 0.75
        self.key = [0.75, 0.75]
        self.streak = self.age = 0

    def features(self):
        return (1.0, self.fast, self.slow, self.key[self.cue], self.key[1 - self.cue],
                min(self.streak, 5) / 5, math.log1p(self.age) / 5)

    def value(self):
        return 1 / (1 + math.exp(-sum(w * x for w, x in zip(self.w, self.features()))))

    def idle(self):
        self.age += 1

    def learn(self, ok, probe):
        self.fast += 0.4 * (ok - self.fast)
        self.slow += 0.05 * (ok - self.slow)
        self.key[self.cue] += 0.2 * (ok - self.key[self.cue])
        self.streak, self.age = 0 if ok else self.streak + 1, 0


class Gate(Shell):
    """Shell around a forecast that depends on the cue, so it may open before the next miss."""

    def act(self, cue):
        self.memory.cue = cue
        if not self.open and self.memory.value() < self.threshold:
            self.open, self.gap, self.wait = True, self.cool, self.cool
        return super().act(cue)


def make_policy(method, params=None, weights=None):
    p = dict(PARAMS[method] if params is None else params)
    if method == "G":
        return Gate(Forecast(WEIGHTS if weights is None else weights), **p)
    shell = [p.pop(k, d) for k, d in (("threshold", 0.5), ("cool", math.inf), ("backoff", 1.0))]
    debounce = p.pop("debounce", None)
    memory = {"base": Recency, "A": Lifetime, "B": Window, "C": Fading, "D": ChangePoint,
              "E": Recency, "F": Streak, "H": Recency}[method]

    def build():
        return Shell(memory(**p), *shell)

    if method == "E":
        return Keyed(build)
    if method == "H":
        return Rearm(build, debounce)
    return build()


# ---------- evaluator ----------
def play(world, policy, withheld_cost=WITHHELD):
    chance, cues, kept = world
    for cue, ok in zip(cues[:WARM], kept[:WARM]):
        policy.act(cue)
        policy.learn(cue, True, ok)
    gain = 0.0
    misses = attempts = good = good_withheld = bad_attempted = 0
    for p, cue, ok in zip(chance[WARM:], cues[WARM:], kept[WARM:]):
        go = policy.act(cue)
        policy.learn(cue, go, ok if go else None)
        good += p >= BREAK_EVEN
        if go:
            attempts += 1
            misses += not ok
            gain += KEPT if ok else MISSED
            bad_attempted += p < BREAK_EVEN
        else:
            gain += withheld_cost
            good_withheld += p >= BREAK_EVEN
    return (gain / STEPS + 1) / 2, misses, attempts, good, good_withheld, bad_attempted


def worlds(regime, seed, episodes=EPISODES, **world):
    rng = random.Random(seed)
    return [make_world(regime, rng, **world) for _ in range(episodes)]


def summarise(rows):
    n = len(rows)
    scores = sorted(r[0] for r in rows)
    _, misses, attempts, good, withheld, attempted_bad = map(sum, zip(*rows))
    bad = n * STEPS - good
    return {
        "score": sum(scores) / n,
        "metrics": {
            "opportunities": n * STEPS, "attempts": attempts, "misses": misses,
            "withheld_good": withheld / good if good else 0.0,
            "attempted_bad": attempted_bad / bad if bad else 0.0,
            "bad_opportunities": bad,
            "p10_episode_score": scores[n // 10],
        },
    }


def evaluate(method, regime, seed):
    return summarise([play(w, make_policy(method)) for w in worlds(regime, seed)])
