"""L02: when is the last useful look on a continuous approach? Synthetic noise on the public G1 geometry.

Kinematic only: no contact, no images, no claim about a physical robot. One arm reaches a fixed world target while the
torso drifts unobserved. Every method shares one filter, path generator, IK and frame budget. Methods differ only in
WHEN frames are taken, except H, which is slowed by the same time and takes none (a control).
The world (class World) and the scoring (in episode) receive a Policy object's requests, never a method name.
"""

import math
import random

import prim_arm_fk as fk
import prim_bodyview as eye

DT = 0.02
P0, Q0 = (0.0, 0.0, 0.75), (1.0, 0.0, 0.0, 0.0)
EPISODES = 48
TICKS_T = 75            # nominal reach, 1.5 s
SETTLE = 5              # ticks between end of the reference and contact
EXPOSE = 3              # ticks per frame
SLOW = 0.4              # progress rate while a frame is being taken
PRE_SHARED, EXTRA = 2, 6  # frames everybody has before the reach, frames to place
STALE = 20              # ticks between the recent estimate and the reach
GATE, TOL = 0.030, 0.010  # m before contact at which alignment must already hold; allowed error
CORRECT = 0.10          # m/s, how fast the aim may be shifted
MAX_STEP = 3.5 * DT     # rad per tick, the public slew limit; above it the motion is rejected
KNOBS = {"latency": 6, "drift": 0.002, "sway": 0.008, "px": 1.8, "depth": 0.008, "cam_rot": 0.012, "cam_pos": 0.003,
         "joint": 0.012, "blank": False, "oracle": False, "occlusion": True}
BOUNDS = [(-2.5, 1.0), (-0.5, 1.8), (-1.9, 1.9), (-0.9, 1.8), (-1.5, 1.5), (-1.1, 1.1), (-1.1, 1.1)]
REGIMES = {
    # target box centre and half-width (outward y), start offset from the target, waist pitch
    "straight": ((0.44, 0.10, 0.93), (0.04, 0.07, 0.05), (-0.24, 0.0, -0.02), 0.10),
    "side entry": ((0.42, 0.08, 0.93), (0.04, 0.06, 0.05), (-0.07, 0.22, 0.0), 0.10),
    "high target": ((0.40, 0.10, 1.17), (0.03, 0.07, 0.04), (-0.12, 0.02, -0.21), -0.20),
}


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def unit(a):
    n = math.sqrt(dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n)


def lateral(e, axis):
    k = dot(e, axis)
    return math.sqrt(max(0.0, dot(e, e) - k * k))


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (10 - 15 * x + 6 * x * x)


