"""Fixture-frame manipulation: waist+arm SE(3) IK, compliant hands, and a contact-aware segment sequencer.

Pure stdlib, 500 Hz. A skill is data (skills.json); nothing here knows a task or a kitchen.
Fixture frame: origin at the grounded anchor, +y INTO the fixture, +x to the right when facing it, +z up.
The servo owns waist 12..14, arms 15..28 and hands 29..42. Legs belong to whole_body.
"""
import math

from robot_core import DT, WAIST, Frame, Kin, clamp, cross, mat_mul as mul, mat_vec as app

ARM = {'l': tuple(range(15, 22)), 'r': tuple(range(22, 29))}
HAND = {'l': tuple(range(29, 36)), 'r': tuple(range(36, 43))}
SIGN = {'l': 1.0, 'r': -1.0}
MIRROR = (1, -1, -1, 1, -1, 1, -1)          # left arm pose -> right arm pose
STRAIGHT, BESIDE, PAD = 1.28, 0.10, 0.03    # elbow cap, shoulder-roll floor, joint-limit margin
HOLD_BACK = -0.03
TWIST = 0.9                                 # waist yaw limit
TILT = 0.48                                 # waist pitch limit; bent further than the arm is long, the shoulder lies on the worktop
F_MAX = 12.0                                # N at the hand; standing balance topples near 30 N
OVERHEAD = 1.05                             # m: a hand above this comes down the way it went up
BACK_OUT, TRAIL, RETRACE = 0.12, 0.12, 0.35 # m a low hand backs out; m between places remembered; m/s on the way back
BAR = 0.012                                 # m a probe may stop before the expected front; more is a handle bar met end-on (the eye reads short, never deep)
PASSED = 0.015                              # m a probe may swing back from its farthest point and still count as touching: no surface stands where the hand has been
SHUT = 0.015                                # rad short of fully clamped; on air every finger ends within 0.01
PULLED = 0.5                                # share of a pull after which the grip is checked again
ASTRAY = 0.09                               # m the hand may trail its reference, for 0.6 s at most
HIGH_EDGE = 0.10                            # m above it that still counts: doors with a low round knob end only 12 cm below it
OFF_EDGE = 0.065                             # m from where a door's lower edge should be: what the finger met there is something else
THICK = 0.03                                 # m from a cabinet door's front to its back
HIGHEST = -0.09                             # m from a handle's middle to the highest lower edge of a wall cabinet's door (0.11 to 0.19 below it in 49 doors)
SPRUNG = 0.03                               # m a finger pressing up under a door may rise before it has clearly slipped off the edge
ENOUGH = 14.0                               # degrees of opening that leave room for the fingers behind the door
K_YIELD = 500.0                             # N/m, how far the reference gives way per newton of excess

# ---------------------------------------------------------------- small linear algebra


def tapp(A, v):
    return [A[0][j] * v[0] + A[1][j] * v[1] + A[2][j] * v[2] for j in (0, 1, 2)]


def transpose(A):
    return tuple(zip(*A))


def mul_wide(A, B):
    return [[a[0] * x + a[1] * y + a[2] * z for x, y, z in zip(*B)] for a in A]


def rot(axis, a):
    c, s = math.cos(a), math.sin(a)
    if axis == 0:
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    if axis == 1:
        return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def rotlog(E):
    """Exact SO(3) log through the quaternion; well defined up to and including 180 deg."""
    t = E[0][0] + E[1][1] + E[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        w, v = s / 4, [(E[2][1] - E[1][2]) / s, (E[0][2] - E[2][0]) / s, (E[1][0] - E[0][1]) / s]
    else:
        i = max((0, 1, 2), key=lambda k: E[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1.0 + E[i][i] - E[j][j] - E[k][k])) * 2
        v = [0.0] * 3
        v[i], v[j], v[k] = s / 4, (E[j][i] + E[i][j]) / s, (E[k][i] + E[i][k]) / s
        w = (E[k][j] - E[j][k]) / s
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if n < 1e-9:
        return [0.0, 0.0, 0.0]
    if w < 0:
        w, v = -w, [-c for c in v]
    a = 2 * math.atan2(n, w) / n
    return [a * c for c in v]


def solve_spd(A, b):
    """Cholesky solve; A is small, symmetric and damped."""
    n = len(b)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i):
            Lj, s = L[j], A[i][j]
            for k in range(j):
                s -= Li[k] * Lj[k]
            Li[j] = s / Lj[j]
        s = A[i][i]
        for k in range(i):
            s -= Li[k] * Li[k]
        Li[i] = math.sqrt(max(s, 1e-12))
    y = [0.0] * n
    for i in range(n):
        s = b[i]
        for k in range(i):
            s -= L[i][k] * y[k]
        y[i] = s / L[i][i]
    for i in reversed(range(n)):
        s = y[i]
        for k in range(i + 1, n):
            s -= L[k][i] * y[k]
        y[i] = s / L[i][i]
    return y


def hand_rot(yaw, pitch, roll):
    """Hand axes in the fixture frame. (0,0,0) points fingers into the fixture, index finger up.
    yaw>0 turns the fingers left, pitch>0 dips them, roll>0 rolls right-handed about the pointing axis."""
    return mul(mul(rot(2, math.pi / 2 + yaw), rot(1, pitch)), rot(0, roll))


# ---------------------------------------------------------------- waist+arm IK

LINK = {'l': 'l_hand', 'r': 'r_hand'}
JOINTS = {s: WAIST + ARM[s] for s in 'lr'}


