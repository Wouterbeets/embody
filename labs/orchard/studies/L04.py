"""L04: when should a hand trust sight over its own position estimate?
Synthetic errors on the public G1 arm chain and head camera; no contact physics, no claim about the real robot.
Score = mean over episodes of 1 - min(1, final true tip error / 5 cm). Only make_policy() reads the method name.
"""

import math
import random

import prim_arm_fk as fk
import prim_bodyview as eye

EPISODES, TICKS, EVERY, DELAY, DT = 24, 60, 2, 2, 0.05
GAIN, STEP, DEAD, BUDGET = 0.45, 0.0175, 0.004, 0.45  # shared body: gain, m per tick, dead band m, commanded path m
SCALE = 0.05
ORIGIN, UPRIGHT = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)
CAM, AXES = eye.camera_pose([0.0] * 43, ORIGIN, UPRIGHT)
BOUNDS = [(-2.5, 1.0), (-0.5, 1.8), (-1.9, 1.9), (-0.9, 1.8), (-1.5, 1.5), (-1.1, 1.1), (-1.1, 1.1)]
REST = [-0.9, 0.25, 0.25, 0.1, 0.0, 0.0, 0.0]
MIRROR = (1, -1, -1, 1, -1, 1, -1)

# World constants. Same list in every regime; only the intensities below differ.
COMMON = dict(rot=0.5, trans=0.002, enc=0.012, bend=0.003, palm_bias=2.0, occ=0.05, swap=0.25, speed=(0.0, 0.0))
REGIMES = {
    "camera offset": dict(COMMON, rot=2.0, trans=0.004),
    "hand occlusion": dict(COMMON, occ=0.5),
    "moving target": dict(COMMON, speed=(0.03, 0.08)),
}


def add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(dot(a, a))


def tip_offset(side):
    return (0.210, 0.0046 if side == "left" else -0.0046, 0.0285)


def palm_offset(side):
    return (0.085, 0.003 if side == "left" else -0.003, 0.0)


def tip_of(q, side):
    return fk.arm_fk_full(q, side, ORIGIN, UPRIGHT, tip_offset(side))[0]


def palm_of(q, side):
    return fk.arm_fk_full(q, side, ORIGIN, UPRIGHT, palm_offset(side))[0]


def project(p, cam=CAM, axes=AXES):
    d = sub(p, cam)
    return eye.pixel(tuple(dot(d, a) for a in axes))


def lift(u, v, depth):
    """Pixel and depth to the torso frame through the NOMINAL camera, the only one a policy knows."""
    c = ((u - eye.CX) * depth / eye.FOCAL, (eye.CY - v) * depth / eye.FOCAL, -depth)
    return tuple(CAM[i] + sum(c[k] * AXES[k][i] for k in range(3)) for i in range(3))


def move(q, side, dx):
    """One damped step of the nominal body. Returns the new measured joint vector."""
    _, _, jac, _, ids = fk.arm_fk_full(q, side, ORIGIN, UPRIGHT, tip_offset(side))
    a = [[sum(c[i] * c[k] for c in jac) + (0.002 if i == k else 0.0) for k in range(3)] for i in range(3)]
    d = fk.solve_3x3(a, dx)
    out = list(q)
    for n, (joint, col) in enumerate(zip(ids, jac)):
        lo, hi = BOUNDS[n]
        if side == "right" and MIRROR[n] < 0:
            lo, hi = -hi, -lo
        out[joint] = max(lo, min(hi, q[joint] + max(-0.18, min(0.18, dot(col, d)))))
    return out


def reach(side, goal):
    q = [0.0] * 43
    for n in range(7):
        q[(15 if side == "left" else 22) + n] = REST[n] * (1 if side == "left" else MIRROR[n])
    for _ in range(40):
        gap = sub(goal, tip_of(q, side))
        if norm(gap) < 0.002:
            break
        q = move(q, side, gap)
    return q, norm(sub(goal, tip_of(q, side)))


# ---------------------------------------------------------------- world


def ball(r, lo, hi):
    while True:
        v = tuple(r.uniform(-1, 1) for _ in range(3))
        n = norm(v)
        if 0.1 < n <= 1:
            k = r.uniform(lo, hi) / n
            return tuple(k * x for x in v)


