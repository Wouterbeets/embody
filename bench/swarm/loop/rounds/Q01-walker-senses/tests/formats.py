"""Formats that no firmware ever had, made from the body's own state. Written apart from the reader; it must not see this."""
import math
import random

CHANNELS = ["x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz"] + [f"q{i}" for i in range(12)] + [f"dq{i}" for i in range(12)]
BLOCKS = {"pos": ["x", "y", "z"], "vel": ["vx", "vy", "vz"], "tilt": ["roll", "pitch", "yaw"], "gyro": ["wx", "wy", "wz"],
          "q": [f"q{i}" for i in range(12)], "dq": [f"dq{i}" for i in range(12)]}
LENGTHS, ANGLES = [(1, 5), (100, 3), (1000, 2), (3.28084, 5)], [(1, 5), (180 / math.pi, 3), (1000, 2), (1 / (2 * math.pi), 6)]


def value(s, c):
    return s["q"][int(c[1:])] if c[0] == "q" else s["dq"][int(c[2:])] if c.startswith("dq") else s[c]


class Invented:
    """level 1: names and nesting. 2: also units and order. 3: also some signs, and decoy fields."""

    def __init__(self, seed, level=3, kind=None):
        r = self.r = random.Random(f"format:{seed}:{level}")
        word = lambda: "".join(r.choice("abcdefghijklmnoprstuvw") for _ in range(r.randint(2, 6))) + str(r.randrange(100))
        self.kind, self.level = kind, level
        lp, lv = (r.choice(LENGTHS) for _ in "ab") if level > 1 else ((1, 5),) * 2
        at, av = (r.choice(ANGLES) for _ in "ab") if level > 1 else ((1, 5),) * 2
        jt, jv = (r.choice(ANGLES) for _ in "ab") if level > 1 else ((1, 5),) * 2
        self.goal_unit = lp
        self.unit = {c: u for b, u in zip(BLOCKS, (lp, lv, at, av, jt, jv)) for c in BLOCKS[b]}
        self.sign = {c: -1 if level > 2 and r.random() < .15 else 1 for c in CHANNELS}
        self.slots = []                         # (path, function of state)
        for b, cs in BLOCKS.items():
            top, cs = word(), list(cs)
            if level > 1:
                r.shuffle(cs)
            as_list = r.random() < .5
            for i, c in enumerate(cs):
                self.slots.append(((top, i if as_list else word()), c))
        feet, nav = word(), word()
        self.slots += [((feet, word()), "foot0"), ((feet, word()), "foot1"), ((nav, word()), "goal0"), ((nav, word()), "goal1"), ((word(),), "status")]
        if level > 2:
            self.slots += [((word(),), f"decoy{i}") for i in range(8)]
        if level > 1:
            r.shuffle(self.slots)
        self.words, self.asbool = r.choice([("ok", "down"), ("RUN", "FAULT"), (0, 1), (1, 0)]), r.random() < .5
        self.temp = 40.
        self.path = {c: p for p, c in self.slots}

    def show(self, s, c):
        if c.startswith("foot"):
            v = s["contact"][int(c[4])]
            return bool(v) if self.asbool else v
        if c.startswith("goal"):
            return round(s["goal"][int(c[4])] * self.goal_unit[0], self.goal_unit[1])
        if c == "status":
            return self.words[s["status"] != "ok"]
        if c.startswith("decoy"):
            i, g = int(c[5]), self.r.gauss
            self.temp += g(0, .001)
            return [s["t"], round(self.temp, 3), round(48.2 + g(0, .02), 3), 0, 1, round(g(0, .004), 5),
                    round(math.sin(s["t"] / 90) * .3 + g(0, .003), 5), round(sum(abs(v) for v in s["dq"]) * .1, 4)][i]
        k, digits = self.unit[c]
        return round(value(s, c) * k * self.sign[c], digits)

    def __call__(self, s):
        out = {}
        for p, c in self.slots:
            if self.kind == "missing" and c in ("wy", "q3"):
                continue
            if self.kind == "no_tilt" and c in ("roll", "pitch", "yaw"):
                continue
            v = self.show(s, c)
            if self.kind == "quaternion" and c in ("roll", "pitch", "yaw"):
                continue
            at = out
            for k in p[:-1]:
                at = at.setdefault(k, {})
            at[p[-1]] = v
        if self.kind == "quaternion":
            a, b, c = (s[k] / 2 for k in ("roll", "pitch", "yaw"))
            (sa, ca), (sb, cb), (sc, cc) = ((math.sin(v), math.cos(v)) for v in (a, b, c))
            out["att"] = [round(v, 6) for v in (ca * cb * cc + sa * sb * sc, sa * cb * cc - ca * sb * sc, ca * sb * cc + sa * cb * sc, ca * cb * sc - sa * sb * cc)]
        return tidy(out)


def tidy(x):
    """Dicts whose keys are 0..n-1 were meant as lists."""
    if isinstance(x, dict):
        if x and all(isinstance(k, int) for k in x) and sorted(x) == list(range(len(x))):
            return [tidy(x[i]) for i in range(len(x))]
        return {str(k): tidy(v) for k, v in x.items()}
    return x