class Arm:
    """Nominal kinematics: what the robot knows about itself."""

    def __init__(self, side, pitch):
        self.side, self.sign = side, 1 if side == "left" else -1
        self.start = 15 if side == "left" else 22
        self.tip = (0.210, 0.0046 * self.sign, 0.0285)
        self.body = [0.0] * 43
        self.body[14] = pitch
        origin, axes = eye.camera_pose(self.body, P0, Q0)
        self.cam, self.axes = origin, axes
        self.bounds = [b if self.sign == 1 or i != 1 else (-b[1], -b[0]) for i, b in enumerate(BOUNDS)]

    def rest(self):
        s = self.sign
        return [-0.9, 0.25 * s, 0.25 * s, 0.1, 0.0, 0.0, 0.0]

    def full(self, q):
        b = self.body[:]
        b[self.start : self.start + 7] = q
        return b

    def fk(self, q):
        p, _, j, _, _ = fk.arm_fk_full(self.full(q), self.side, P0, Q0, self.tip)
        return p, j

    def toward(self, q, p, j, goal):
        """One damped least-squares step; returns new joints (limits applied, rate not clipped)."""
        xx = xy = xz = yy = yz = zz = 0.0
        for x, y, z in j:
            xx, xy, xz, yy, yz, zz = xx + x * x, xy + x * y, xz + x * z, yy + y * y, yz + y * z, zz + z * z
        a = [[xx + 0.0004, xy, xz], [xy, yy + 0.0004, yz], [xz, yz, zz + 0.0004]]
        d = fk.solve_3x3(a, sub(goal, p))
        return [max(lo, min(hi, x + dot(c, d))) for x, c, (lo, hi) in zip(q, j, self.bounds)]

    def solve(self, q, goal, n=25):
        for _ in range(n):
            p, j = self.fk(q)
            step = self.toward(q, p, j, goal)
            q = [x + max(-0.2, min(0.2, y - x)) for x, y in zip(q, step)]
        return q, math.dist(self.fk(q)[0], goal)

    def project(self, point, rot=(0.0, 0.0, 0.0), shift=(0.0, 0.0, 0.0)):
        d = tuple(point[i] - self.cam[i] - shift[i] for i in range(3))
        out = []
        for a in self.axes:
            x = cross(rot, a)
            y = cross(rot, x)  # second order, so the filter's linear model is not the truth
            out.append(dot(d, a) + dot(d, x) + 0.5 * dot(d, y))
        return eye.pixel(out)

    def visible(self, q, point):
        uvd = self.project(point)
        if not eye.in_view(uvd):
            return False
        _, caps = eye.arm_in_view(self.full(q), self.side)
        inside, depth = eye.cover(caps, uvd[0], uvd[1])
        return not (inside > 0.0 and depth < uvd[2])


class World:
    """All randomness is drawn here, indexed by tick, before any policy is asked anything."""

    def __init__(self, regime, seed, index, knobs):
        r = random.Random(seed * 1000 + index)
        self.k = knobs
        centre, half, offset, pitch = REGIMES[regime]
        side = "left" if index % 2 == 0 else "right"
        self.arm = arm = Arm(side, pitch)
        s = arm.sign
        while True:  # accept on nominal geometry only: reachable at both ends, target in clear view at the start
            c = [m + r.uniform(-h, h) for m, h in zip(centre, half)]
            target = (c[0], c[1] * s, c[2])
            o = [x + r.uniform(-0.03, 0.03) for x in offset]
            begin = (target[0] + o[0], target[1] + o[1] * s, target[2] + o[2])
            q, e0 = arm.solve(arm.rest(), begin)
            _, e1 = arm.solve(q, target)
            if e0 < 0.001 and e1 < 0.001 and eye.in_view(arm.project(target), 12) and arm.visible(q, target):
                break
        self.q0 = q
        g = r.gauss
        self.joint = [g(0, knobs["joint"]) for _ in range(7)]
        self.rot = [g(0, knobs["cam_rot"]) for _ in range(3)]
        self.shift = [g(0, knobs["cam_pos"]) for _ in range(3)]
        n = (PRE_SHARED + EXTRA) * EXPOSE + STALE + 2 * TICKS_T
        self.push = [(g(0, 1), g(0, 1), g(0, 1)) for _ in range(n)]
        self.noise = [[g(0, 1) for _ in range(6)] for _ in range(n)]
        self.target = target
        self.hidden = 0

    def drift(self, tick, speed):
        a = math.sqrt((self.k["drift"] ** 2 + (self.k["sway"] * speed) ** 2) * DT)
        self.target = tuple(x + a * w for x, w in zip(self.target, self.push[tick]))

    def tip(self, q):
        return self.arm.fk([x + d for x, d in zip(q, self.joint)])[0]

    def photograph(self, tick, q):
        """What the camera reports: (target, tip) as (u, v, depth) or None where not seen."""
        k, n, out = self.k, self.noise[tick], []
        true_q = [x + d for x, d in zip(q, self.joint)]
        tip = self.arm.fk(true_q)[0]
        seen = self.arm.visible(true_q, self.target) if k["occlusion"] else True
        self.hidden += not seen
        for i, (point, ok) in enumerate(((self.target, seen), (tip, True))):
            u, v, d = self.arm.project(point, self.rot, self.shift)
            z = (u + k["px"] * n[3 * i], v + k["px"] * n[3 * i + 1], d + k["depth"] * n[3 * i + 2])
            out.append(z if ok and eye.in_view(z) else None)
        return out


