"""L03: which observation clock makes a moving hand useful?

Public G1 arm, waist and head-camera geometry; synthetic motion, delays and detections. Not physical evidence.
Frames arrive late, joint encoders are prompt. A policy decides at what body time a frame was taken, which selects the
joint history it is compared with. World and scoring never receive the method name; the policy receives only messages,
its own encoders and the current body time. Primary score = fraction of targets the hand closed on within tolerance.
"""

import math
import random

import prim_arm_fk as fk
import prim_bodyview as eye

DT = 0.01
FRAME = 0.05
EPISODES = 24
START, SLOT, TARGETS, WINDOW = 0.45, 0.85, 4, 0.40
MEAN_DELAY = 0.080  # commissioning constant, the true mean of every regime
MIN_LAG, MAX_LAG = 0.02, 0.20
TOL, WRONG, GATE = 0.015, 0.030, 0.010
HOME = (-0.75, -0.25, -0.15, 0.25, 0.0, 0.0, 0.0)
BOX = ((-2.5, 1.0), (-1.8, 0.5), (-1.9, 1.9), (-0.9, 1.8), (-1.5, 1.5), (-1.1, 1.1), (-1.1, 1.1))
PALM = (0.085, -0.003, 0.0)
PELVIS = (0.0, 0.0, 0.75)
UNIT = (1.0, 0.0, 0.0, 0.0)
_W = [b for _, b, _, _ in fk.WAIST_CHAIN]
TORSO_BACK = tuple(-sum(b[i] for b in _W) for i in range(3))
KNOBS = {"delay_sd": 0.020, "jitter": 0.035, "drop": 0.25, "drift": 0.030, "offset": 0.040, "sway": 1.0, "tempo": 1.6, "target": 1.0, "noise": 1.0}


# geometry -----------------------------------------------------------------------------------------------------------
def arm(q7):
    """Palm in the torso frame and its linear Jacobian."""
    q = [0.0] * 43
    q[22:29] = q7
    p, _, j, _, _ = fk.arm_fk_full(q, "right", TORSO_BACK, UNIT, PALM)
    return p, j


def torso(w):
    """Torso place and orientation in the world for waist yaw, roll, pitch."""
    p, r = PELVIS, UNIT
    for (_, bpos, bquat, ac), a in zip(fk.WAIST_CHAIN, w):
        d = fk.quat_rot(r, bpos)
        p = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
        r = fk.quat_axis_mul(fk.quat_mul(r, bquat), ac, a)
    return p, r


def to_world(pose, x):
    d = fk.quat_rot(pose[1], x)
    return tuple(a + b for a, b in zip(pose[0], d))


def to_torso(pose, x):
    w, a, b, c = pose[1]
    return fk.quat_rot((w, -a, -b, -c), tuple(u - v for u, v in zip(x, pose[0])))


def project(x):
    (px, py, pz), (r, u, b) = eye.CAM_POS, eye.CAM_AXES
    x, y, z = x[0] - px, x[1] - py, x[2] - pz
    return eye.pixel((r[0] * x + r[1] * y + r[2] * z, u[0] * x + u[1] * y + u[2] * z, b[0] * x + b[1] * y + b[2] * z))


def unproject(uvd):
    u, v, d = uvd
    c = ((u - eye.CX) * d / eye.FOCAL, (eye.CY - v) * d / eye.FOCAL, -d)
    return tuple(eye.CAM_POS[i] + sum(c[k] * eye.CAM_AXES[k][i] for k in range(3)) for i in range(3))


def mix(a, b, f):
    return tuple(x + f * (y - x) for x, y in zip(a, b))