class ArmIK:
    """Weighted damped least squares over waist+arm with an exact null-space posture and hard joint limits."""

    def __init__(self, q_min, q_max):
        self.lo, self.hi = {}, {}
        for s in 'lr':
            lo = [q_min[j] + PAD for j in JOINTS[s]]
            hi = [q_max[j] - PAD for j in JOINTS[s]]
            hi[6] = min(hi[6], STRAIGHT)
            if s == 'l':
                lo[4] = BESIDE
            else:
                hi[4] = -BESIDE
            lo[0], hi[0] = -TWIST, TWIST
            lo[1], hi[1] = -0.25, 0.25
            lo[2], hi[2] = -0.30, TILT
            self.lo[s], self.hi[s] = lo, hi

    def step(self, q, side, p, R, w, tool, rest, waist=0.25, cap=0.03, rest_k=0.02):
        """One in-place update of q toward tool position p and hand rotation R. Returns (pos_err, rot_err)."""
        J_ids, lo, hi = JOINTS[side], self.lo[side], self.hi[side]
        kin = Kin(q)
        Rh, ee = kin.rot(LINK[side]), kin.point(LINK[side], tool)
        e = [p[0] - ee[0], p[1] - ee[1], p[2] - ee[2]]
        pe = math.sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2])
        if pe > 0.05:
            e = [c * 0.05 / pe for c in e]
        Rt = transpose(Rh)
        r = rotlog(mul(R, Rt))
        re = math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
        if re > 0.3:
            r = [c * 0.3 / re for c in r]
        # rotational weights live in hand axes, so roll about the fingers can be left free
        r = app(Rt, r)
        Jv, Jw = kin.jac(LINK[side], J_ids, tool)
        Jw = mul_wide(Rt, Jw)
        act = [i for i in range(6) if w[i] > 1e-6]
        J = [[x * w[i] for x in (Jv[i] if i < 3 else Jw[i - 3])] for i in act]
        err = [(e[i] if i < 3 else r[i - 3]) * w[i] for i in act]
        mob = [waist, waist * 0.4, waist] + [1.0] * 7
        bias = [0.0] * 10
        for k in range(10):
            bias[k] = rest_k * (rest[k] - q[J_ids[k]])
        n, dq = len(act), [0.0] * 10
        for _ in range(3):
            b = [err[i] - sum(J[i][k] * bias[k] for k in range(10) if mob[k]) for i in range(n)]
            A = [[0.0] * n for _ in range(n)]
            for i in range(n):
                Ji = [J[i][k] * mob[k] for k in range(10)]
                for j in range(i + 1):
                    A[i][j] = A[j][i] = sum(x * y for x, y in zip(Ji, J[j]))
            tr = sum(A[i][i] for i in range(n)) / n
            for i in range(n):
                A[i][i] += 4e-4 + 0.002 * tr
            y = solve_spd(A, b)
            dq = [(bias[k] + mob[k] * sum(J[i][k] * y[i] for i in range(n))) if mob[k] else 0.0 for k in range(10)]
            hit = False
            for k in range(10):
                if mob[k]:
                    v = q[J_ids[k]] + dq[k]
                    if (v < lo[k] and dq[k] < 0) or (v > hi[k] and dq[k] > 0):
                        mob[k], bias[k], hit = 0.0, 0.0, True
            if not hit:
                break
        top = max(abs(d) for d in dq)
        k_s = min(1.0, cap / top) if top > 0 else 1.0
        for k, j in enumerate(J_ids):
            v = q[j]
            q[j] = min(max(v + k_s * dq[k], min(lo[k], v)), max(hi[k], v))
        return pe, re

    def reach(self, q, side, p, R, w, tool, rest, iters=150, waist=0.25):
        """Offline-style convergence from q (copied). Used to test a stance before walking to it."""
        q = list(q)
        pe = re = 9.9
        for _ in range(iters):
            pe, re = self.step(q, side, p, R, w, tool, rest, waist, cap=0.2)
        return q, pe, re


# ---------------------------------------------------------------- hands