class Belief:
    """Linear-Gaussian filter shared by every method. State: target 0-2, camera turn 3-5, camera shift 6-8, joints 9-15."""

    def __init__(self, arm, knobs):
        self.arm, self.k = arm, knobs
        self.x = [0.0] * 16
        var = [1.0] * 3 + [knobs["cam_rot"] ** 2] * 3 + [knobs["cam_pos"] ** 2] * 3 + [knobs["joint"] ** 2] * 7
        self.P = [[max(var[i], 1e-12) if i == j else 0.0 for j in range(16)] for i in range(16)]

    def drift(self, speed):
        v = (self.k["drift"] ** 2 + (self.k["sway"] * speed) ** 2) * DT
        for i in range(3):
            self.P[i][i] += v

    def scalar(self, h, z, r):
        """h: sparse row [(index, value)]."""
        ph = [sum(row[j] * v for j, v in h) for row in self.P]
        s = sum(ph[j] * v for j, v in h) + r
        e = (z - sum(self.x[j] * v for j, v in h)) / s
        for i in range(16):
            self.x[i] += ph[i] * e
            row, w = self.P[i], ph[i] / s
            for j in range(16):
                row[j] -= w * ph[j]

    def sight(self, uvd, base, jac):
        """One seen point; base None for the target, else the nominal tip with its Jacobian."""
        u, v, d = uvd
        a = self.arm.axes
        c = ((u - eye.CX) * d / eye.FOCAL, -(v - eye.CY) * d / eye.FOCAL, -d)
        rel = tuple(sum(c[k] * a[k][i] for k in range(3)) for i in range(3))
        ray = unit(rel)
        e1 = unit(cross(ray, a[1]))
        e2 = cross(ray, e1)
        stretch = math.sqrt(dot(rel, rel)) / d
        lat = (d / eye.FOCAL * self.k["px"]) ** 2 + 1e-10
        for m, r in ((ray, (stretch * self.k["depth"]) ** 2 + 1e-10), (e1, lat), (e2, lat)):
            t = cross(m, rel)
            h = [(3 + i, t[i]) for i in range(3)] + [(6 + i, -m[i]) for i in range(3)]
            z = dot(m, rel) + dot(m, self.arm.cam)
            if base is None:
                h += [(i, m[i]) for i in range(3)]
            else:
                h += [(9 + i, dot(m, col)) for i, col in enumerate(jac)]
                z -= dot(m, base)
            self.scalar(h, z, r)

    def frame(self, photo, q):
        target, tip = photo
        if target:
            self.sight(target, None, None)
        if tip:
            p, j = self.arm.fk(q)
            self.sight(tip, p, j)

    def aim(self, jac):
        """Where to send the nominal tip so that the real tip meets the target."""
        d = self.x[9:]
        return tuple(self.x[i] - sum(c[i] * y for c, y in zip(jac, d)) for i in range(3))

    def spread(self, jac):
        """Root mean variance per axis of (target - tip)."""
        total = 0.0
        for i in range(3):
            h = [(i, 1.0)] + [(9 + k, -c[i]) for k, c in enumerate(jac)]
            total += sum(self.P[a][b] * x * y for a, x in h for b, y in h)
        return math.sqrt(total / 3)


class Policy:
    """Decides when to look. It is given only the phase of its own plan, its belief and its nominal body."""

    pre, rate = 0, 1.0

    def __init__(self, bursts=()):
        self.when = sorted(t for start, n in bursts for t in [start] * n)

    def plan(self, belief, arm, q, latency):
        pass

    def want(self, phase, taken, belief, jac):
        return taken < len(self.when) and phase >= self.when[taken]