def middle(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


# world: every draw happens before the first policy call -------------------------------------------------------------
class World:
    def __init__(self, regime, seed, knobs):
        r = random.Random(seed)
        self.sway = [(knobs["sway"] * r.uniform(0.07, 0.13), r.uniform(3.0, 5.0), r.uniform(0, 6.28)),
                     (knobs["sway"] * r.uniform(0.0, 0.03), r.uniform(2.0, 4.0), r.uniform(0, 6.28)),
                     (knobs["sway"] * r.uniform(0.02, 0.06), r.uniform(3.0, 6.0), r.uniform(0, 6.28))]
        self.sway = [(a, w * knobs["tempo"], p) for a, w, p in self.sway]
        self.targets = []
        while len(self.targets) < TARGETS:
            q = [h + r.uniform(-s, s) for h, s in zip(HOME, (0.35, 0.30, 0.35, 0.40, 0.0, 0.2, 0.2))]
            p = arm(q)[0]
            if not eye.in_view(project(p), 30.0):
                continue
            place = to_world(torso((0, 0, 0)), p)
            if self.targets and math.dist(place, self.targets[-1][0]) < 0.10:
                continue
            a, z = r.uniform(0, 6.28), r.uniform(-0.5, 0.5)
            amp = knobs["target"] * r.uniform(0.0, 0.045)
            self.targets.append((place, (amp * math.cos(a), amp * math.sin(a), amp * z), r.uniform(1.5, 3.5), r.uniform(0, 6.28)))
        self.marks = [(r.uniform(0.45, 0.8), r.uniform(-0.45, 0.25), r.uniform(0.75, 1.15)) for _ in range(4)]
        self.map = [tuple(x + r.gauss(0, 0.003) for x in m) for m in self.marks]
        if r.random() < 0.5:  # one landmark was bumped after it was mapped
            i = r.randrange(4)
            self.map[i] = tuple(x + r.uniform(-0.08, 0.08) for x in self.marks[i])
        self.bias = (r.gauss(0, 5.0), r.gauss(0, 5.0))
        self.end = START + TARGETS * SLOT
        n = int(self.end / FRAME) + 2
        own = r.gauss(0, knobs["delay_sd"])
        offset, rate = r.uniform(-knobs["offset"], knobs["offset"]), r.choice((-1, 1)) * r.uniform(0.6, 1.4) * knobs["drift"]
        phase, last, burst = r.uniform(0, FRAME), 0.0, 0
        self.frames = []
        for k in range(n):
            t = phase + k * FRAME
            z, lost, run = max(-1.8, min(1.8, r.gauss(0, 1))), r.random(), r.random()
            noise = [(r.gauss(0, 1.3 * knobs["noise"]), r.gauss(0, 1.3 * knobs["noise"]), r.gauss(0, 0.004 * knobs["noise"])) for _ in range(6)]
            foreign = (r.uniform(40, 280), r.uniform(40, 200), r.uniform(0.3, 0.6)) if r.random() < 0.10 else None
            delay = MEAN_DELAY + own
            stamp = t + offset
            drop = False
            if regime == "jitter and dropouts":
                delay += knobs["jitter"] * z - 0.0035 * knobs["jitter"] / 0.035  # queueing adds about this much back, so the mean stays calibrated
                burst = burst - 1 if burst else (3 if run < 0.04 else 0)
                drop = burst > 0 or lost < knobs["drop"]
            elif regime == "drifting clock":
                stamp += rate * t
            last = max(last + 0.001, t + max(MIN_LAG, delay))
            if not drop:
                self.frames.append({"t": t, "arrival": last, "stamp": stamp, "noise": noise, "foreign": foreign})

    def waist(self, t):
        return tuple(a * math.sin(w * t + p) for a, w, p in self.sway)

    def slot(self, t):
        return min(TARGETS - 1, max(0, int((t - START) / SLOT + 1e-9))) if t >= START else None

    def target(self, i, t):
        c, d, w, p = self.targets[i]
        s = math.sin(w * t + p)
        return tuple(a + b * s for a, b in zip(c, d))

    def look(self, f, q7):
        """The message made at capture time; it carries no capture time, only the camera's own stamp."""
        pose, i = torso(self.waist(f["t"])), self.slot(f["t"])

        def see(x, n):
            u, v, d = project(x)
            if not eye.in_view((u, v, d)):
                return None
            return (u + self.bias[0] + n[0], v + self.bias[1] + n[1], d + n[2])

        return {
            "stamp": f["stamp"],
            "id": i,
            "target": see(to_torso(pose, self.target(i, f["t"])), f["noise"][0]) if i is not None else None,
            "palm": f["foreign"] or see(arm(q7)[0], f["noise"][1]),
            "marks": [see(to_torso(pose, m), n) for m, n in zip(self.marks, f["noise"][2:])],
        }


# policy: one estimator and controller; the method only selects the clock or the use of the frame ---------------------
class Policy:
    WIDTH = 1.5  # px, detection noise assumed by the matching clocks
    PRIOR = 0.025  # s, how far the true capture may plausibly lie from the median clock (fused clock only)
    CONTRAST = 4.5  # detection noise units; below this the motion cannot tell times apart
    BOUND = 0.060  # s, fused clock stays this close to the base clock
    STALE = 0.150  # s, H neither moves nor closes when its newest frame is older

    def __init__(self, method, marks):
        self.method, self.map, self.coin = method, marks, random.Random(3)
        self.hist, self.steady, self.lags, self.fits = [], [0.0, 0.0], [], []
        self.seen, self.id, self.goal, self.speed, self.newest, self.clock = [], None, None, (0.0, 0.0, 0.0), None, None

    def feel(self, q7, w):
        p, j = arm(q7)
        self.hist.append({"q": q7, "w": w, "palm": p, "jac": j, "px": project(p), "pose": torso(w)})

    def at(self, t):
        x = max(0.0, min(len(self.hist) - 1.0, t / DT))
        if self.method != "C":
            return self.hist[int(x + 0.5)]
        i = min(int(x), max(0, len(self.hist) - 2))
        a, b = self.hist[i], self.hist[min(i + 1, len(self.hist) - 1)]
        q, w = mix(a["q"], b["q"], x - i), mix(a["w"], b["w"], x - i)
        p = arm(q)[0]
        return {"palm": p, "px": project(p), "pose": torso(w)}

    def window(self, now):
        n = len(self.hist) - 1
        return range(max(0, n - round(MAX_LAG / DT)), max(0, n - round(MIN_LAG / DT)) + 1)  # n is the current tick

    def palm_cost(self, m, i):
        u, v, _ = self.hist[i]["px"]
        return math.hypot(m["palm"][0] - self.steady[0] - u, m["palm"][1] - self.steady[1] - v) / self.WIDTH

    def mark_cost(self, m, i):
        pose, es = self.hist[i]["pose"], []
        for seen, place in zip(m["marks"], self.map):
            if seen:
                u, v, d = project(to_torso(pose, place))
                if d > 0.05:
                    es.append(math.hypot(seen[0] - self.steady[0] - u, seen[1] - self.steady[1] - v) / self.WIDTH)
        return sorted(es)[(len(es) - 1) // 2] if len(es) >= 2 else None  # lower median: a bumped mark cannot decide

    def match(self, m, now, cost, fallback):
        """Best-matching time, or the base clock if the motion cannot tell times apart or nothing fits."""
        c = [(cost(m, i), i) for i in self.window(now)]
        if not c or c[0][0] is None:
            return fallback
        lo, hi = min(c), max(c)
        return lo[1] * DT if lo[0] < 4.0 and hi[0] - lo[0] > self.CONTRAST else fallback

    def when(self, m, now):
        base = now - MEAN_DELAY
        k = self.method
        self.lags.append(now - m["stamp"])
        synced = m["stamp"] + middle(self.lags[-15:]) - MEAN_DELAY
        if k == "A":
            return m["stamp"]
        if k == "B":
            return synced
        if k in ("E", "lagfit"):
            t = self.match(m, now, self.palm_cost, None) if m["palm"] else None
            if k == "E":
                return base if t is None else t
            if t is not None:
                self.fits.append(now - t)
            return now - middle(self.fits) if self.fits else base
        if k == "F":
            return self.match(m, now, self.mark_cost, base)
        if k in ("G", "placebo"):
            best = None
            for i in self.window(now):
                t = i * DT
                if abs(t - base) > self.BOUND:
                    continue
                a = self.palm_cost(m, i) if m["palm"] else 0.0
                b = self.mark_cost(m, i) or 0.0
                cost = min(a, 6.0) ** 2 + min(b, 6.0) ** 2 + ((t - synced) / self.PRIOR) ** 2
                if best is None or cost < best[0]:
                    best = (cost, t)
            t = best[1] if best else base
            if k == "G":
                return t
            return base + self.coin.choice((-1, 1)) * (t - base)  # reference only: same correction sizes, random sign
        return base

    def hear(self, m, now, truth=None):
        t = min(now, max(0.0, self.when(m, now) if truth is None else truth))
        self.clock, self.newest = t, t
        past = self.at(t)
        if m["palm"]:
            e = [m["palm"][k] - past["px"][k] - self.steady[k] for k in (0, 1)]
            if math.hypot(*e) < eye.BodyView.GATE:
                rate = 0.35 if now < START else 0.15
                self.steady = [s + rate * x for s, x in zip(self.steady, e)]
        if m["id"] is None or m["target"] is None:
            return
        if m["id"] != self.id:
            self.id, self.seen = m["id"], []
        u, v, d = m["target"]
        self.seen = (self.seen + [(t, to_world(past["pose"], unproject((u - self.steady[0], v - self.steady[1], d))))])[-5:]
        w = [0.5 ** (len(self.seen) - 1 - i) for i in range(len(self.seen))]
        if self.method == "D" and len(self.seen) >= 3:
            n = len(self.seen)
            ts = [x[0] for x in self.seen]
            mt = sum(ts) / n
            mp = [sum(x[1][k] for x in self.seen) / n for k in range(3)]
            var = sum((x - mt) ** 2 for x in ts) + 1e-6
            v3 = [sum((x[0] - mt) * (x[1][k] - mp[k]) for x in self.seen) / var for k in range(3)]
            size = math.hypot(*v3)
            self.speed = tuple(x * min(1.0, 0.25 / max(size, 1e-9)) for x in v3)
            self.goal, self.ref = tuple(mp), mt
        else:
            self.speed = (0.0, 0.0, 0.0)
            self.goal, self.ref = tuple(sum(a * x[1][k] for a, x in zip(w, self.seen)) / sum(w) for k in range(3)), t

    def act(self, now, slot):
        """Joint velocity command and whether to close now. The slot number is the task instruction, not a sensor."""
        if self.goal is None or self.id != slot:
            return [0.0] * 7, False
        if self.method == "H" and now - self.newest > self.STALE:
            return [0.0] * 7, False
        h = self.hist[-1]
        lead = min(0.3, now - self.ref)
        goal = to_torso(h["pose"], tuple(g + s * lead for g, s in zip(self.goal, self.speed)))
        err = [a - b for a, b in zip(goal, h["palm"])]
        j = h["jac"]
        a = [[sum(c[i] * c[k] for c in j) + (0.002 if i == k else 0) for k in range(3)] for i in range(3)]
        d = fk.solve_3x3(a, err)
        return [max(-3.0, min(3.0, 25.0 * sum(x * y for x, y in zip(c, d)))) for c in j], math.hypot(*err) < GATE


# evaluator ----------------------------------------------------------------------------------------------------------
def episode(policy, world, oracle=False):
    q, vel = tuple(HOME), [0.0] * 7
    closed, wrong, travel, lag, frames = {}, 0, 0.0, 0.0, 0
    todo, mail, trace = list(world.frames), [], []
    before = palm_before = None
    for n in range(round(world.end / DT)):
        now = n * DT
        w = world.waist(now)
        while todo and todo[0]["t"] <= now:
            f = todo.pop(0)
            q_then = q if before is None else mix(before, q, 1 - (now - f["t"]) / DT)
            mail.append((f, world.look(f, q_then)))
        policy.feel(q, w)
        palm = policy.hist[-1]["palm"]
        while mail and mail[0][0]["arrival"] <= now:
            f, m = mail.pop(0)
            policy.hear(m, f["arrival"], f["t"] if oracle else None)
            lag += abs(policy.clock - f["t"])
            frames += 1
        slot = world.slot(now)
        cmd, close = policy.act(now, slot)
        if close and slot not in closed and now >= START + (slot + 1) * SLOT - WINDOW:
            gap = math.dist(to_world(policy.hist[-1]["pose"], palm), world.target(slot, now))
            closed[slot] = gap
            trace.append((round(now, 2), slot, round(gap * 1000, 1)))
        vel = [v + (c - v) * DT / 0.03 for v, c in zip(vel, cmd)]
        before = q
        q = tuple(max(lo, min(hi, x + v * DT)) for x, v, (lo, hi) in zip(q, vel, BOX))
        travel += math.dist(palm, palm_before or palm)
        palm_before = palm
    good = sum(g <= TOL for g in closed.values())
    wrong = sum(g > WRONG for g in closed.values())
    return {"good": good, "wrong": wrong, "closed": len(closed), "travel": travel, "lag": lag, "frames": frames, "trace": trace}


def block(method, regime, seed, episodes=EPISODES, oracle=False, **knobs):
    k = dict(KNOBS, **knobs)
    root = random.Random(seed)
    seeds = [root.getrandbits(48) for _ in range(episodes)]
    out = []
    for s in seeds:
        world = World(regime, s, k)
        out.append(episode(Policy(method, world.map), world, oracle))
    n = episodes * TARGETS

    def total(name):
        return sum(x[name] for x in out)

    return {
        "score": total("good") / n,
        "metrics": {
            "targets": n,
            "good": total("good"),
            "wrong_close": total("wrong"),
            "no_close": n - total("closed"),
            "clock_error_ms": round(1000 * total("lag") / max(1, total("frames")), 3),
            "travel_m": round(total("travel") / episodes, 4),
        },
    }


def evaluate(method, regime, seed):
    if method not in ("base", *"ABCDEFGH"):
        raise ValueError(method)
    return block(method, regime, seed)
