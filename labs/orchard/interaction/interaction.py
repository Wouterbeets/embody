"""Do a late look (L02 arm C) and a fused observation clock (L03 arm G) work together? One common synthetic world.

Public G1 arm, waist and head-camera geometry; synthetic drift, delays and detections; kinematics only, no contact.
One arm reaches a fixed place while the waist sways (measured) and the target drifts (not measured). Camera messages
arrive late and carry no capture time. A policy has two independent parts: WHEN it attends frames and WHICH capture time
it assigns to them. World and scoring receive the policy object, never an arm name.
Derived from the campaign studies L02.py and L03.py; neither is imported or changed.
"""

import math
import random

import prim_arm_fk as fk
import prim_bodyview as eye

DT = 0.01
FRAME = 0.05              # s, the camera runs freely
START = 1.0               # s, the reach begins; the last BUFFER messages that arrived by then may be used
HORIZON = 6.0             # s, frames are drawn up to here
TICKS_T = 150             # nominal reach, 1.5 s
SETTLE = 10               # ticks between the end of the reference and contact
BUSY = 5                  # ticks to process one attended frame during the reach
SLOW = 0.4                # progress rate meanwhile
SHARED, EXTRA = 2, 6      # frames everybody uses before the reach, frames to place
LATE = 0.60               # phase of the late look, as confirmed in L02
MEAN_DELAY = 0.080        # s, commissioning constant, the true mean in every condition
MIN_LAG, MAX_LAG = 0.02, 0.20
GATE, TOL = 0.030, 0.010  # m before contact at which alignment must already hold; allowed error
CORRECT = 0.10            # m/s, how fast the aim may be shifted
MAX_STEP = 3.5 * DT       # rad per tick, the public slew limit; above it the motion is rejected
FOLLOW = 0.30             # share of the command gap the joints close per tick
LEAD = (1 - FOLLOW) / FOLLOW  # ticks the joints trail a ramp; the controller leads the measured waist by this
PELVIS, UNIT = (0.0, 0.0, 0.75), (1.0, 0.0, 0.0, 0.0)
TORSO_BACK = tuple(-sum(b[i] for _, b, _, _ in fk.WAIST_CHAIN) for i in range(3))
BOUNDS = [(-2.5, 1.0), (-0.5, 1.8), (-1.9, 1.9), (-0.9, 1.8), (-1.5, 1.5), (-1.1, 1.1), (-1.1, 1.1)]
# target box centre and half-width in the upright torso's world (outward y), start offset: a low diagonal approach
CENTRE, HALF, OFFSET = (0.41, 0.11, 0.88), (0.04, 0.07, 0.04), (-0.15, 0.13, -0.07)
KNOBS = {"drift": 0.002, "push": 0.008, "px": 1.5, "depth": 0.006, "cam_rot": 0.012, "cam_pos": 0.003, "joint": 0.012,
         "scale": (0.5, 1.25), "own": 0.020, "tempo": 1.2, "foreign": 0.10, "offset": 0.040, "aim": "belief"}
CONDITIONS = {
    "still waist": {"sway": 0.15, "jitter": 0.0, "drop": 0.0, "rate": 0.0},
    "swaying waist": {"sway": 1.0, "jitter": 0.0, "drop": 0.0, "rate": 0.0},
    "swaying waist, uneven delay": {"sway": 1.0, "jitter": 0.035, "drop": 0.25, "rate": 0.030},
}


# geometry -----------------------------------------------------------------------------------------------------------
def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def unit(a):
    n = math.sqrt(dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n)


def lerp(a, b, f):
    return [x + f * (y - x) for x, y in zip(a, b)]


def lateral(e, axis):
    k = dot(e, axis)
    return math.sqrt(max(0.0, dot(e, e) - k * k))


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (10 - 15 * x + 6 * x * x)


def torso(w):
    """Torso place and orientation in the world for waist yaw, roll, pitch."""
    p, r = PELVIS, UNIT
    for (_, bpos, bquat, ac), a in zip(fk.WAIST_CHAIN, w):
        p = add(p, fk.quat_rot(r, bpos))
        r = fk.quat_axis_mul(fk.quat_mul(r, bquat), ac, a)
    return p, r


def to_world(pose, x):
    return add(pose[0], fk.quat_rot(pose[1], x))