class Hand:
    """Mirrored compliant hand. Shapes are closing angles for the left hand; the right hand is the exact negative."""
    #            thumb0 thumb1 thumb2  mid0  mid1  idx0  idx1
    SHAPES = {
        'open':   (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        'tucked': (0.0, 0.9, 1.2, -0.15, -0.25, -0.15, -0.25),
        'flat':   (0.0, 0.9, 1.2, 0.0, 0.0, 0.0, 0.0),
        'hook':   (0.0, -0.6, 0.0, -0.15, -1.45, -0.15, -1.45),
        'point':  (0.0, 0.9, 1.4, -1.2, -1.5, 0.0, -0.08),
        'cage':   (0.0, -0.5, 0.1, -0.35, -0.60, -0.35, -0.60),
        'claw':   (0.0, -0.45, 0.2, -0.05, -0.30, -0.05, -0.30),
        'clamp':  (0.0, 0.55, 0.6, -0.60, -0.70, -0.60, -0.70),
        'pinch':  (0.0, 0.7, 0.8, -0.80, -0.90, -0.80, -0.90),     # shuts past the thinnest bar, so it still squeezes one of 6 mm
        'power':  (0.0, 0.7, 0.9, -1.2, -1.5, -1.2, -1.5),
        # Thumb swung over to stand against the index finger alone: a knob slips through the gap between the two fingers. The index
        # stays straight, at its stop, over the knob while the thumb comes up from below; curling first it only climbs onto the knob.
        'claw1':  (-0.32, -0.45, 0.2, 0.0, 0.0, 0.0, 0.0),
        'under1': (-0.32, 1.0, 0.8, 0.0, 0.0, 0.0, 0.0),
        'clamp1': (-0.32, 1.0, 0.9, -0.40, -0.60, -0.40, -0.60),
    }
    KP, KD, LEASH = 6.0, 0.25, 0.35

    @classmethod
    def command(cls, side, shape, aperture, q, out_q, out_kp, out_kd, stiff=1.0):
        """Position command leashed to the measured finger: torque can never exceed KP*stiff*LEASH."""
        s, tgt = SIGN[side], cls.SHAPES[shape]
        worst = 0.0
        for i, (j, v) in enumerate(zip(HAND[side], tgt)):
            want = (s if i else 1.0) * v * (1.0 - aperture)       # thumb0 turns about the palm's normal, which the mirror keeps
            err = want - q[j]
            worst = max(worst, abs(err))
            out_q[j] = q[j] + max(-cls.LEASH, min(cls.LEASH, err))
            out_kp[j], out_kd[j] = cls.KP * stiff, cls.KD
        return worst


TOOLS = {   # contact points in the wrist-yaw frame, left hand (mirror flips y)
    'tip': (0.200, 0.005, 0.0), 'index': (0.205, 0.005, 0.0285), 'palm': (0.110, -0.02, 0.0),
    'hook': (0.150, -0.020, 0.0), 'knuckle': (0.165, 0.005, 0.0), 'middle': (0.205, 0.005, -0.0285), 'pinch': (0.165, -0.030, 0.0),
}


def tool_offset(name, side):
    x, y, z = TOOLS[name]
    return (x, y * SIGN[side], z)


# ---------------------------------------------------------------- servo

def smooth(s):
    s = min(1.0, max(0.0, s))
    return s * s * s * (10 - 15 * s + 6 * s * s)


REST = (0.0, 0.0, 0.0, 0.1, 0.35, 0.0, 0.6, 0.0, 0.0, 0.0)          # elbow-out posture, left arm
PARK = {'fold': (0.25, 0.25, 0.0, -0.35, 0.0, 0.0, 0.0), 'side': (0.35, 0.30, 0.0, 0.7, 0.0, 0.0, 0.0),
        'lift': (0.55, 0.35, 1.30, -1.0, 0.0, 0.0, 0.0),
        'curl': (0.95, 0.25, 0.65, -1.0, 0.0, 0.0, 0.0),       # forearm up while the elbow is still behind the back: past the edge of a worktop
        'back': (0.95, 0.25, 0.0, 0.10, 0.0, 0.0, 0.0), 'high': (0.45, 0.25, 0.0, -1.0, 0.0, 0.0, 0.0)}
W_FULL = (1.0, 1.0, 1.0, 0.16, 0.16, 0.16)


def side_pose(name, side):
    p = PARK[name]
    return [v * m for v, m in zip(p, MIRROR)] if side == 'r' else list(p)


def world_kin(state):
    b = state['body']
    return Kin(state['motors']['q'], b['pelvis_quat'], b['pelvis_pos'])


def rest_of(side):
    return REST if side == 'l' else REST[:3] + tuple(v * m for v, m in zip(REST[3:], MIRROR))


def mirrored(skill):
    """The same skill for the other hand: reflect x, yaw and roll."""
    out = dict(skill, side='l' if skill.get('side', 'r') == 'r' else 'r', id=skill['id'] + '_m')
    if skill.get('hinge') in ('l', 'r'):
        out['hinge'] = 'l' if skill['hinge'] == 'r' else 'r'
    if 'ajar' in skill:
        out['ajar'] = 'l' if skill['ajar'] == 'r' else 'r'
    x, y, yaw = skill['stance']
    out['stance'] = [-x, y, -yaw]
    if 'beside' in skill:               # m the body may stand to the right (+) of its stance when furniture stops it there
        out['beside'] = -skill['beside']
    out['steps'] = []
    for s in skill['steps']:
        s = dict(s)
        for k in ('to', 'by', 'probe', 'at', 'arc', 'lean', 'dodge', 'again'):
            if k in s:
                s[k] = [-s[k][0]] + list(s[k][1:])
        if 'o' in s:
            s['o'] = [-s['o'][0], s['o'][1], -s['o'][2]]
        if 'drag' in s:
            s['drag'] = -s['drag']
        if 'torso' in s:
            s['torso'] = [-s['torso'][0], -s['torso'][1], s['torso'][2]]
        if 'deg' in s and 'arc' in s:
            s['deg'] = -s['deg']
        if 'mark' in s:
            s['mark'] = 'l' if s['mark'] == 'r' else 'r'
        if 'side' in s:
            s['side'] = 'l' if s['side'] == 'r' else 'r'
        out['steps'].append(s)
    return out


class ManipServo:
    """Runs one skill. Every step is one of
         park  {"park": pose, "t": s}                         joint-space move of the working arm
         move  {"to": [x,y,z], "o": [yaw,pitch,roll], "t": s}  straight line, minimum jerk
         by    {"by": [dx,dy,dz], "t": s}                      relative to the present reference
         probe {"probe": [dx,dy,dz], "v": m/s, "f": N}         advance until the surface pushes back; learns the offset
         arc   {"arc": [cx,cy], "deg": a, "t": s, "turn": k}   swing about a vertical hinge; `again` [dx,dy,dz]: where to grip next if the hand comes away empty
         drag  {"drag": W, "deg": a, "t": s, "push": N}        draw a door by its lower edge until it stands open by a (reckoned for a door W wide; the sign says on which side its
                                                               hinge is): the finger already under it presses up with N and pulls by friction, for t at most. Off the edge
                                                               it goes back under, `tries` times; from the step marked `grip` if the door never moved
         hold  {"hold": s}
       Shared keys: then (the task's `then` hook decides which steps follow this one), near (`probe`: the height it should meet something at; if not, this skill does not fit here), deep (`by`: no further behind the front than this), over (`by`: end this far above the edge last pressed on), mark (reached only once this door, 'l' or 'r', stands open), top (`to`: never higher than this above the floor, m), keep (on a step that hands over to the other `side`: the first hand holds on instead of parking), slack (a hand this many m behind ends the step where it is), lip (a probe stopped this many m early gives the skill up), dodge [dx,dy,dz] (a probe stopped more than `bar` m early tries again that far aside; with `hop` it first backs up so many m), hand, ap, w (6 weights), tool, waist, lean [x,y] (CoM shift), bow (trunk pitch at the hips, rad), tall (knees straightened by, rad), tilt, twist, elbow (limits of waist pitch, waist yaw, elbow, rad), stay (no pull toward the rest posture), h, stiff, need (max tip error to finish), along (cap force only along `by`, end when stuck 2 s).
    """
    KP_ARM, KD_ARM, KP_WAIST, KD_WAIST = 5.0, 2.2, 5.0, 2.0
    KI, INT_MAX, ARM_SLEW, FF_WAIST = 0.5, 0.06, 2.0, 1.0
    STEADY = {'KD_ARM': 5.0, 'KD_WAIST': 6.0, 'KI': 1.5}       # skills marked `steady`: the hand swings 5 cm about its path without, and only then is `v_ref` used
    then = None                             # set by the task: called when a step marked `then` ends, returns the steps to put next
    empty = None                            # after a grasp: did the fingers close on nothing?

    def __init__(self, robot):
        self.robot = robot
        self.ik = ArmIK(robot.q_min, robot.q_max)
        self.kp0, self.kd0 = list(robot.kp0), list(robot.kd0)
        self.skill = None

    def start(self, skill, frame, state, kin=None):
        self.skill, self.frame = skill, frame
        self.side = skill.get('side', 'r')
        self.q_ref = list(state['motors']['q'])
        for k, v in self.STEADY.items():
            setattr(self, k, v if skill.get('steady') else getattr(type(self), k))
        self.i, self.k, self.t = -1, 0, 0.0
        self.q_was, self.v_ref = None, [0.0] * len(self.q_ref)      # last command, and how fast it moves
        self.offset = [0.0, 0.0, 0.0]       # tactile correction of the fixture frame (fixture axes)
        self.integ = [0.0, 0.0, 0.0]
        self.p_ref, self.R_ref = None, None
        self.jam = self.done = False
        self.shape, self.ap, self.stiff = 'tucked', 0.0, 1.0
        self.w, self.tool, self.waist = W_FULL, 'tip', 0.25
        self.lean, self.h, self.bow = [0.0, 0.0], skill.get('h', 0.74), 0.0
        self.tall, self.tilt, self.twist, self.elbow, self.kept = 0.0, TILT, TWIST, STRAIGHT, None
        self.frozen, self.err, self.idle = None, 0.0, None
        self.force, self.give = [0.0] * 3, [0.0] * 3
        self.stalled = 0
        self.empty, self.marks = None, []          # `mark`: a step that is only reached once this door ('l' or 'r') stands open
        self.ajar = None                           # the door last drawn a little way open
        self.log = []
        self.opened, self.regrips = 0.0, 0
        self.astray, self.goon, self.edge = 0, False, None
        self.parks, self.trail = [], []     # how the working hand got where it is: joint poses, then places passed
        self.meas, self.R_meas = self._measure(state, kin or world_kin(state))
        self._next(state)

    # -- sensing
    def _measure(self, state, kin):
        """Tool position, hand rotation and external hand force, all in fixture axes."""
        self.kin, self.F = kin, rot(2, self.frame.yaw)
        link, tool = LINK[self.side], tool_offset(self.tool, self.side)
        ids, tau = ARM[self.side], state['motors']['tau']
        Jv, _ = kin.jac(link, ids, tool)
        self.g_arm = {s: kin.gravity(ARM[s]) for s in 'lr'}
        self.g_waist = kin.gravity(WAIST)
        r = [g - tau[j] for g, j in zip(self.g_arm[self.side], ids)]
        A = [[sum(x * y for x, y in zip(Jv[i], Jv[k])) + (0.0008 if i == k else 0.0) for k in (0, 1, 2)] for i in (0, 1, 2)]
        f = tapp(self.F, solve_spd(A, [sum(x * y for x, y in zip(Jv[i], r)) for i in (0, 1, 2)]))
        self.force = [a + 0.08 * (b - a) for a, b in zip(self.force, f)]
        return self.frame.into(kin.point(link, tool)), mul(transpose(self.F), kin.rot(link))

    # -- sequencing
    def _next(self, state):
        if self.i >= 0 and self.seg.get('then') and self.then:      # what comes next depends on what was just felt
            at = self.i + 1
            self.skill = dict(self.skill, steps=self.skill['steps'][:at] + self.then() + self.skill['steps'][at:])
        self.i += 1
        steps = self.skill['steps']
        if self.i >= len(steps):
            self.done = True
            self.i = len(steps) - 1
            return
        s = self.seg = steps[self.i]
        if 'arc' in s and self.shape == 'clamp':
            self._check_grip(state, 'grip')
        if s.get('side', self.side) != self.side:        # the other hand takes over; this one parks itself
            self.idle = (self.shape, self.ap) if s.get('keep') else None        # `keep`: it stays where it is, fingers as they are
            self.side, self.p_ref, self.parks, self.trail = s['side'], None, [], []
            self.offset = [0.0, self.offset[1], 0.0]     # how deep the front stands was felt for both hands; sideways and up belong to the grip
            self.integ, self.give, self.force = [0.0] * 3, [0.0] * 3, [0.0] * 3
            self.meas, self.R_meas = self._measure(state, self.kin)
        self.offset = [a + b for a, b in zip(self.offset, s.get('shift', (0.0, 0.0, 0.0)))]
        if 'mark' in s:
            self.marks.append(s['mark'])
        self.idling, self.paused = 0, None
        self.t, self.stalled, self.speed, self.last = 0.0, 0, s.get('v', 0.06), None
        self.shape, self.ap = s.get('hand', self.shape), s.get('ap', self.ap)
        self.w, self.stiff = tuple(s.get('w', self.w)), s.get('stiff', self.stiff)
        self.waist, self.lean, self.h = s.get('waist', self.waist), s.get('lean', self.lean), s.get('h', self.h)
        self.bow, self.tall, self.tilt = s.get('bow', self.bow), s.get('tall', self.tall), s.get('tilt', self.tilt)
        self.twist, self.elbow = s.get('twist', self.twist), s.get('elbow', self.elbow)
        self.kept = [self.q_ref[j] for j in JOINTS[self.side]] if s.get('stay') else None
        if s.get('tool', self.tool) != self.tool:
            self.tool, self.p_ref = s['tool'], None
        self.integ = [0.0, 0.0, 0.0] if 'park' in s else self.integ
        if 'park' in s:
            self.parks = [s['park']] if self.trail else self.parks + [s['park']]
            self.trail = []
            self.p_ref = None
            self.q0 = [self.q_ref[j] for j in ARM[self.side]]
            self.w0 = [self.q_ref[j] for j in WAIST]
            return
        if self.p_ref is None:
            p, self.R_ref = self._measure(state, self.kin)
            self.p_ref = [p[i] - self.offset[i] for i in (0, 1, 2)]
            self.integ = [0.0, 0.0, 0.0]
        self.p0, self.R0 = list(self.p_ref), self.R_ref
        self.R1 = self.R_ref
        if 'o' in s:
            o = s['o']
            self.R1 = hand_rot(*o)
        elif 'R' in s:
            self.R1 = s['R']
        self.dlog = rotlog(mul(self.R1, transpose(self.R0)))
        if 'drag' in s:
            self.m0, self.loose, self.lead = None, 0, 0.0

    def _check_grip(self, state, word):
        """Fingers that shut all the way hold nothing, so why go on. Before the pull that can deceive both ways (a thin bar reads as
        empty, air as full while a finger leans on the door): steps with `again` are judged only once they have pulled."""
        q = state['motors']['q']
        gap = max(abs(SIGN[self.side] * q[j] - v) for j, v in zip(HAND[self.side], Hand.SHAPES['clamp']))
        self.empty = gap < SHUT
        self.jam = self.jam or self.empty and (word == 'pull' or 'again' not in self.seg)
        self.log.append((word, self.i, round(gap, 3)))

    def _reference(self, s, k):
        """Reference at normalised time k for Cartesian segments."""
        if 'to' in s:
            p1 = [*s['to'][:2], min(s['to'][2], s.get('top', 9.9) - self.frame.z)]
        elif 'by' in s:
            p1 = [self.p0[i] + s['by'][i] for i in (0, 1, 2)]
            p1[1] = min(p1[1], s.get('deep', 9.9))
        elif 'arc' in s:
            cx, cy = s['arc']
            a = math.radians(s['deg']) * k
            c, n = math.cos(a), math.sin(a)
            dx, dy = self.p0[0] - cx, self.p0[1] - cy
            self.p_ref = [cx + c * dx - n * dy, cy + n * dx + c * dy, self.p0[2] + s.get('dz', 0.0) * k]
            self.R_ref = mul(rot(2, a * s.get('turn', 1.0)), self.R0)
            return
        else:
            p1 = self.p0
        if 'over' in s and self.edge is not None:               # so high above the edge the finger has been pressing on
            p1 = [*p1[:2], self.edge - self.offset[2] + s['over']]
        self.p_ref = [self.p0[i] + k * (p1[i] - self.p0[i]) for i in (0, 1, 2)]
        n = math.sqrt(sum(c * c for c in self.dlog))
        if n > 1e-6:
            ax = [c / n for c in self.dlog]
            a = n * k
            c, d, v = math.cos(a), math.sin(a), 1 - math.cos(a)
            x, y, z = ax
            E = [[c + x * x * v, x * y * v - z * d, x * z * v + y * d],
                 [y * x * v + z * d, c + y * y * v, y * z * v - x * d],
                 [z * x * v - y * d, z * y * v + x * d, c + z * z * v]]
            self.R_ref = mul(E, self.R0)

    def _drag(self, state, meas):
        """The finger presses up on the lower edge of a door and draws it open by friction. Only the pull is commanded: sideways the
        door carries the finger along on its own circle, however wide it is. The pull stays a fixed share of the press, or the finger creeps off the front."""
        s = self.seg
        firm = -self.force[2]
        if self.m0 is None:                                     # the probe before this step stands on it already
            self.m0, self.edge = s.get('since') or list(meas), meas[2]
            self.integ, self.lead, self.haul, self.slide, self.drawn = [0.0] * 3, 0.015, 0.0, self.p0[0], self.p0[1]
        start = min(self.m0[1], self.offset[1] + THICK)             # deeper than the door is thick the finger only rubs on the cabinet's floor
        self.opened = math.degrees(math.asin(clamp((start - meas[1]) / abs(s['drag']), 0.0, 0.95)))
        self.lead = clamp(self.lead + DT * clamp(0.02 * (s['push'] - firm), -0.06, 0.06), 0.0, 0.08)
        self.loose = self.loose + 1 if firm < 0.25 * s['push'] and self.lead > 0.05 else 0
        if meas[2] > self.edge + SPRUNG and self.opened < 2 and meas[2] < self.offset[2] + HIGHEST:       # the thumb stood on something below the door: this is the edge
            self.edge, self.loose = meas[2], 0
        if self.loose > 50 or meas[2] > self.edge + SPRUNG:
            return self._again(s, 'lost', meas)
        x, y, v = meas[0] - self.offset[0], meas[1] - self.offset[1], s.get('v', 0.10)
        self.slide += DT * 8.0 * (x - self.slide)
        self.drawn += clamp(y - self.drawn, -v * DT, v * DT)
        self.haul = clamp(self.haul + DT * clamp(0.02 * (s.get('haul', 0.45) * firm - self.force[1]), -0.10, 0.10), 0.0, 0.12)
        self.p_ref = [self.slide, self.drawn - self.haul, self.p0[2] + self.lead]
        gone = min(1.0, self.opened / s['deg'])
        self.R_ref = mul(rot(2, math.copysign(math.radians(s['deg']), s['drag']) * gone * s.get('turn', 0.5)), self.R0)
        if self.t > s['t']:
            return self._again(s, 'stuck', meas)
        if gone >= 1.0:
            self.log.append(('dragged', self.i, round(self.opened, 1)))
            self.goon, self.ajar = True, 'r' if s['drag'] > 0 else 'l'
            return True
        return False

    def _again(self, s, word, meas):
        """The finger came off the edge. Far enough open is good enough. A door on its way falls shut slowly: a little back under it at
        once, and on. One that never moved is taken from the step marked `grip` again."""
        self.log.append((word, self.i, round(self.opened, 1), [round(c, 3) for c in meas]))
        steps, self.empty, self.goon = self.skill['steps'], self.opened < 4, True
        if self.regrips >= (s.get('tries', 0) if self.opened > 4 else 2) or self.opened > ENOUGH:
            self.jam = self.opened <= ENOUGH
            self.ajar = None if self.jam else 'r' if s['drag'] > 0 else 'l'
            return True
        self.regrips += 1
        if self.opened > 4:
            x, y, low = meas[0] - self.offset[0], meas[1] - self.offset[1], self.edge - self.offset[2] - 0.035
            back = [{'to': [x, y, low], 't': .2, 'wait': 0., 'need': .03}, {'to': [x, y + s.get('back', .08), low], 't': .25, 'wait': .1, 'need': .03},
                    {'probe': [0, 0, .07], 'v': .2, 'f': 6.0, 'f_max': 20, 'press': 0.0}, dict(s, since=self.m0)]
        else:
            first = max(i for i, x in enumerate(steps[:self.i]) if x.get('grip'))
            back = [{'by': [0, 0, -0.08], 't': .5, 'wait': .2}, dict(steps[first], t=.6), *steps[first + 1:self.i + 1]]
        self.skill = dict(self.skill, steps=steps[:self.i + 1] + back + steps[self.i + 1:])
        return True

    def _advance(self, state, meas):
        s = self.seg
        self.t += DT
        self.astray = self.astray + 1 if not any(k in s for k in ('park', 'drag', 'slack')) and self.err > ASTRAY else 0
        if self.astray > 300 and any('drag' in x for x in self.skill['steps']):       # the feet have moved: this reach is over
            self.log.append(('astray', self.i, round(self.err, 3)))
            self.jam = True
            return
        dur = s.get('t', 0.0) or s.get('hold', 0.0) or 1e-3
        if 'park' in s:
            k = smooth(self.t / dur)
            goal = side_pose(s['park'], self.side) if isinstance(s['park'], str) else s['park']
            for j, a, b in zip(ARM[self.side], self.q0, goal):
                self.q_ref[j] = a + k * (b - a)
            for j, a, b in zip(WAIST, self.w0, s.get('torso', (0.0, 0.0, 0.0))):
                self.q_ref[j] = a + k * (b - a)
            if self.t >= dur:
                self._next(state)
            return
        d = s.get('probe', (0, 0, 0))
        behind = sum(a * (b + c - m) for a, b, c, m in zip(d, self.p_ref, self.offset, meas)) / (math.hypot(*d) or 1.0)        # along the way it goes: aside of it counts for nothing
        if behind > s.get('slack', 9.9):                        # what it pushes comes along only so fast: wait for it, until nothing moves any more
            self.t -= DT
            self.idling += 1
            here = math.dist(meas, self.paused) if self.paused else 9.9
            if self.idling % 100 == 1:
                self.paused = list(meas)
                if here < 0.002:                                # as far as the arm goes
                    self.log.append(('reach', self.i, [round(c, 3) for c in meas]))
                    self.p_ref, self.integ = [a - b for a, b in zip(meas, self.offset)], [0.0] * 3
                    self._next(state)
                    return
        if 'probe' in s:
            d = s['probe']
            far = math.sqrt(sum(c * c for c in d))
            u = [c / far for c in d]
            gone = min(far, s.get('v', 0.06) * self.t)
            self.p_ref = [self.p0[i] + u[i] * gone for i in (0, 1, 2)]
            push = -sum(self.force[i] * u[i] for i in (0, 1, 2))
            here = sum(meas[i] * u[i] for i in (0, 1, 2))
            v = s.get('v', 0.06)
            self.speed += 0.04 * ((here - self.last) / DT - self.speed) if self.last is not None else 0.0
            self.farthest = here if self.last is None else max(self.farthest, here)
            self.last = here
            ahead = sum((self.p_ref[i] + self.offset[i] - meas[i]) * u[i] for i in (0, 1, 2))
            firm = push > s.get('f', 6.0) or ahead > s.get('lag', 9.9) and push > 0.5 * s.get('f', 6.0)     # `lag`: a stretched arm pushes softly
            still = firm and self.speed < 0.4 * v and self.t > 0.2 and here > self.farthest - PASSED
            self.stalled = self.stalled + 1 if still else 0
            if self.stalled >= 15:
                touch = [meas[i] for i in (0, 1, 2)]
                want = s.get('at')                       # where contact should have been, fixture frame
                short = sum((want[m] - touch[m] + self.offset[m]) * u[m] for m in (0, 1, 2)) if want else 0.0
                if 'dodge' in s and short > s.get('bar', BAR):         # that was the end of a handle bar, not the front behind it: pass beside it
                    steps, again = self.skill['steps'], {k: v for k, v in s.items() if k != 'dodge'}
                    self.log.append(('bar', self.i, round(short, 3)))
                    aside, rest = [{'to': list(self.p0), 't': 0.5}, {'by': [0, 0, 0], 'shift': s['dodge'], 't': 0.4}], steps[self.i + 1:]
                    if 'hop' in s:                       # it stands on the thing: up, over its edge and down beside it; the next stroke is that much longer
                        up = [touch[m] - self.offset[m] - u[m] * s['hop'] for m in (0, 1, 2)]
                        aside = [{'to': up, 't': 0.5}, {'to': [a + b for a, b in zip(up, s['dodge'])], 't': 0.6, 'need': 0.03},
                                 {'to': [a + b for a, b in zip(self.p0, s['dodge'])], 't': 0.8, 'need': 0.03}]
                        if rest and 'by' in rest[0]:
                            rest = [dict(rest[0], by=[a - b for a, b in zip(rest[0]['by'], s['dodge'])]), *rest[1:]]
                    self.skill = dict(self.skill, steps=steps[:self.i + 1] + aside + [again] + rest)
                    self.integ = [0.0, 0.0, 0.0]
                    self._next(state)
                    return
                if not -OFF_EDGE <= touch[2] - self.offset[2] - s.get('near', touch[2] - self.offset[2]) <= HIGH_EDGE:       # something stands under the door
                    self.log.append(('no edge', self.i, round(touch[2], 3)))
                    self.jam = True
                    return
                if short > s.get('lip', 9.9):            # a worktop lip in front of the gap this motion needs: another one must do it
                    self.log.append(('lip', self.i, round(short, 3)))
                    self.jam = True
                    return
                if want is not None:
                    self.offset = [self.offset[i] + u[i] * sum((touch[m] - self.offset[m] - want[m]) * u[m]
                                                               for m in (0, 1, 2)) for i in (0, 1, 2)]
                self.p_ref = [touch[i] - self.offset[i] + u[i] * s.get('press', 0.01) for i in (0, 1, 2)]
                self.integ = [0.0, 0.0, 0.0]
                self.log.append(('touch', self.i, [round(c, 3) for c in touch]))
                self._next(state)
            elif gone >= far and self.t > far / s.get('v', 0.06) + 0.3:
                self.log.append(('missed', self.i))
                self.jam = s.get('must', False)
                self._next(state)
            return
        if 'again' in s and self.t - DT < PULLED * dur <= self.t:
            self._check_grip(state, 'pull')
        if 'drag' in s:
            if self._drag(state, meas) and self.goon:
                self.goon = False
                self.p_ref, self.integ = [a - b for a, b in zip(meas, self.offset)], [0.0] * 3       # on from where the finger is, not from where it was pulling to
                self._next(state)
            return
        self._reference(s, smooth(self.t / dur))
        late = self.t - dur
        if self.err > s.get('slack', 9.9) and self.t > 0.3:      # out of reach: more would only wind the arm up against the own torso
            self.log.append(('reach', self.i, round(self.err, 3)))
            self.p_ref = [meas[i] - self.offset[i] for i in (0, 1, 2)]
            self.integ = [0.0, 0.0, 0.0]
            self._next(state)
            return
        idle = late > 0.6 and math.dist(self.force, (0, 0, 0)) < 4.0     # nothing resists: waiting gains nothing
        if s.get('along'):                               # a push that no longer moves anything is on the wrong thing
            if self.last is None or math.dist(meas, self.last) > 0.006:
                self.last, self.stalled = meas, 0
            self.stalled += 1
            idle = idle or self.t > 1.5 and self.stalled > 1000
        if late >= 0 and (self.err <= s.get('need', 0.02) or idle or late > s.get('wait', 0.6)):
            if self.err > s.get('fail', 9.9):
                self.jam = True
            self.log.append((self.i, round(self.err, 3)))
            self._next(state)

    def reach(self):
        """What a fresh process needs to take this hand home: JSON, small."""
        f = self.frame
        return {'side': self.side, 'h': self.h, 'frame': [f.x, f.y, f.z, f.yaw], 'parks': self.parks,
                'trail': [[[round(c, 4) for c in p], [[round(c, 4) for c in row] for row in R], tool] for p, R, tool in self.trail]}

    def resume(self, out, state, kin=None):
        """Take over an arm another process left reaching: hold it where it is, knowing the way it came."""
        self.start({'side': out['side'], 'h': out['h'], 'steps': [{'hold': .1}]}, Frame(*out['frame']), state, kin)
        self.parks, self.trail = list(out['parks']), [tuple(t) for t in out['trail']]

    def way_out(self):
        """The skill that takes the working hand back to the body before the legs may walk. An arm sent straight from a reach to its
        walking pose sweeps metres of kitchen and hooks whatever handle it meets. Overhead it retraces its own path, a low hand
        just backs out; both keep yielding to contact."""
        w = [1, 1, 1, .05, .05, .05]
        if self.meas[2] + self.frame.z < OVERHEAD:
            steps = [{'by': [0, -BACK_OUT, 0], 't': .7, 'wait': .1}] if self.trail else []
        else:
            i, steps = len(self.trail) - 1, []
            while i > 0:                                     # back along the path, cutting its loops short
                q, near = self.trail[i][0], [j for j in range(i) if math.dist(self.trail[j][0], self.trail[i][0]) < 1.5 * TRAIL]
                i = min(near, default=i - 1)
                p, R, tool = self.trail[i]
                steps.append({'to': p, 'R': R, 'tool': tool, 't': max(.35, math.dist(p, q) / RETRACE), 'wait': .1})
            steps += [{'park': p, 't': .7, 'hand': 'tucked'} for p in self.parks[::-1]]
        steps = [s if 'park' in s else dict(s, hand='open', w=w, f_max=F_MAX) for s in steps]
        return {'id': 'withdraw', 'steady': self.skill.get('steady', False), 'side': self.side, 'h': self.h, 'steps': steps + [{'park': 'back', 't': .7, 'hand': 'tucked'}]}

    def freeze(self, state):
        """Success: hold what is, not what was asked for, and ease the weight back."""
        if self.frozen is None:
            self.frozen = list(state['motors']['q'])
            self.lean = [self.lean[0], self.lean[1] + HOLD_BACK]

    def thaw(self):
        if self.frozen is not None:
            self.frozen = None
            self.lean = [self.lean[0], self.lean[1] - HOLD_BACK]

    def step(self, state, kin=None):
        """-> {'q','kp','kd','tau'} (43 each; leg entries are None), after advancing the reference one tick."""
        q = state['motors']['q']
        meas, self.R_meas = self._measure(state, kin or world_kin(state))
        self.meas = meas
        if self.frozen is None:
            if not self.done:
                self._advance(state, meas)
            if self.p_ref is not None and 'park' not in self.seg:
                self._cartesian(state, meas)
                if not self.trail or math.dist(meas, self.trail[-1][0]) > TRAIL or self.tool != self.trail[-1][2]:
                    self.trail.append((list(meas), self.R_ref, self.tool))
        return self._command(q)

    def _cartesian(self, state, meas):
        goal = [self.p_ref[i] + self.offset[i] for i in (0, 1, 2)]
        e = [goal[i] - meas[i] for i in (0, 1, 2)]
        self.err = math.sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2])
        if self.seg.get('i', 1):
            d = self.seg.get('probe', (0, 0, 0))
            for i in (0, 1, 2):
                if d[i] or abs(self.force[i]) > 0.7 * F_MAX:
                    continue                             # never wind up against the surface being probed
                if e[i] * self.integ[i] < 0:
                    self.integ[i] *= 0.98                # unwind fast once friction breaks
                self.integ[i] = max(-self.INT_MAX, min(self.INT_MAX, self.integ[i] + self.KI * DT * e[i]))
        # admittance: whatever the hand feels beyond f_max moves the reference away, slowly recovered. `along` steps count
        # only force in their own direction, for a shoulder resting on a counter reads as force on the other axes. Not the
        # default: fingers pressed into a front must still yield, or the robot shoves itself over backwards.
        f, d = self.force, self.seg.get('by')
        if d and self.seg.get('along'):
            u = sum(c * c for c in d) or 1.0
            k = sum(a * b for a, b in zip(f, d)) / u
            f = [k * c for c in d]
        n = math.sqrt(sum(c * c for c in f))
        over = max(0.0, n - self.seg.get('f_max', F_MAX))
        for i in (0, 1, 2):
            self.give[i] += DT * ((8.0 * over * f[i] / (n * K_YIELD) if over else 0.0) - 0.8 * self.give[i])
            self.give[i] = clamp(self.give[i], -0.10, 0.10)
        goal = self.frame.out([goal[i] + self.integ[i] + self.give[i] for i in (0, 1, 2)])
        Rp, pp = self.kin.link(0)
        g = tapp(Rp, [goal[i] - pp[i] for i in (0, 1, 2)])
        R = mul(transpose(Rp), mul(self.F, self.R_ref))
        w = self.w
        lo, hi = self.ik.lo[self.side], self.ik.hi[self.side]
        lo[0], hi[0], hi[2], hi[6] = -self.twist, self.twist, self.tilt, self.elbow
        self.ik.step(self.q_ref, self.side, g, R, w, tool_offset(self.tool, self.side), self.kept or rest_of(self.side),
                     self.waist, cap=self.ARM_SLEW * DT)

    def _command(self, q):
        n = len(q)
        out, kp, kd, tau = [None] * n, [None] * n, [None] * n, [0.0] * n
        ref = self.frozen or self.q_ref
        for j in (*WAIST, *ARM['l'], *ARM['r']):         # damp what differs from the wanted motion, not the motion itself
            v = clamp((ref[j] - self.q_was[j]) / DT, -2.5, 2.5) if self.q_was and self.skill.get('steady') else 0.0
            self.v_ref[j] += 0.15 * (v - self.v_ref[j])
        self.q_was = list(ref)
        idle = 'l' if self.side == 'r' else 'r'
        if self.frozen is None and self.idle is None:
            park = side_pose(self.skill.get('idle', 'back'), idle)
            for j, v in zip(ARM[idle], park):
                d = v - self.q_ref[j]
                self.q_ref[j] += max(-1.5 * DT, min(1.5 * DT, d))
        for j, t in zip(WAIST, self.g_waist):
            out[j], kp[j], kd[j], tau[j] = ref[j], self.kp0[j] * self.KP_WAIST, self.kd0[j] * self.KD_WAIST, self.FF_WAIST * t
            tau[j] += kd[j] * self.v_ref[j]
        for s in 'lr':
            k = self.stiff if s == self.side else 1.0
            for j, t in zip(ARM[s], self.g_arm[s]):
                out[j], kp[j], kd[j], tau[j] = ref[j], self.kp0[j] * self.KP_ARM * k, self.kd0[j] * self.KD_ARM * k ** 0.5, t
                tau[j] += kd[j] * self.v_ref[j]
        Hand.command(self.side, self.shape, self.ap, q, out, kp, kd, self.skill.get('grip', 1.0))
        Hand.command(idle, *(self.idle or ('tucked', 0.0)), q, out, kp, kd, self.skill.get('grip', 1.0) if self.idle else 0.5)
        return {'q': out, 'kp': kp, 'kd': kd, 'tau': tau}
