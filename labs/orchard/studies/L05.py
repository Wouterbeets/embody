"""L05: can touch teach distance? Synthetic pushes, public G1 arm Jacobian; not evidence about a physical robot.

world() draws everything external (targets, bias, obstacles, stiffness, all sensor noise) from the seed before any policy acts.
push() is physics: it sees a commanded endpoint, never a method name. POLICY maps a method name to learner settings and is
used only to build the Learner. Units: metres, newtons, newton-metres.
"""

import math
import random

import prim_arm_fk as fk

EPISODES, PRACTICE, HELD = 64, 8, 4
STEP, STANDOFF, OVER, TICKS = 0.004, 0.16, 0.03, 70
KC, FMAX, CAP = 800.0, 20.0, 0.08
TOL, DEEP = 0.015, 0.025
BLOCK, NOISE = 0.6, 1.0  # wrong-link rate in its own regime; multiplier on joint-torque and position noise
RIGID, SOFT, WRONG = "rigid handle", "compliant target", "wrong link hits first"

COMMON = {
    "detect": "both", "stall": 0.0015, "load": 1.0, "run": 2, "gain": 0.35, "clip": 0.01,
    "veto": None, "agree": None, "onset": False, "censor": False, "pool": False, "learn": True, "prior": 1.0, "mad": 3.0, "reach": 1.0,
}
POLICY = {
    "base": {},
    "A": {"detect": "stall"},
    "B": {"detect": "load", "load": 4.0},
    "C": {"detect": "cusum", "slack": 4.0, "alarm": 8.0},
    "D": {"veto": 2.0},
    "E": {"agree": 0.05},
    "F": {"onset": True},
    "G": {"censor": True},
    "H": {"pool": True, "prior": 10.0},
}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def unit(v):
    n = math.sqrt(dot(v, v))
    return tuple(x / n for x in v)


def signatures(r):
    """Joint torque per newton of push-back along the approach, for a contact at the tip, palm or forearm."""
    lo = (-1.1, 0.0, -0.4, -0.3, -0.5, -0.4, -0.4)
    hi = (-0.3, 0.5, 0.4, 0.6, 0.5, 0.4, 0.4)
    q = [0.0] * 43
    q[15:22] = [r.uniform(a, b) for a, b in zip(lo, hi)]
    base = ((0, 0, 0.75), (1, 0, 0, 0))
    tip, rot, jac, _, _ = fk.arm_fk_full(q, "left", *base, (0.210, 0.0046, 0.0285))
    ahead = fk.quat_rot(rot, (1.0, 0.0, 0.0))
    believed = unit(tuple(a + r.gauss(0, 0.12) for a in ahead))
    actual = unit(tuple(a + r.gauss(0, 0.10) for a in believed))
    palm = fk.arm_fk_full(q, "left", *base, (0.100, 0.003, -0.035))[2]
    q[19:22] = [0.0] * 3  # the forearm does not move with the wrist, so a wrist-zero frame is bolted to it
    forearm = fk.arm_fk_full(q, "left", *base, (-0.084, 0.0, -0.035))[2][:4] + [(0.0, 0.0, 0.0)] * 3
    jacs = {"tip": jac, "palm": palm, "forearm": forearm}
    return tuple({k: [-dot(j, d) for j in v] for k, v in jacs.items()} for d in (believed, actual))