def turn_back(pose, x):
    w, a, b, c = pose[1]
    return fk.quat_rot((w, -a, -b, -c), x)


def to_torso(pose, x):
    return turn_back(pose, sub(x, pose[0]))


def project(point, rot=(0.0, 0.0, 0.0), shift=(0.0, 0.0, 0.0)):
    """Torso-frame point to pixel and depth for a camera turned and shifted from its nominal mount."""
    d = tuple(point[i] - eye.CAM_POS[i] - shift[i] for i in range(3))
    out = []
    for a in eye.CAM_AXES:
        x = cross(rot, a)
        out.append(dot(d, a) + dot(d, x) + 0.5 * dot(d, cross(rot, x)))  # second order: the filter is only linear
    return eye.pixel(out)


class Arm:
    """Nominal arm in the torso frame: what the robot knows about itself."""

    def __init__(self, side):
        self.side, self.sign = side, 1 if side == "left" else -1
        self.first = 15 if side == "left" else 22
        self.tip = (0.210, 0.0046 * self.sign, 0.0285)
        self.bounds = [b if self.sign == 1 or i != 1 else (-b[1], -b[0]) for i, b in enumerate(BOUNDS)]

    def full(self, q):
        b = [0.0] * 43
        b[self.first : self.first + 7] = q
        return b

    def fk(self, q):
        p, _, j, _, _ = fk.arm_fk_full(self.full(q), self.side, TORSO_BACK, UNIT, self.tip)
        return p, j

    def toward(self, q, p, j, goal):
        """One damped least-squares step; joint limits applied, rate not clipped."""
        a = [[sum(c[i] * c[k] for c in j) + (0.0004 if i == k else 0.0) for k in range(3)] for i in range(3)]
        d = fk.solve_3x3(a, sub(goal, p))
        return [max(lo, min(hi, x + dot(c, d))) for x, c, (lo, hi) in zip(q, j, self.bounds)]

    def solve(self, q, goal, n=25):
        for _ in range(n):
            p, j = self.fk(q)
            q = [x + max(-0.2, min(0.2, y - x)) for x, y in zip(q, self.toward(q, p, j, goal))]
        return q, math.dist(self.fk(q)[0], goal)

    def visible(self, q, point):
        """Is a torso-frame point in the picture and not behind this arm?"""
        uvd = project(point)
        if not eye.in_view(uvd):
            return False
        inside, depth = eye.cover(eye.arm_in_view(self.full(q), self.side)[1], uvd[0], uvd[1])
        return not (inside > 0.0 and depth < uvd[2])


