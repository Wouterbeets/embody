"""Two Allegro hands put a hot dog in a microwave: right hand opens, loads and presses start, left hand shuts the door.

Every skill is a list of waypoints. A waypoint moves one or both hands at a bounded speed; the bet on the skill is
about the world (door angle, food height, food inside), never about the hand having finished its path.
World axes: x away from the robot, y to its left, z up. Hand axes: x along the fingers, z out of the palm.
"""
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

X, Y, Z = np.eye(3)
FINGERS = 'ff', 'mf', 'rf', 'th'
HINGE = np.array([-0.2202, 0.27])            # door hinge relative to the microwave, world axes
RADIUS = 0.432                               # hinge to handle bar
LAG = 0.40, 0.57                             # seconds the arm controller trails a moving target: position, rotation


def pose(fingers, palm):
    """Quaternion wxyz of a flange whose fingers point along `fingers` and whose palm faces `palm`."""
    x = np.asarray(fingers, float) / np.linalg.norm(fingers)
    z = np.asarray(palm, float) - x * np.dot(palm, x)
    z /= np.linalg.norm(z)
    return Rotation.from_matrix(np.column_stack([x, np.cross(z, x), z]))


def hand(ff, mf, rf, th):
    return np.array([*ff, *mf, *rf, *th], float)