def bursts(r, share, mean):
    """Intervals of frames covering about `share` of the episode."""
    n = TICKS // EVERY
    out = [0.0] * n
    want = share * n
    while want > 0:
        if want < mean and r.random() > want / mean:
            break
        size = max(2, round(r.uniform(0.6, 1.4) * mean))
        start, level = r.randrange(n), r.uniform(0.4, 1.0)
        for i in range(start, min(n, start + size)):
            out[i] = max(out[i], level)
        want -= size
    return out


def make_world(c, seed, episode):
    """Everything outside the hand's own choices, drawn before the first policy call."""
    r = random.Random(f"L04/{seed}/{episode}")
    side = r.choice(("left", "right"))
    other = "right" if side == "left" else "left"
    s = 1 if side == "left" else -1
    n = TICKS // EVERY
    while True:
        t0 = (r.uniform(0.32, 0.47), s * r.uniform(-0.04, 0.24), r.uniform(0.14, 0.42))
        v = ball(r, *c["speed"]) if c["speed"][1] else (0.0, 0.0, 0.0)
        turn = r.randrange(15, 50)
        v2 = ball(r, *c["speed"]) if c["speed"][1] else v
        path = [add(add(t0, v, DT * min(k, turn)), v2, DT * max(0, k - turn)) for k in range(TICKS + 1)]
        q, miss = reach(side, add(t0, ball(r, 0.12, 0.26)))
        if miss > 0.004 or not eye.in_view(project(palm_of(q, side)), 10):
            continue
        if any(reach(side, path[k])[1] > 0.004 or not eye.in_view(project(path[k]), 25) for k in (0, turn, TICKS)):
            continue
        rest, miss = reach(other, add((t0[0], -s * 0.10, t0[2]), ball(r, 0.0, 0.08)))
        if miss < 0.02 and eye.in_view(project(palm_of(rest, other)), 10):
            break
    first = 15 if side == "left" else 22
    bias = [0.0] * 43
    for k in range(7):
        bias[first + k] = r.gauss(0, c["enc"])
    # true camera: nominal turned by a small rotation, then shifted
    w = [math.radians(r.gauss(0, c["rot"])) for _ in range(3)]
    ang = norm(w)
    h = math.sin(ang / 2) / ang if ang else 0.0
    turnq = (math.cos(ang / 2), w[0] * h, w[1] * h, w[2] * h)
    angle, rad = r.uniform(0, 2 * math.pi), c["palm_bias"] * math.sqrt(r.random())
    frames = []
    occ, swp = bursts(r, c["occ"], 8), bursts(r, 5 * c["swap"] / n, 5)
    for k in range(n):
        frames.append(
            dict(
                occ=occ[k],
                swap=swp[k] > 0,
                found=r.random(),
                palm=[(r.gauss(0, 1.2), r.gauss(0, 1.2), r.gauss(0, 0.008), r.gauss(0, 0.12)) for _ in range(2)],
                target=(r.gauss(0, 1.0), r.gauss(0, 1.0), r.gauss(0, 0.008), r.gauss(0, 0.12)),
                jump=(r.gauss(0, 30), r.gauss(0, 30)) if r.random() < 0.03 else (0.0, 0.0),
            )
        )
    away = r.uniform(0, 2 * math.pi)
    return dict(
        side=side,
        other=other,
        q=q,
        bias=bias,
        path=path,
        other_palm=palm_of(rest, other),
        tip=add(tip_offset(side), tuple(r.gauss(0, c["bend"]) for _ in range(3))),
        cam=add(CAM, tuple(r.gauss(0, c["trans"]) for _ in range(3))),
        axes=tuple(fk.quat_rot(turnq, a) for a in AXES),
        depth_scale=1 + r.gauss(0, 0.01),
        palm_mark=(rad * math.cos(angle), rad * math.sin(angle), r.gauss(0, 0.005)),
        target_mark=(r.gauss(0, 1.0), r.gauss(0, 1.0), r.gauss(0, 0.004)),
        hide=(12 * math.cos(away), 12 * math.sin(away)),
        frames=frames,
        touch=[r.random() for _ in range(TICKS)],
        shake=[[r.gauss(0, 0.0008) for _ in range(7)] for _ in range(TICKS)],
    )