def world(regime, seed):
    """All exogenous events. Nothing here depends on what the learner does."""
    r = random.Random(seed)
    episodes = []
    for e in range(EPISODES):
        biased = e % 2
        offset = slope = 0.0
        if biased:
            offset, slope = r.choice((-1, 1)) * r.uniform(0.020, 0.045), r.gauss(0, 0.06)
        ledge, look = r.uniform(0.01, 0.06), r.gauss(0, 0.01)
        practice = []
        for _ in range(PRACTICE):
            depth = r.uniform(0.30, 0.48)
            stiff = 20000.0 if regime != SOFT else math.exp(r.uniform(math.log(150), math.log(600)))
            blocked = r.random() < (BLOCK if regime == WRONG else 0.05)
            link = r.choice(("palm", "forearm"))
            stop = depth - max(0.003, ledge + r.gauss(0, 0.005))
            believed, actual = signatures(r)
            bump = [0.0] * 7
            strength, joint = r.choice((-1, 1)) * r.uniform(1.0, 3.0), r.randrange(7)
            if r.random() < 0.3:
                bump[joint] = strength
            practice.append({
                "z": depth + offset + slope * (depth - 0.4) + r.gauss(0, 0.007),
                "s": depth, "stiff": stiff, "edge": stop if blocked else None, "link": link,
                "model": believed, "actual": actual, "bump": bump,
                "bump_at": r.randrange(8, 50), "bump_len": r.randrange(3, 7),
                "zero": [r.gauss(0, 0.2) for _ in range(7)], "ramp": [r.gauss(0, 0.3) for _ in range(7)],
                "tau_n": [[r.gauss(0, 0.25 * NOISE) for _ in range(7)] for _ in range(TICKS)],
                "x_n": [r.gauss(0, 0.0007 * NOISE) for _ in range(TICKS)], "gap_n": look + r.gauss(0, 0.012),
            })
        held = []
        for _ in range(HELD):
            depth = r.uniform(0.50, 0.60)
            held.append((depth + offset + slope * (depth - 0.4) + r.gauss(0, 0.007), depth))
        episodes.append({"biased": biased, "practice": practice, "held": held})
    return episodes


def push(t, c, contact=True):
    """Advance the tip to OVER past the corrected estimate. Returns only what the robot could log."""
    start, goal = t["z"] - STANDOFF, t["z"] + c + OVER
    blocked = t["edge"] is not None
    surface = t["edge"] if blocked else t["s"]
    stiff = 20000.0 if blocked else t["stiff"]
    sig = t["actual"][t["link"] if blocked else "tip"]
    model, along = t["model"]["tip"], KC * stiff / (KC + stiff)
    norm = dot(model, model)
    xc, xm, tau = [], [], []
    for i in range(TICKS):
        cmd = start + i * STEP
        if cmd > goal and i > 12:
            break
        f = max(0.0, along * (cmd - surface)) if contact else 0.0
        on = t["bump_at"] <= i < t["bump_at"] + t["bump_len"]
        extra = [(b if on else 0.0) for b in t["bump"]]
        drag = dot(model, extra) / norm
        xc.append(cmd)
        xm.append(cmd - (f + drag) / KC + t["x_n"][i])
        tau.append([f * s + b + z + m * i / 25 + n for s, b, z, m, n in
                    zip(sig, extra, t["zero"], t["ramp"], t["tau_n"][i])])
        if f > FMAX:
            break
    gap = t["s"] - (xc[-1] - (f / KC)) + t["gap_n"]
    return {"xc": xc, "xm": xm, "tau": tau, "gap": gap, "model": t["model"], "z": t["z"]}