FLAT = hand([0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [.263, 0, 0, 0])
HOOK = hand([.08, 0, 1.55, .1], [0, 0, 1.55, .1], [-.08, 0, 1.55, .1], [.263, 0, 0, 0])
# Thumb tucked back so that it comes down behind the food; the first version landed on top of it.
OPEN = hand([-.12, 0, .90, .7], [0, 0, .95, .7], [.12, 0, .90, .7], [.98, 1.16, .99, 1.7])
PINCH = hand([-.04, .2, 1.70, 1.0], [0, .2, 1.70, 1.0], [.04, .2, 1.70, 1.0], [1.39, .25, 1.05, .75])


class Arm:
    """A target that moves at a bounded speed, led by the controller's own lag so that the hand keeps up."""

    def __init__(self, obs, dt):
        self.dt = dt
        self.p = np.array(obs['pos'])
        self.r = Rotation.from_quat(obs['quat'], scalar_first=True)
        self.f = np.clip(obs['fingers'], 0, 2)
        self.goal = self.p, self.r, self.f
        self.speed = .5
        self.v, self.w = np.zeros(3), np.zeros(3)

    def to(self, p=None, r=None, f=None, speed=.5):
        self.goal = (self.goal[0] if p is None else np.asarray(p, float), r or self.goal[1],
                     self.goal[2] if f is None else f)
        self.speed = speed

    def left(self):
        return np.linalg.norm(self.goal[0] - self.p), (self.goal[1] * self.r.inv()).magnitude()

    def tick(self):
        gap, turn = self.goal[0] - self.p, (self.goal[1] * self.r.inv()).as_rotvec()
        n, a = np.linalg.norm(gap), np.linalg.norm(turn)
        T = max(n / self.speed, a / (self.speed * 5), self.dt)      # arrive with position and rotation together
        want_v, want_w = gap / T, turn / T
        self.v += np.clip(want_v - self.v, -.06, .06)
        self.w += np.clip(want_w - self.w, -.3, .3)
        self.p = self.p + self.v * self.dt
        self.r = Rotation.from_rotvec(self.w * self.dt) * self.r
        if n < .01 and a < .05:
            self.p, self.r, self.v, self.w = self.goal[0], self.goal[1], self.v * .5, self.w * .5
        self.f = self.f + np.clip(self.goal[2] - self.f, -.12, .12)
        q = (Rotation.from_rotvec(self.w * LAG[1]) * self.r).as_quat(scalar_first=True)
        return np.r_[self.p + self.v * LAG[0], q, self.f]


class Body:
    def reset(self, obs, world):
        self.arms = {s: Arm(obs[s], world.dt) for s in 'RL'}
        self.home = {s: (np.array(obs[s]['pos']), self.arms[s].r) for s in 'RL'}
        self.table = obs['table_z']
        self.running, self.path, self.wait = None, [], 0
        self.box, self.looks, self.empty, self.shift, self.pushed = np.zeros(3), 0, 0, 0., None
        self.felt_shut = False
        self.still, self.leaning = np.array(obs['L']['pos']), 0

    # ---- what the body knows about the scene -------------------------------------------------
    def eye(self, obs):
        self.looks += 1                                          # the microwave never moves: average every look at it
        self.box = self.box + (obs['things']['microwave_object'][0] - self.box) / self.looks
        self.box[2] = self.table + .18                           # and it stands on the table
        self.food, q = obs['things']['hot_dog']
        along = Rotation.from_quat(q, scalar_first=True).apply(X)
        self.along = along if along[1] > 0 else -along
        self.angle = -obs['hinges']['microjoint']
        self.inside = self.food - self.box                       # world axes; the front wall is at x = -0.17

    def leans(self, obs):
        """The left hand is pushing the door home and has stopped well short of its target: the door is against its stop.
        An angle read by eye can be two degrees out, which is more than the 0.6 degrees that counts as shut."""
        here = obs['L']['pos']
        moved, self.still = np.linalg.norm(here - self.still), here.copy()
        arm = self.arms['L']
        return (self.running or '').startswith('shut') and not self.path and moved < .0006 and arm.p[0] - here[0] > .03

    def feel(self, obs):
        """Which digits of the right hand are pressing on something, and whether the pinch has hold of something.
        With touch: contact force. Without: a finger stopped short of its target, and the gap left in the pinch."""
        hand, want = obs['R'], self.arms['R'].f
        tips = hand['tips']
        if obs['touch']:
            press = {f: obs['touch']['R' + f] for f in FINGERS}
            pads = {f: press[f] > 1. for f in FINGERS}
            grip = press['th'] > .3 and max(press[f] for f in FINGERS[:3]) > .3
        else:
            short = np.abs(want - hand['fingers']).reshape(4, 4)[:, 1:].max(1)
            pads = dict(zip(FINGERS, short > .15))
            grip = np.linalg.norm(tips['th'] - np.mean([tips[f] for f in FINGERS[:3]], 0)) > .118     # 0.13 on the food, 0.08 to 0.11 on nothing
        return pads, grip and np.allclose(want, PINCH, atol=.02)

    def door(self, r, off, z, angle=None):
        """Point at radius r along the door and `off` in front of it."""
        a = self.angle if angle is None else angle
        d, n = np.array([-np.sin(a), -np.cos(a)]), np.array([-np.cos(a), np.sin(a)])
        return np.r_[self.box[:2] + HINGE + r * d + off * n, self.box[2] + z]

    def sense(self, obs):
        self.obs = obs
        self.eye(obs)
        i = self.inside
        food_in = -.18 < i[0] < .2 and -.15 < i[1] < .26 and -.125 < i[2] < .14    # on the table it sits at -0.15
        settled = food_in and i[2] < -.06
        self.pads, grip = self.feel(obs)
        self.empty = 0 if grip else self.empty + 1               # ticks since the hand last had hold of something
        # The eyes are late, so the fingers say whether it is held: they cannot close on anything else up here.
        lifted = self.empty < 5 and obs['R']['pos'][2] > self.table + .20
        self.leaning = self.leaning + 1 if self.leans(obs) else 0
        if self.angle > .3:
            self.felt_shut = False
        elif self.leaning >= 8:
            self.felt_shut = True
        return {'subject': 'cook',
                'door': 'shut' if self.angle < .008 or self.felt_shut else 'wide' if self.angle > .95 else 'ajar',
                'food': 'in' if settled else 'held' if lifted else 'loose',
                'spent': self.running is not None and (not self.path and self.wait <= 0 or self.lost(food_in)),
                'hand': 'clear' if np.linalg.norm(obs['R']['pos'] - self.door(RADIUS, .055, 0)) > .22 else 'busy',
                'over': False}

    @staticmethod
    def reach(box, x, dz=0):
        """Flange pose that puts the middle fingertip level with the start button, `x` from the microwave centre.
        Fingers slope down: held level, the arm folds until it can no longer push."""
        a = np.radians(30)
        r = pose(np.cos(a) * X - np.sin(a) * Z, -np.sin(a) * X - np.cos(a) * Z)
        return box + [x, -.267, -.072 + dz] - r.apply([.178, 0, .03]), r

    def lost(self, food_in):
        """Nothing left between the fingers: end the bet now instead of loading an empty hand."""
        return self.running == 'load' and len(self.path) >= 2 and self.empty >= 10 and not food_in

    # ---- skills --------------------------------------------------------------------------------
    def propose(self, s):
        def bet(expect, within, want=.9):
            return {'act': 'go', 'expect': expect, 'within': within, 'want': want, 'until': {'spent': True}}
        if s['food'] == 'in':
            if s['door'] == 'shut':
                return {'press': bet({'over': True}, 200), 'press_left': bet({'over': True}, 200, .8),
                        'press_right': bet({'over': True}, 200, .7), 'press_low': bet({'over': True}, 200, .6)}
            return {'shut': bet({'door': 'shut'}, 300), 'shut_hard': bet({'door': 'shut'}, 300, .6)}
        if s['door'] != 'wide':
            return {'pull': bet({'door': 'wide', 'hand': 'clear'}, 400), 'pull_deep': bet({'door': 'wide', 'hand': 'clear'}, 400, .6)}
        if s['food'] == 'loose':
            return {'pinch': bet({'food': 'held'}, 250), 'pinch_far': bet({'food': 'held'}, 250, .7),
                    'pinch_near': bet({'food': 'held'}, 250, .6)}
        return {'load': bet({'food': 'in'}, 300)}

    def start(self, name):
        """Build the waypoint list: (arm, position, rotation, fingers, speed, ticks to dwell)."""
        P, box, food = [], self.box, self.food
        R, L = self.home['R'], self.home['L']
        kind, _, how = name.partition('_')
        if kind == 'pull':
            face_left = pose(X, Y)
            in_x = {'': -.411, 'deep': -.403}[how] + .05
            z = .009
            P += [('R', box + [in_x, -.34, z], face_left, HOOK, .6, 0),
                  ('R', box + [in_x, -.222, z], face_left, HOOK, .25, 5)]
            for a in np.arange(.1, 1.21, .1):
                bar = self.door(RADIUS, .055, z, a)
                P.append(('R', bar + [-.126, -.065, 0], face_left, HOOK, .3, 0))
            P += [('R', P[-1][1], face_left, FLAT, .3, 12), ('R', P[-1][1] + [-.09, -.02, 0], face_left, FLAT, .4, 0),
                  ('R', P[-1][1] + [-.07, -.24, .05], face_left, FLAT, .6, 0)]
        elif kind == 'pinch':
            side = self.along * [1, 1, 0]
            fwd = np.cross(side, Z)
            r = pose(fwd, -Z)
            if self.pushed:                  # last time a digit came down on the food: move that digit off it
                self.shift += {'th': .012, 'fingers': -.012}[self.pushed]
            self.pushed = None
            ahead = {'': .082, 'far': .092, 'near': .072}[how] + np.clip(self.shift, -.036, .036)
            over = np.r_[food[:2], self.table] - fwd * ahead
            P += [('R', over + [0, 0, .24], r, OPEN, .6, 0), ('R', over + [0, 0, .116], r, OPEN, .3, 6),
                  ('R', over + [0, 0, .116], r, PINCH, .3, 14), ('R', over + [0, 0, .25], r, PINCH, .3, 8)]
        elif kind == 'load':
            tilt = np.radians(35)
            r = pose(np.cos(tilt) * X + np.sin(tilt) * Z, np.sin(tilt) * X - np.cos(tilt) * Z)

            def at(p):                       # worked out on arrival, from how the food hangs in the hand by then
                def aim():
                    q = Rotation.from_quat(self.obs['R']['quat'], scalar_first=True)
                    hang = q.inv().apply(self.food - self.obs['R']['pos'])
                    return box + p - r.apply(np.clip(hang, [.03, -.04, .06], [.10, .04, .13]))
                return aim
            here = self.obs['R']['pos']          # up and back first: straight across, the fingers clip the button panel
            P += [('R', [min(here[0], box[0] - .40), here[1], box[2] + .06], None, PINCH, .5, 0),
                  ('R', at([-.33, -.01, .02]), r, PINCH, .5, 18), ('R', at([-.11, -.01, .0]), r, PINCH, .3, 4),
                  ('R', at([-.10, -.01, -.04]), r, OPEN, .3, 12),
                  ('R', box + [-.42, -.08, .05], r, OPEN, .4, 16)]
        elif kind == 'shut':
            away, tilted = self.reach(box, -.33)
            P += [('R', away, tilted, FLAT, .6, 0)]
            lead = .12 if how == '' else .2
            a0 = self.angle
            for a in [a0, *np.arange(a0 - .15, -.01, -.15), 0]:
                n = np.array([-np.cos(a), np.sin(a), 0])
                off = .10 if a == a0 else .035
                P.append(('L', self.door(.27, off, .20, a), pose(-Z, -n), FLAT, .6 if a == a0 else .4, 0))
            P.append(('L', self.door(.27, .035 - lead, .20, 0), pose(-Z, X), FLAT, .4, 20))
        elif kind == 'press':
            y, z = {'': (0, 0), 'left': (.025, 0), 'right': (-.025, 0), 'low': (0, -.02)}[how]
            near, tilted = self.reach(box + y * Y, -.27, z)
            P += [('R', near, tilted, FLAT, .5, 0), ('R', self.reach(box + y * Y, -.19, z)[0], tilted, FLAT, .3, 30)]
        self.path, self.running = P, name

    def move(self, obs, bet):
        if bet and (self.running is None or bet is not self.bet):
            self.bet = bet
            self.start(bet['id'])
            self.wait = 0
            self.next()
        elif bet:
            if self.running.startswith('pinch') and len(self.path) == 2 and not self.pushed:
                thumb, fingers = self.pads['th'], any(self.pads[f] for f in FINGERS[:3])
                if thumb != fingers:
                    self.pushed = 'th' if thumb else 'fingers'
            arm = self.arms[self.now[0]]
            here = obs[self.now[0]]
            d, a = arm.left()
            if d < .012 and a < .08:
                off = np.linalg.norm(here['pos'] - arm.goal[0])
                if self.wait > 0:
                    self.wait -= 1
                elif self.path and (off < .025 or self.stuck > 25):
                    self.next()
                else:
                    self.stuck += 1
        else:
            self.running = None
        return np.r_[self.arms['R'].tick(), self.arms['L'].tick()]

    def next(self):
        self.now = self.path.pop(0)
        s, p, r, f, speed, self.wait = self.now
        self.stuck = 0
        self.arms[s].to(p() if callable(p) else p, r, f, speed)