# world: every draw happens before the first policy call -------------------------------------------------------------
class World:
    def __init__(self, condition, seed, knobs=None):
        self.k = k = dict(KNOBS, **CONDITIONS[condition], **(knobs or {}))
        r = random.Random(seed)
        g, u = r.gauss, r.uniform
        self.arm = arm = Arm(r.choice(("left", "right")))
        s, upright = arm.sign, torso((0.0, 0.0, 0.0))
        while True:  # accept on nominal geometry only: reachable at both ends, target in clear view at the start
            c = [m + u(-h, h) for m, h in zip(CENTRE, HALF)]
            target = (c[0], c[1] * s, c[2])
            o = [x + u(-0.03, 0.03) for x in OFFSET]
            begin = (target[0] + o[0], target[1] + o[1] * s, target[2] + o[2])
            q, e0 = arm.solve([-0.9, 0.25 * s, 0.25 * s, 0.1, 0.0, 0.0, 0.0], to_torso(upright, begin))
            _, e1 = arm.solve(q, to_torso(upright, target))
            if e0 < 0.001 and e1 < 0.001 and eye.in_view(project(to_torso(upright, target)), 25) and arm.visible(q, to_torso(upright, target)):
                break
        self.q0, self.target0 = q, target
        w = k["sway"]
        self.sway = [(w * u(0.07, 0.13), k["tempo"] * u(3, 5), u(0, 6.28)), (w * u(0.0, 0.03), k["tempo"] * u(2, 4), u(0, 6.28)),
                     (w * u(0.02, 0.06), k["tempo"] * u(3, 6), u(0, 6.28))]
        size = u(*k["scale"])  # how wrong this body is, relative to what every filter assumes
        self.joint = [g(0, size * k["joint"]) for _ in range(7)]
        self.rot = [g(0, size * k["cam_rot"]) for _ in range(3)]
        self.shift = [g(0, size * k["cam_pos"]) for _ in range(3)]
        self.drift_scale = size
        self.pushes = [(g(0, 1), g(0, 1), g(0, 1)) for _ in range(int(HORIZON / DT))]
        self.marks0 = [(u(0.45, 0.8), u(-0.45, 0.45), u(0.75, 1.15)) for _ in range(4)]
        self.map = [tuple(x + g(0, 0.003) for x in m) for m in self.marks0]
        bump, which = r.random() < 0.5, r.randrange(4)
        moved = tuple(x + u(-0.08, 0.08) for x in self.marks0[which])
        if bump:  # one landmark was moved after it was mapped
            self.map[which] = moved
        own, offset, rate = g(0, k["own"]), u(-k["offset"], k["offset"]), r.choice((-1, 1)) * u(0.6, 1.4) * k["rate"]
        phase, last, burst = u(0, FRAME), 0.0, 0
        self.frames = []
        for i in range(int(HORIZON / FRAME) - 1):
            t = phase + i * FRAME
            z, lost, run = max(-1.8, min(1.8, g(0, 1))), r.random(), r.random()
            noise = [(g(0, k["px"]), g(0, k["px"]), g(0, k["depth"])) for _ in range(6)]
            foreign = (u(40, 280), u(40, 200), u(0.3, 0.6)) if r.random() < k["foreign"] else None
            burst = burst - 1 if burst else (3 if k["drop"] and run < 0.04 else 0)
            delay = MEAN_DELAY + own + k["jitter"] * (z - 0.1)  # queueing adds about 0.1 back, so the mean stays calibrated
            last = max(last + 0.001, t + max(MIN_LAG, delay))
            if not (burst or lost < k["drop"]):
                self.frames.append({"t": t, "arrival": last, "stamp": t * (1 + rate) + offset, "noise": noise, "foreign": foreign})
        self.moved = (0.0, 0.0, 0.0)  # what drift has done to the outside world so far

    def waist(self, t):
        return tuple(a * math.sin(w * t + p) for a, w, p in self.sway)

    def drift(self, tick, speed):
        a = self.drift_scale * math.sqrt((self.k["drift"] ** 2 + (self.k["push"] * speed) ** 2) * DT)
        self.moved = tuple(x + a * n for x, n in zip(self.moved, self.pushes[tick]))

    @property
    def target(self):
        return add(self.target0, self.moved)

    def tip(self, q):
        """True fingertip in the torso frame."""
        return self.arm.fk([x + d for x, d in zip(q, self.joint)])[0]

    def photograph(self, f, q):
        """The message of one frame, made at its true capture time. It carries the camera's own stamp, not the true time."""
        pose = torso(self.waist(f["t"]))

        def see(x, n):
            u, v, d = project(x, self.rot, self.shift)
            z = (u + n[0], v + n[1], d + n[2])
            return z if eye.in_view(z) else None

        at = to_torso(pose, self.target)
        true_q = [x + d for x, d in zip(q, self.joint)]
        return {"arrival": f["arrival"], "stamp": f["stamp"],
                "target": see(at, f["noise"][0]) if self.arm.visible(true_q, at) else None,
                "tip": f["foreign"] or see(self.tip(q), f["noise"][1]),
                "marks": [see(to_torso(pose, add(m, self.moved)), n) for m, n in zip(self.marks0, f["noise"][2:])]}