class Early(Policy):
    """Base: the extra frames go into the recent estimate, before the reach."""

    pre = EXTRA


class Slow(Early):
    """Base with the time cost of six frames spread evenly over the reach and nothing seen for it."""

    rate = TICKS_T / (TICKS_T + EXTRA * EXPOSE * (1 - SLOW))


class Trigger(Policy):
    """Look when the filter is less sure than the remaining path can absorb."""

    near, far = 0.0035, 0.010

    def want(self, phase, taken, belief, jac):
        left = 1 - ease(phase)
        return taken < EXTRA and belief.spread(jac) > self.near + self.far * left


class Handoff(Policy):
    """Put the whole burst as late as the own-body model still sees the target and a correction still fits."""

    margin = 0.03  # phase kept clear of the predicted occlusion

    def plan(self, belief, arm, q, latency):
        p, j = arm.fk(q)
        goal, begin = belief.aim(j), p
        total = math.dist(goal, begin)
        burst = EXTRA * EXPOSE * SLOW / TICKS_T
        fix = 1.5 * belief.spread(j) / CORRECT / DT
        last, gate = None, 1.0
        for i in range(1, 41):
            phase = i / 40
            s = ease(phase)
            for _ in range(2):
                p, j = arm.fk(q)
                q = arm.toward(q, p, j, tuple(a + s * (b - a) for a, b in zip(begin, goal)))
            if last is None and not arm.visible(q, tuple(belief.x[:3])):
                last = phase - self.margin
            if gate == 1.0 and (1 - s) * total <= GATE:
                gate = phase
        end = min(gate - (latency + fix) / TICKS_T, 1.0 if last is None else last)
        self.when = [max(0.0, end - burst)] * EXTRA


def policy(method):
    """The only place a method name is read."""
    half = EXTRA // 2
    return {
        "base": Early,
        "A": lambda: Policy([(0.0, EXTRA)]),
        "B": lambda: Policy([(0.45, EXTRA)]),
        "C": lambda: Policy([(0.60, EXTRA)]),
        "D": lambda: Policy([(0.25, half), (0.55, half)]),
        "E": lambda: Policy([(0.05 + 0.13 * i, 1) for i in range(EXTRA)]),
        "F": Trigger,
        "G": Handoff,
        "H": Slow,
    }[method]()