def look(w, k, q_true, target):
    """What the cortex would report from the picture of this tick."""
    f = w["frames"][k]

    def mark(p, m, noise, shift=(0.0, 0.0), nearer=0.0):
        u, v, d = project(p, w["cam"], w["axes"])
        d = d * w["depth_scale"] + m[2] + noise[2] - nearer
        return u + m[0] + noise[0] + shift[0], v + m[1] + noise[1] + shift[1], max(0.06, d)

    palms = {}
    if f["found"] >= f["occ"]:
        o = f["occ"]
        m = mark(palm_of(q_true, w["side"]), w["palm_mark"], f["palm"][0], (o * w["hide"][0], o * w["hide"][1]), 0.05 * o)
        if eye.in_view(m):
            palms[w["side"]] = (*m, max(0.0, min(1.0, 0.85 - 0.5 * o + f["palm"][0][3])))
    m = mark(w["other_palm"], w["palm_mark"], f["palm"][1])
    palms[w["other"]] = (*m, max(0.0, min(1.0, 0.85 + f["palm"][1][3])))
    if f["swap"]:
        palms = {("right" if a == "left" else "left"): p for a, p in palms.items()}
    seen = None
    u, v, d = project(target)
    inside, depth = eye.cover([x for x in eye.arm_in_view(q_true, w["side"])[1] if x[0]], u, v)
    if not (inside > 2 and depth < d - 0.02):
        m = mark(target, w["target_mark"], f["target"], f["jump"])
        if eye.in_view(m):
            seen = (*m, max(0.0, min(1.0, 0.85 + f["target"][3])))
    return {"palms": palms, "target": seen}