# shared estimator -----------------------------------------------------------------------------------------------------
class Belief:
    """Linear-Gaussian filter used by every arm.

    State: target in the world 0-2, camera turn 3-5 and shift 6-8, joint offsets 9-15, and 16 = steady clock error, which
    stays switched off (zero variance) in all four arms and is used only by a rival outside the comparison.
    """

    N = 17

    def __init__(self, knobs, clock_sd=0.0, clock_walk=0.0):
        self.k, self.walk = knobs, clock_walk
        self.x = [0.0] * self.N
        var = [1.0] * 3 + [knobs["cam_rot"] ** 2] * 3 + [knobs["cam_pos"] ** 2] * 3 + [knobs["joint"] ** 2] * 7 + [clock_sd ** 2]
        self.P = [[max(v, 1e-12) if i == j else 0.0 for j in range(self.N)] for i, v in enumerate(var)]

    def drift(self, speed):
        v = (self.k["drift"] ** 2 + (self.k["push"] * speed) ** 2) * DT
        for i in range(3):
            self.P[i][i] += v

    def scalar(self, h, z, r):
        """One scalar measurement; h is a sparse row [(index, value)]."""
        ph = [sum(row[j] * v for j, v in h) for row in self.P]
        s = sum(ph[j] * v for j, v in h) + r
        e = (z - sum(self.x[j] * v for j, v in h)) / s
        for i, row in enumerate(self.P):
            self.x[i] += ph[i] * e
            w = ph[i] / s
            if w:
                self.P[i] = [a - w * b for a, b in zip(row, ph)]

    def sight(self, uvd, pose, body, velocity, doubt):
        """One seen point. pose: torso pose if it is the target; body: (nominal tip, Jacobian) if it is the fingertip.

        velocity: how fast the point moves in the torso frame at the assumed time; doubt: sd of the assumed time.
        """
        u, v, d = uvd
        c = ((u - eye.CX) * d / eye.FOCAL, -(v - eye.CY) * d / eye.FOCAL, -d)
        rel = tuple(sum(c[k] * eye.CAM_AXES[k][i] for k in range(3)) for i in range(3))
        ray = unit(rel)
        e1 = unit(cross(ray, eye.CAM_AXES[1]))
        e2 = cross(ray, e1)
        stretch = math.sqrt(dot(rel, rel)) / d
        lat = (d / eye.FOCAL * self.k["px"]) ** 2 + 1e-10
        for m, r in ((ray, (stretch * self.k["depth"]) ** 2 + 1e-10), (e1, lat), (e2, lat)):
            t = cross(m, rel)
            h = [(3 + i, t[i]) for i in range(3)] + [(6 + i, -m[i]) for i in range(3)]
            z = dot(m, rel) + dot(m, eye.CAM_POS)
            if pose:
                out = fk.quat_rot(pose[1], m)
                h += [(i, out[i]) for i in range(3)]
                z += dot(out, pose[0])
            else:
                h += [(9 + i, dot(m, col)) for i, col in enumerate(body[1])]
                z -= dot(m, body[0])
            slip = dot(m, velocity)
            self.scalar(h + [(16, slip)], z, r + (slip * doubt) ** 2)

    def tip_offset(self, jac):
        """Believed place of the real fingertip relative to the nominal one, torso frame."""
        return tuple(sum(c[i] * y for c, y in zip(jac, self.x[9:16])) for i in range(3))


# clocks: which capture time is given to a message -----------------------------------------------------------------------
class ArrivalClock:
    """Control: arrival on the body clock minus the true mean delay."""

    doubt = 0.030  # s, chosen for the control's own score
    sees_truth = False

    def __init__(self):
        self.lags = []

    def header(self, m):
        """Arrival and camera stamp of every message, attended or not."""
        self.lags.append(m["arrival"] - m["stamp"])

    def base(self, m):
        return m["arrival"] - MEAN_DELAY

    def synced(self, m):
        s = sorted(self.lags[-15:])
        n = len(s)
        return m["stamp"] + (s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])) - MEAN_DELAY

    def when(self, m, now, log, belief, marks):
        """(time for the arm history, time for the torso pose, sd of the first, sd of the second)."""
        t = self.base(m)
        return t, t, self.doubt, self.doubt


class StampClock(ArrivalClock):
    """Control candidate: camera stamp with its offset removed by the median lag (L03 arm B)."""

    def when(self, m, now, log, belief, marks):
        t = self.synced(m)
        return t, t, self.doubt, self.doubt