class Learner:
    """Holds one depth offset c. aim = estimate + c."""

    def __init__(self, **settings):
        self.p = dict(COMMON, **settings)
        self.c, self.labels = 0.0, []

    def fire(self, log, load):
        p, run = self.p, 0
        if p["detect"] == "cusum":
            level, start = 0.0, 0
            ref = sum(load[:10]) / 10
            for i in range(10, len(load)):
                level += load[i] - ref - p["slack"]
                if level <= 0:
                    level, start = 0.0, i
                if level > p["alarm"]:
                    return start
            return None
        ref = sum(load[:10]) / 10 if p["detect"] == "load" else 0.0
        for i in range(10, len(load)):
            stalled = log["xc"][i] - log["xm"][i] > p["stall"]
            loaded = load[i] - ref > p["load"]
            hit = {"both": stalled and loaded, "stall": stalled, "load": loaded}[p["detect"]]
            run = run + 1 if hit else 0
            if run >= p["run"]:
                return i - run + 1
        return None

    @staticmethod
    def hinge(log):
        """Onset tick of the best 'flat, then rising' fit to tracking error over the whole push."""
        e = [a - b for a, b in zip(log["xc"], log["xm"])]
        n, best, where = len(e), 0.0, len(e) - 1
        num = tail = den = 0.0  # sums over i > o of (i - o) * e, e, (i - o)^2, grown backwards
        for o in range(n - 2, 4, -1):
            tail += e[o + 1]
            num += tail
            den += (n - 1 - o) ** 2
            if num > 0 and num * num / den > best:
                best, where = num * num / den, o
        return where

    def wrong_link(self, log, i):
        """Compare how well one push at the tip, palm or forearm explains the torque after detection."""
        rows, ref = log["tau"][i:], log["tau"][:10]
        t = [sum(x[j] for x in rows) / len(rows) - sum(x[j] for x in ref) / 10 for j in range(7)]
        left = {k: dot(t, t) - dot(t, m) ** 2 / dot(m, m) for k, m in log["model"].items()}
        return left["tip"] > self.p["veto"] * min(left["palm"], left["forearm"])

    def learn(self, log):
        """Returns the accepted depth label (touched position minus estimate), or None."""
        p, m = self.p, log["model"]["tip"]
        if not p["learn"]:
            return None
        norm = dot(m, m)
        load = [dot(m, t) / norm for t in log["tau"]]
        i = self.fire(log, load)
        if i is None:
            if p["censor"]:
                bound = log["xm"][-1] - log["z"]
                if bound > self.c:
                    self.step(bound, p["reach"])
            return None
        if p["veto"] and self.wrong_link(log, i):
            return None
        if p["agree"] is not None and abs(log["gap"]) > p["agree"]:
            return None
        if p["onset"]:
            i = self.hinge(log)
        label = log["xm"][i] - log["z"]
        if p["pool"]:
            self.labels.append(label)
            v = sorted(self.labels)
            mid = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
            dev = sorted(abs(x - mid) for x in v)[len(v) // 2]
            keep = [x for x in v if abs(x - mid) <= max(0.01, p["mad"] * dev)]
            self.c = self.bound(sum(keep) / (len(keep) + p["prior"]))
        else:
            self.step(label)
        return label

    @staticmethod
    def bound(x):
        return max(-CAP, min(CAP, x))

    def step(self, label, weight=1.0):
        lim = self.p["clip"]
        self.c = self.bound(self.c + weight * self.p["gain"] * max(-lim, min(lim, label - self.c)))


def trial(make, regime, seed, contact=True):
    """Score one block of episodes. make() returns a fresh learner; nothing here knows which."""
    n = dict.fromkeys(("clean_ok", "biased_ok", "labels", "wrong_labels", "too_deep", "blocked_labels", "no_label"), 0)
    for ep in world(regime, seed):
        learner = make()
        for t in ep["practice"]:
            label = learner.learn(push(t, learner.c, contact))
            if label is None:
                n["no_label"] += 1
                continue
            n["labels"] += 1
            n["wrong_labels"] += abs(label - (t["s"] - t["z"])) > TOL
            n["blocked_labels"] += t["edge"] is not None
        for z, s in ep["held"]:
            miss = z + learner.c - s
            n["biased_ok" if ep["biased"] else "clean_ok"] += abs(miss) <= TOL
            n["too_deep"] += miss > DEEP
    n["held_out"] = EPISODES * HELD
    return {"score": (n["clean_ok"] + n["biased_ok"]) / n["held_out"], "metrics": n}


def evaluate(method, regime, seed):
    settings = POLICY[method]
    return trial(lambda: Learner(**settings), regime, seed)