def episode(pol, world):
    """Run one reach and score it against the truth."""
    arm, k = world.arm, world.k
    belief = Belief(arm, k)
    q = world.q0[:]
    enc = q[:]
    begin, jac = arm.fk(q)
    first = EXTRA - pol.pre  # all recent bursts end together; the shared frames are the last two
    tick = 0
    for i in range(PRE_SHARED + EXTRA):
        for _ in range(EXPOSE):
            world.drift(tick, 0.0)
            belief.drift(0.0)
            tick += 1
        if i >= first:
            belief.frame(world.photograph(tick - 1, enc), enc)
    for _ in range(STALE):
        world.drift(tick, 0.0)
        belief.drift(0.0)
        tick += 1
    aim = prior = belief.aim(jac)  # the plan that would be followed if nothing more were seen
    if k["oracle"] == "start":  # ceiling for anything decided before the reach
        aim = prior = tuple(t - a + b for t, a, b in zip(world.target, world.tip(q), begin))
    known = world.target
    pol.plan(belief, arm, q, k["latency"])
    start_true = tip = world.tip(enc)
    phase, rate, taken, left, inbox = 0.0, 1.0, 0, 0, []
    path, ticks, tail, jump, slack = 0.0, 0, 0, 0.0, 0.0
    gate_error, gate_gain, worst, hidden0 = None, 0.0, 0.0, world.hidden
    ref = begin
    while tail < SETTLE:
        if left == 0 and phase < 1 and pol.want(phase, taken, belief, jac):
            left, taken = EXPOSE, taken + 1
        rate += 0.5 * ((SLOW if left else pol.rate) - rate)
        if phase >= 1:
            tail += 1
        phase = min(1.0, phase + rate / TICKS_T)
        want = belief.aim(jac)
        if k["oracle"]:  # knows its own body exactly, and the target at the start or always
            seen = world.target if k["oracle"] == "always" else known
            want = tuple(t - a + b for t, a, b in zip(seen, world.tip(q), arm.fk(q)[0]))
        gap = math.dist(want, aim)
        f = min(1.0, CORRECT * DT / gap) if gap > 1e-12 else 1.0
        aim = tuple(a + f * (b - a) for a, b in zip(aim, want))
        s = ease(phase)
        new = tuple(a + s * (b - a) for a, b in zip(begin, aim))
        speed = math.dist(new, ref) / DT
        ref = new
        p, jac = arm.fk(q)
        q2 = arm.toward(q, p, jac, ref)
        jump = max(jump, max(abs(a - b) for a, b in zip(q2, q)))
        slack = max(slack, math.dist(p, ref) - speed * DT)
        q = q2
        enc = [a + 0.5 * (b - a) for a, b in zip(enc, q)]
        world.drift(tick, speed)
        belief.drift(speed)
        if left:
            left -= 1
            if left == 0:
                inbox.append((tick + k["latency"], (None, None) if k["blank"] else world.photograph(tick, enc), enc[:]))
        while inbox and inbox[0][0] <= tick:
            _, shot, at = inbox.pop(0)
            belief.frame(shot, at)
        now = world.tip(enc)
        path += math.dist(now, tip)
        tip = now
        tick += 1
        ticks += 1
        axis = unit(sub(world.target, start_true))
        off = sub(world.target, tip)
        if gate_error is None and dot(off, axis) <= GATE:
            gate_error = lateral(off, axis)
            bias = sub(tip, arm.fk(enc)[0])
            frozen = lateral(sub(world.target, tuple(a + b for a, b in zip(prior, bias))), axis)
            gate_gain = frozen - gate_error
        if gate_error is not None:
            worst = max(worst, lateral(off, axis))
    end = math.dist(tip, world.target)
    rejected = jump > MAX_STEP or slack > 0.010 or gate_error is None
    good = not rejected and worst <= TOL and end <= TOL
    straight = math.dist(start_true, world.target)
    charge = min(1.0, (TICKS_T + SETTLE) / ticks) * min(1.0, straight / path)
    return {"value": good * charge, "good": good, "rejected": rejected, "end": end, "taken": taken,
            "gate": 0.2 if gate_error is None else gate_error, "gain": gate_gain, "ticks": ticks,
            "ratio": path / straight, "hidden": world.hidden - hidden0}


def evaluate(method, regime, seed, episodes=EPISODES, knobs=None, make=None):
    """campaign.py passes three arguments; the rest are for tests and the sensitivity script."""
    k = dict(KNOBS, **(knobs or {}))
    runs = [episode((make or (lambda: policy(method)))(), World(regime, seed, i, k)) for i in range(episodes)]

    def mean(key, scale=1.0):
        return round(scale * sum(r[key] for r in runs) / len(runs), 4)

    gates = sorted(r["gate"] for r in runs)
    return {
        "score": round(sum(r["value"] for r in runs) / len(runs), 6),
        "metrics": {
            "episodes": len(runs),
            "successes": sum(r["good"] for r in runs),
            "rejected": sum(r["rejected"] for r in runs),
            "approach_s": mean("ticks", DT),
            "path_ratio": mean("ratio"),
            "gate_p90_mm": round(1000 * gates[int(0.9 * len(gates))], 3),
            "gate_mean_mm": mean("gate", 1000),
            "end_mean_mm": mean("end", 1000),
            "usable_mm": mean("gain", 1000),
            "approach_frames": sum(r["taken"] for r in runs),
            "hidden_frames": sum(r["hidden"] for r in runs),
        },
    }