class FusedClock(ArrivalClock):
    """L03 arm G: the time at which arm, landmarks and median clock agree best, at most BOUND from the arrival clock.

    Its cost, constants and bound are L03's. Seen points are compared through the shared filter's camera and joint estimates
    instead of L03's separate pixel bias, and the spread of the cost gives the doubt passed to the filter.
    """

    WIDTH, PRIOR, BOUND, CAP = 1.5, 0.025, 0.060, 6.0

    def when(self, m, now, log, belief, marks):
        base, synced = self.base(m), self.synced(m)
        rot, shift = belief.x[3:6], belief.x[6:9]
        n = len(log.ticks) - 1
        best, costs = None, []
        for i in range(max(0, n - round(MAX_LAG / DT)), max(0, n - round(MIN_LAG / DT)) + 1):
            t = i * DT
            if abs(t - base) > self.BOUND:
                continue
            a = b = 0.0
            if m["tip"]:
                p, j = log.body(i)
                u, v, _ = project(add(p, belief.tip_offset(j)), rot, shift)
                a = math.hypot(m["tip"][0] - u, m["tip"][1] - v) / self.WIDTH
            es = []
            for seen, place in zip(m["marks"], marks):
                if seen:
                    u, v, d = project(to_torso(log.pose(i), place), rot, shift)
                    if d > 0.05:
                        es.append(math.hypot(seen[0] - u, seen[1] - v) / self.WIDTH)
            if len(es) >= 2:
                b = sorted(es)[(len(es) - 1) // 2]  # lower median: a moved landmark cannot decide
            c = min(a, self.CAP) ** 2 + min(b, self.CAP) ** 2 + ((t - synced) / self.PRIOR) ** 2
            costs.append((c, t))
            if best is None or c < best[0]:
                best = (c, t)
        if best is None:
            return base, base, self.doubt, self.doubt
        low, t = best
        ws = [(math.exp(-0.5 * (c - low)), x) for c, x in costs]
        sd = math.sqrt(sum(w * (x - t) ** 2 for w, x in ws) / sum(w for w, _ in ws))
        sd = max(0.005, sd)
        return t, t, sd, sd


# references outside the four arms: ceilings, placebos and dissections of the fused clock
class PerfectClock(ArrivalClock):
    """Ceiling: the evaluator hands over the true capture time."""

    sees_truth = True

    def when(self, m, now, log, belief, marks):
        return m["truth"], m["truth"], 0.0, 0.0


class PlaceboClock(FusedClock):
    """The fused clock's correction sizes and doubts with a random sign."""

    def __init__(self):
        super().__init__()
        self.coin = random.Random(3)

    def when(self, m, now, log, belief, marks):
        t, _, sd, _ = super().when(m, now, log, belief, marks)
        base = self.base(m)
        t = base + self.coin.choice((-1, 1)) * (t - base)
        return t, t, sd, sd


class ArmTimeOnly(FusedClock):
    """Fused time for the moving arm, arrival clock for the torso pose."""

    def when(self, m, now, log, belief, marks):
        t, _, sd, _ = super().when(m, now, log, belief, marks)
        return t, self.base(m), sd, self.doubt


class PoseTimeOnly(FusedClock):
    """Fused time for the torso pose, arrival clock for the moving arm."""

    def when(self, m, now, log, belief, marks):
        t, _, sd, _ = super().when(m, now, log, belief, marks)
        return self.base(m), t, self.doubt, sd


# looks: when frames are attended ----------------------------------------------------------------------------------------
class EarlyLook:
    """Control: all frames are the newest ones available when the reach starts."""

    before, late = SHARED + EXTRA, None


class LateLook:
    """L02 arm C: the extra frames are the first ones captured, by the arrival clock, after phase LATE."""

    before, late = SHARED, LATE


class Policy:
    """A look schedule and a clock, chosen independently."""

    def __init__(self, look=EarlyLook, clock=ArrivalClock, joint_filter=False):
        self.look, self.clock = look(), clock()
        self.filter = {"clock_sd": 0.020, "clock_walk": 0.010} if joint_filter else {}


def policy(arm):
    """The only place an arm name is read."""
    look, clock = {"control": (EarlyLook, ArrivalClock), "A": (LateLook, ArrivalClock),
                   "B": (EarlyLook, FusedClock), "AB": (LateLook, FusedClock)}[arm]
    return Policy(look, clock)


ARMS = ("control", "A", "B", "AB")


def reference(name):
    """Policies outside the comparison: a schedule and a clock, for example "late perfect"."""
    look, clock = name.split(" ", 1)
    clocks = {"arrival": ArrivalClock, "stamp": StampClock, "fused": FusedClock, "perfect": PerfectClock, "placebo": PlaceboClock,
              "arm time only": ArmTimeOnly, "pose time only": PoseTimeOnly, "joint filter": ArrivalClock}
    return Policy({"early": EarlyLook, "late": LateLook}[look], clocks[clock], clock == "joint filter")


# evaluator ------------------------------------------------------------------------------------------------------------
class Log:
    """The robot's own prompt encoder history, one entry per tick."""

    def __init__(self, arm):
        self.arm, self.ticks, self._body, self._pose = arm, [], {}, {}

    def feel(self, q, w):
        if self.ticks and q == self.ticks[-1][0] and len(self.ticks) - 1 in self._body:
            self._body[len(self.ticks)] = self._body[len(self.ticks) - 1]
        self.ticks.append((q, w))

    def body(self, i):
        if i not in self._body:
            self._body[i] = self.arm.fk(self.ticks[i][0])
        return self._body[i]

    def pose(self, i):
        if i not in self._pose:
            self._pose[i] = torso(self.ticks[i][1])
        return self._pose[i]

    def nearest(self, t):
        return max(0, min(len(self.ticks) - 1, int(t / DT + 0.5)))

    def around(self, i):
        a, b = max(0, i - 2), min(len(self.ticks) - 1, i + 2)
        return a, b, max(1, b - a) * DT


def absorb(m, now, pol, belief, log, marks, stats, truth):
    """Put one attended message into the filter."""
    if pol.clock.sees_truth:
        m = dict(m, truth=truth)
    t_arm, t_pose, sd_arm, sd_pose = pol.clock.when(m, now, log, belief, marks)
    stats["clock"] += abs(t_arm - truth)
    stats["used"] += 1
    if belief.walk:
        belief.P[16][16] += belief.walk ** 2
        sd_arm = sd_pose = 0.0
    if m["target"]:
        i = log.nearest(t_pose)
        a, b, span = log.around(i)
        guess = tuple(belief.x[:3])
        if belief.P[0][0] > 0.5:  # nothing known yet: place the sighting with the nominal camera to get its speed
            u, v, d = m["target"]
            c = ((u - eye.CX) * d / eye.FOCAL, -(v - eye.CY) * d / eye.FOCAL, -d)
            guess = to_world(log.pose(i), tuple(eye.CAM_POS[n] + sum(c[k] * eye.CAM_AXES[k][n] for k in range(3)) for n in range(3)))
        v = tuple((y - x) / span for x, y in zip(to_torso(log.pose(a), guess), to_torso(log.pose(b), guess)))
        belief.sight(m["target"], log.pose(i), None, v, sd_pose)
    if m["tip"]:
        i = log.nearest(t_arm)
        p, j = log.body(i)
        u, v, _ = project(add(p, belief.tip_offset(j)), belief.x[3:6], belief.x[6:9])
        if math.hypot(m["tip"][0] - u, m["tip"][1] - v) < eye.BodyView.GATE:  # otherwise somebody else's hand
            a, b, span = log.around(i)
            speed = tuple((y - x) / span for x, y in zip(log.body(a)[0], log.body(b)[0]))
            belief.sight(m["tip"], None, (p, j), speed, sd_arm)


def episode(pol, world):
    """Run one reach and score it against the truth."""
    arm, k = world.arm, world.k
    belief, log = Belief(k, **pol.filter), Log(arm)
    stats = {"clock": 0.0, "used": 0}
    q = world.q0[:]
    enc, before = q[:], q[:]
    queue, mail, buffer, pending = list(world.frames), [], [], []
    phase, rate, left, late_from, taken = 0.0, 1.0, 0, None, 0
    path, ticks, tail, jump, slack = 0.0, 0, 0, 0.0, 0.0
    gate_error, worst = None, 0.0
    tick, w0, speed = 0, world.waist(0.0), 0.0
    first = round(START / DT)
    aim = begin = ref = tip = start_true = None
    while tail < SETTLE:
        now = tick * DT
        w = world.waist(now)
        while queue and queue[0]["t"] <= now:  # exposures since the last tick
            f = queue.pop(0)
            mail.append((world.photograph(f, lerp(before, enc, 1 - (now - f["t"]) / DT)), f["t"]))
        log.feel(enc, w)
        while mail and mail[0][0]["arrival"] <= now:
            m, truth = mail.pop(0)
            pol.clock.header(m)
            if tick <= first:
                buffer.append((m, truth))
            elif late_from is not None and taken + len(pending) < EXTRA and m["arrival"] - MEAN_DELAY >= late_from:
                pending.append((m, truth))
        before = enc
        if tick < first:
            world.drift(tick, 0.0)
            belief.drift(0.0)
            w0 = w
            tick += 1
            continue
        pose = log.pose(tick)
        if tick == first:
            for m, truth in buffer[-pol.look.before:]:
                absorb(m, now, pol, belief, log, world.map, stats, truth)
            begin = ref = to_world(pose, log.body(tick)[0])
            start_true = tip = to_world(pose, world.tip(enc))
        if left:
            left -= 1
            if left == 0:
                m, truth = pending.pop(0)
                taken += 1
                absorb(m, now, pol, belief, log, world.map, stats, truth)
        if not left and pending and phase < 1:
            left = BUSY
        rate += FOLLOW * ((SLOW if left else 1.0) - rate)
        if phase >= 1:
            tail += 1
        phase = min(1.0, phase + rate / TICKS_T)
        if late_from is None and pol.look.late is not None and phase >= pol.look.late:
            late_from = now
        p, jac = arm.fk(q)
        ahead = torso([a + LEAD * (a - b) for a, b in zip(w, w0)])  # where the waist will be when the joints get there
        w0 = w
        if k["aim"] == "belief":
            want = sub(tuple(belief.x[:3]), fk.quat_rot(ahead[1], belief.tip_offset(jac)))
        else:  # ceiling: knows the target and its own body exactly
            want = sub(world.target, fk.quat_rot(ahead[1], sub(world.tip(q), p)))
        aim = aim or want
        gap = math.dist(want, aim)
        aim = tuple(lerp(aim, want, min(1.0, CORRECT * DT / gap) if gap > 1e-12 else 1.0))
        new = tuple(lerp(begin, aim, ease(phase)))
        speed = math.dist(new, ref) / DT
        ref = new
        goal = to_torso(ahead, ref)
        q2 = arm.toward(q, p, jac, goal)
        jump = max(jump, max(abs(a - b) for a, b in zip(q2, q)))
        q = q2
        enc = lerp(enc, q, FOLLOW)
        world.drift(tick, speed)
        belief.drift(speed)
        tick += 1
        ticks += 1
        there = torso(world.waist(tick * DT))
        now_tip = to_world(there, world.tip(enc))
        slack = max(slack, math.dist(to_world(there, arm.fk(enc)[0]), ref) - speed * DT * (LEAD + 2)) if ticks > 20 else slack
        path += math.dist(now_tip, tip)
        tip = now_tip
        axis = unit(sub(world.target, start_true))
        off = sub(world.target, tip)
        if gate_error is None and dot(off, axis) <= GATE:
            gate_error = lateral(off, axis)
        if gate_error is not None:
            worst = max(worst, lateral(off, axis))
    end = math.dist(tip, world.target)
    rejected = jump > MAX_STEP or slack > 0.010 or gate_error is None
    good = not rejected and worst <= TOL and end <= TOL
    straight = math.dist(start_true, world.target)
    charge = min(1.0, (TICKS_T + SETTLE) / ticks) * min(1.0, straight / path)
    return {"value": good * charge, "good": int(good), "rejected": int(rejected), "far": int(end > 0.020), "end": end,
            "gate": 0.2 if gate_error is None else gate_error, "ticks": ticks, "ratio": path / straight,
            "clock": stats["clock"] / max(1, stats["used"]), "used": stats["used"]}


def world_seeds(seed, reaches):
    root = random.Random(seed)
    return [root.getrandbits(48) for _ in range(reaches)]


def block(make, condition, seed, reaches=48, knobs=None):
    """One seed block: every arm gets identical worlds for the same condition and seed."""
    runs = [episode(make(), World(condition, s, knobs)) for s in world_seeds(seed, reaches)]
    n = len(runs)
    gates = sorted(r["gate"] for r in runs)
    return {"score": round(sum(r["value"] for r in runs) / n, 6), "reaches": n, "good": sum(r["good"] for r in runs),
            "rejected": sum(r["rejected"] for r in runs), "far": sum(r["far"] for r in runs),
            "approach_s": round(DT * sum(r["ticks"] for r in runs) / n, 4), "path_ratio": round(sum(r["ratio"] for r in runs) / n, 4),
            "gate_p90_mm": round(1000 * gates[int(0.9 * n)], 3), "end_mean_mm": round(1000 * sum(r["end"] for r in runs) / n, 3),
            "clock_ms": round(1000 * sum(r["clock"] for r in runs) / n, 3), "frames": sum(r["used"] for r in runs)}