def roll(w, policy, trace=None):
    """Run one episode. The policy is an opaque object: it gets wire data and returns a tip-to-target vector."""
    side, q = w["side"], list(w["q"])
    first = 15 if side == "left" else 22

    def truth(q):
        t = [a + b for a, b in zip(q, w["bias"])]
        return t, fk.arm_fk_full(t, side, ORIGIN, UPRIGHT, w["tip"])[0]

    q_true, tip = truth(q)
    start, travel, wrong, moves, line = tip, 0.0, 0, 0, []
    for k in range(TICKS):
        target = w["path"][k]
        if k % EVERY == 0:
            line.append((k + DELAY, tuple(q), look(w, k // EVERY, q_true, target)))
        frame = None
        if line and line[0][0] <= k:
            _, then, seen = line.pop(0)
            frame = dict(seen, q=then, age=DELAY)
        near = norm(sub(tip, target)) < 0.010
        touch = w["touch"][k] < (0.90 if near else 0.02)
        gap = policy.step({"q": tuple(q), "frame": frame, "touch": touch})
        size = norm(gap)
        length = min(GAIN * size, STEP, BUDGET - travel) if size > DEAD else 0.0
        if length > 1e-6:
            q = move(q, side, tuple(length / size * x for x in gap))
            travel += length
        for n in range(7):  # exogenous joint shake, seen by the encoders
            q[first + n] += w["shake"][k][n]
        before = tip
        q_true, tip = truth(q)
        if length > 1e-6 and norm(sub(before, target)) > 0.02:
            moves += 1
            wrong += dot(sub(tip, before), sub(target, before)) < 0
        if trace is not None:
            trace.append((k, norm(sub(tip, w["path"][k + 1])), size, travel, frame is not None and w["frames"][(k - DELAY) // EVERY]["swap"]))
    first_gap = norm(sub(start, w["path"][0]))
    return dict(
        error=norm(sub(tip, w["path"][-1])),
        travel=travel,
        inverted=wrong,
        moves=moves,
        still=norm(sub(tip, start)) < 0.2 * first_gap,
        swapped=any(f["swap"] for f in w["frames"]),
    )


# ---------------------------------------------------------------- policies: wire data only

KNOBS = {"base": 0.85, "A": 0.85, "B": 0.01, "C": 0.01, "D": 0.2, "E": 0.03, "F": 24, "G": 0.002, "H": 30}  # scratch-tuned, frozen
TARGET_GATE = 24.0  # px, the public BodyView.GATE; same for every policy
V0 = (0.081, -0.030, 0.069)  # B: mean palm-to-tip vector over 600 scratch reaches, torso frame, left hand


def jump(seen, p):
    """Pixels between a sighting and a believed place; depth counted in the same units, less strictly."""
    u, v, d = project(p)
    return max(math.hypot(seen[0] - u, seen[1] - v), eye.FOCAL * abs(seen[2] - d) / max(d, 0.06) / 1.5)


class Anchor:
    """Baseline: FK for the hand, sight re-anchors the target."""

    def __init__(self, side, knob):
        self.side, self.knob = side, knob
        self.target, self.rate, self.doubt = None, KNOBS["base"], 0

    def sane(self, seen, p):
        """Same target check for every policy: ignore a jump, but believe the third in a row."""
        if p is not None and jump(seen, p) > TARGET_GATE and self.doubt < 2:
            self.doubt += 1
            return False
        self.doubt = 0
        return True

    def see_target(self, f):
        if f["target"] and self.sane(f["target"], self.target):
            p = lift(*f["target"][:3])
            self.target = p if self.target is None else add(self.target, sub(p, self.target), self.rate)

    def see_hand(self, f):
        pass

    def tip(self, q):
        return tip_of(q, self.side)

    def step(self, obs):
        if obs["frame"]:
            self.see_target(obs["frame"])
            self.see_hand(obs["frame"])
        return sub(self.target, self.tip(obs["q"])) if self.target else (0.0, 0.0, 0.0)


class Base(Anchor):
    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.rate = knob


class ImageTarget(Anchor):
    """A: FK tip driven to an image position; depth is the running median."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.uv, self.depths = None, []

    def see_target(self, f):
        if f["target"] and self.sane(f["target"], self.target):
            u, v, d, _ = f["target"]
            self.depths.append(d)
            self.uv = (u, v) if self.uv is None else tuple(a + self.knob * (b - a) for a, b in zip(self.uv, (u, v)))
            self.target = lift(*self.uv, sorted(self.depths)[len(self.depths) // 2])


class PalmGap(Anchor):
    """C (and parent of B, F, G, H): mean seen-minus-felt palm corrects the hand; the gain falls as 1/n to `knob`."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.off, self.alpha, self.count = None, knob, 0

    def residual(self, f):
        p = f["palms"].get(self.side)
        return p and sub(lift(*p[:3]), palm_of(f["q"], self.side))

    def see_hand(self, f):
        e = self.residual(f)
        if e:
            self.count += 1
            off = self.off or ORIGIN
            self.off = add(off, sub(e, off), max(self.alpha, 1 / self.count))

    def tip(self, q):
        return add(tip_of(q, self.side), self.off or ORIGIN)


class FixedVector(PalmGap):
    """B: no model of the hand's tilt, one constant palm-to-tip vector."""

    def tip(self, q):
        s = 1 if self.side == "left" else -1
        return add(add(palm_of(q, self.side), self.off or ORIGIN), (V0[0], s * V0[1], V0[2]))


class PixelJacobian(Anchor):
    """D: gap in (u, v, scaled depth), matrix from hand motion to picture motion learned online."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.g = self.gap = self.last = self.prev = None

    @staticmethod
    def pic(m):
        return (m[0], m[1], 300.0 * m[2])

    def nominal(self, p):
        o = self.pic(project(p))
        cols = [tuple((x - y) / 0.001 for x, y in zip(self.pic(project(add(p, e, 0.001))), o)) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        return [[cols[j][i] for j in range(3)] for i in range(3)]

    def step(self, obs):
        q, f = obs["q"], obs["frame"]
        tip = tip_of(q, self.side)
        if self.g is None:
            self.g = self.nominal(tip)
        if self.gap is not None:  # own motion since the last tick
            d = sub(tip, self.prev)
            self.gap = tuple(x - dot(row, d) for x, row in zip(self.gap, self.g))
        self.prev = tip
        if f:
            palm, there = f["palms"].get(self.side), palm_of(f["q"], self.side)
            if palm:
                now = self.pic(palm)
                if self.last:
                    d, y = sub(there, self.last[0]), sub(now, self.last[1])
                    if norm(d) > 0.01:
                        self.g = [[a + self.knob * (y[i] - dot(row, d)) * d[j] / dot(d, d) for j, a in enumerate(row)] for i, row in enumerate(self.g)]
                        self.last = (there, now)
                else:
                    self.last = (there, now)
            if f["target"] and self.sane(f["target"], self.target):
                self.target = lift(*f["target"][:3])
                then = tip_of(f["q"], self.side)
                if palm:  # seen palm plus the predicted palm-to-tip picture vector
                    hand = add(self.pic(palm), sub(self.pic(project(then)), self.pic(project(there))))
                elif self.gap is None:
                    hand = self.pic(project(then))
                else:
                    hand = None
                if hand:
                    d = sub(tip, then)
                    new = tuple(a - b - dot(row, d) for a, b, row in zip(self.pic(f["target"]), hand, self.g))
                    self.gap = new if self.gap is None else add(self.gap, sub(new, self.gap), 0.35)
        return fk.solve_3x3(self.g, self.gap) if self.gap else (0.0, 0.0, 0.0)


class Lead(Anchor):
    """E: base plus a target velocity, extrapolated over the age of the picture."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.vel, self.since = (0.0, 0.0, 0.0), 0

    def step(self, obs):
        f = obs["frame"]
        self.since += 1
        if f and f["target"] and self.sane(f["target"], self.target and add(self.target, self.vel, DT * self.since)):
            p = lift(*f["target"][:3])
            if self.target is None:
                self.target = p
            else:
                pred = add(self.target, self.vel, DT * self.since)
                e = sub(p, pred)
                self.target = add(pred, e, self.rate)
                self.vel = add(self.vel, e, self.knob / (DT * self.since))
            self.since = 0
        if self.target is None:
            return (0.0, 0.0, 0.0)
        ahead = DT * (min(self.since, 6) + DELAY + 1)
        return sub(add(self.target, self.vel, ahead), self.tip(obs["q"]))


class Gate(PalmGap):
    """F: C, but a palm further than `knob` pixels from where the running estimate puts it is not believed."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.alpha = KNOBS["C"]

    def see_hand(self, f):
        p = f["palms"].get(self.side)
        if p and jump(p, add(palm_of(f["q"], self.side), self.off or ORIGIN)) <= self.knob:
            super().see_hand(f)


class Fusion(PalmGap):
    """G: Kalman gain for the hand correction. Prior is zero (trust FK), sd `knob` m. Confidence sets sight's variance."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.off, self.var = ORIGIN, knob**2

    @staticmethod
    def noise(score):
        return (0.010 * (1 + 4 * max(0.0, 0.9 - score))) ** 2

    def see_hand(self, f):
        e = self.residual(f)
        self.var += 0.001**2
        if e:
            k = self.var / (self.var + self.noise(f["palms"][self.side][3]))
            self.off, self.var = add(self.off, sub(e, self.off), k), (1 - k) * self.var


class TouchLock(PalmGap):
    """H: C, but felt contact fixes the correction; `knob` ticks without contact release it."""

    def __init__(self, side, knob):
        super().__init__(side, knob)
        self.alpha, self.recent, self.locked, self.silent = KNOBS["C"], [], False, 0

    def see_hand(self, f):
        if not self.locked:
            super().see_hand(f)

    def step(self, obs):
        gap = super().step(obs)
        self.recent = (self.recent + [obs["touch"]])[-3:]
        self.silent = 0 if obs["touch"] else self.silent + 1
        if self.locked and self.silent >= self.knob:
            self.locked = False
        elif not self.locked and sum(self.recent) >= 2 and norm(gap) < 0.03:
            self.locked = True
            self.off = add(self.off or ORIGIN, gap)
            gap = (0.0, 0.0, 0.0)
        return gap


POLICIES = {"base": Base, "A": ImageTarget, "B": FixedVector, "C": PalmGap, "D": PixelJacobian, "E": Lead, "F": Gate, "G": Fusion, "H": TouchLock}


def make_policy(method, side, knob=None):
    return POLICIES[method](side, KNOBS[method] if knob is None else knob)


# ---------------------------------------------------------------- scoring


def summarize(rs):
    n, sw = len(rs), [r for r in rs if r["swapped"]]
    return {
        "score": round(sum(1 - min(1, r["error"] / SCALE) for r in rs) / n, 9),
        "metrics": {
            "episodes": n,
            "error_mm": round(1000 * sum(r["error"] for r in rs) / n, 4),
            "lost": sum(r["error"] > SCALE for r in rs),
            "inverted": sum(r["inverted"] for r in rs),
            "moves": sum(r["moves"] for r in rs),
            "still": sum(r["still"] for r in rs),
            "swap_episodes": len(sw),
            "swap_error_mm": round(1000 * sum(r["error"] for r in sw) / len(sw), 4) if sw else 0.0,
            "travel_m": round(sum(r["travel"] for r in rs) / n, 6),
        },
    }


def evaluate(method, regime, seed):
    c = REGIMES[regime]
    results = []
    for i in range(EPISODES):
        w = make_world(c, seed, i)
        results.append(roll(w, make_policy(method, w["side"])))
    return summarize(results)
