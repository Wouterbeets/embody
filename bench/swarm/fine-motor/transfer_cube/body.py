from collections import deque

import numpy as np
from scipy.spatial.transform import Rotation as Rot

DOWN = np.pi / 2
TOOL = np.array([0.145, 0, 0])      # finger pads, about 9 mm short of the tips, in the gripper_link frame
BASE = {'L': (np.array([-.469, .5, 0]), 0.0), 'R': (np.array([.469, .5, 0]), np.pi)}
LINKS = ((0, 0, .079), (0, 0, .04805), (.05955, 0, .3), (.2, 0, 0), (.1, 0, 0), (.069744, 0, 0))
AXES = np.array([(0, 0, 1), (0, 1, 0), (0, 1, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0)], float)
LOW = np.array([-3.1, -1.83, -1.74, -3.1, -1.85, -3.1])
HIGH = np.array([3.1, 1.24, 1.59, 3.1, 2.21, 3.1])


def turn(axis, a):
    x, y, z = axis
    c, s = np.cos(a), np.sin(a)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def hand(yaw, pitch, roll=0.0):
    """Gripper attitude: x is the approach, y the closing direction. pitch=DOWN points at the table."""
    return turn((0, 0, 1), yaw) @ turn((0, 1, 0), pitch) @ turn((1, 0, 0), roll)


def between(a, b):
    """Rotation vector in the world that takes a to b."""
    return Rot.from_matrix(b @ a.T).as_rotvec()


class Arm:
    """Pad pose to joint angles in closed form. Big moves go straight in joint space, which cannot flip the wrist;
    fine moves (straight=True) go straight in space and keep the wrist branch they are on."""

    def __init__(self, side, obs):
        self.base, yaw = BASE[side]
        self.turned = turn((0, 0, 1), yaw)
        self.q = np.array(obs['joints'], float)
        self.pos, self.rot = self.chain(self.q)
        self.goal, self.speed, self.jaw, self.straight = (self.pos, self.rot), .5, 1.0, False
        self.trail, self.grips, self.still = deque(maxlen=9), deque(maxlen=3), 0
        self.feel(obs)

    def chain(self, q):
        p, r = self.base, self.turned
        for link, axis, a in zip(LINKS, AXES, q):
            p, r = p + r @ link, r @ turn(axis, a)
        return p + r @ TOOL, r

    def solve(self, pos, rot, near):
        rot = self.turned.T @ rot
        x, y, z = self.turned.T @ (pos - self.base) - rot[:, 0] * (TOOL[0] + LINKS[5][0])
        waist = np.arctan2(y, x)
        r, h = np.hypot(x, y), z - .12705
        a, b, d = np.hypot(.05955, .3), .3, np.hypot(r, h)
        d = np.clip(d, .05, a + b - 1e-4)
        bend = np.pi - np.arccos((a * a + b * b - d * d) / (2 * a * b))      # angle between the two links
        lift = np.arctan2(h, r) + np.arccos(np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1))
        lean = np.arctan2(.05955, .3)
        shoulder = np.pi / 2 - lift - lean
        elbow = bend - (np.pi / 2 - lean)
        w = (turn((0, 0, 1), waist) @ turn((0, 1, 0), shoulder + elbow)).T @ rot
        tip = np.arccos(np.clip(w[0, 0], -1, 1))
        if tip < .02:
            roll, spin = near[3], np.arctan2(w[2, 1], w[1, 1]) - near[3]
        else:
            roll, spin = np.arctan2(w[1, 0], -w[2, 0]), np.arctan2(w[0, 1], w[0, 2])
        best = None
        for k in (0, 1):
            tail = np.array([roll + k * np.pi, (1 - 2 * k) * tip, spin + k * np.pi])
            tail[[0, 2]] = (tail[[0, 2]] + np.pi) % (2 * np.pi) - np.pi
            cost = abs(tail - near[3:]).sum()
            if best is None or cost < best[0]:
                best = cost, tail
        return np.clip(np.r_[waist, shoulder, elbow, best[1]], LOW, HIGH)

    def feel(self, obs):
        self.real = self.chain(obs['joints'])
        self.grip = obs['grip']
        self.still = self.still + 1 if self.trail and np.linalg.norm(self.trail[-1] - self.real[0]) < .0008 else 0
        self.trail.append(self.real[0])
        self.grips.append(self.grip)

    def beside(self, p):
        """Distance to where the pads were at any time in the last nine ticks, because a camera shows the past."""
        return min(np.linalg.norm(p - q) for q in self.trail)

    def wraps(self, width):
        """Told to close, but the jaw has stopped early. The two fingers move apart from each other and only the
        left one is reported, so a thing held off centre reads up to a quarter narrower or wider than it is."""
        return abs(self.grip - width) < .25 and np.ptp(self.grips) < .03

    def off(self):
        return np.linalg.norm(self.real[0] - self.goal[0]), np.linalg.norm(between(self.real[1], self.goal[1]))

    def there(self, d=.006, a=.06):
        e = self.off()
        return bool(e[0] < d and e[1] < a)

    def command(self):
        if self.straight:
            step, spin = self.goal[0] - self.pos, between(self.rot, self.goal[1])
            n = max(1.0, np.linalg.norm(step) / (self.speed * .02), np.linalg.norm(spin) / (6 * self.speed * .02))
            self.pos, self.rot = self.pos + step / n, Rot.from_rotvec(spin / n).as_matrix() @ self.rot
            self.q = self.solve(self.pos, self.rot, self.q)
        else:
            step = self.solve(*self.goal, np.zeros(6)) - self.q
            self.q = self.q + step / max(1.0, abs(step).max() / (5 * self.speed * .02))
            self.pos, self.rot = self.chain(self.q)
        return np.append(self.q, self.jaw)


class Sight:
    """Smooths a tracked pose. Frames repeat between camera shots, so only new ones count; a jump starts afresh."""

    def __init__(self):
        self.last, self.pos, self.n = None, None, 0

    def see(self, pose):
        p, r = np.asarray(pose[0]), Rot.from_quat(pose[1], scalar_first=True).as_matrix()
        if self.last is not None and np.array_equal(p, self.last):
            return
        if self.pos is None or np.linalg.norm(p - self.pos) > .012:
            self.pos, self.rot, self.n = p, r, 0
        self.n += 1
        w = max(.15, 1 / self.n)
        self.pos = self.pos + w * (p - self.pos)
        self.rot = Rot.from_rotvec(w * between(self.rot, r)).as_matrix() @ self.rot
        self.last = p.copy()

    def afresh(self):
        self.n = 0


HALF, WIDE, MEET = .02, .606, np.array([0, .5, .3])


class Body:
    """Right hand picks the cube from above and turns it to face the left hand, which takes it across the free faces."""

    def reset(self, obs, world):
        self.arms = {s: Arm(s, obs[s]) for s in 'LR'}
        self.cube, self.bet, self.shut = Sight(), None, dict.fromkeys('LR', 0)
        self.felt = {s: deque(maxlen=5) for s in 'LR'}
        self.aside, self.tries, self.middle = 0.0, 0, np.zeros(3)
        self.held, self.lost = dict.fromkeys('LR', False), dict.fromkeys('LR', 0)
        self.arms['L'].goal = MEET - [.16, 0, 0], hand(0, 0, DOWN)

    def sense(self, obs):
        self.t = obs['t']
        self.cube.see(obs['things']['box'])
        held = {}
        for s, arm in self.arms.items():
            arm.feel(obs[s])
            self.shut[s] = self.shut[s] + 1 if arm.jaw < .5 else 0
            near = arm.beside(self.cube.last) < .08
            grips = arm.wraps(WIDE)
            if obs['touch']:
                self.felt[s].append((obs['touch'][s + 'left'], obs['touch'][s + 'right']))
                grips = np.max(self.felt[s], 0).min() > .2      # contact flickers, so a pad counts for five ticks
            sure = self.shut[s] > 6 and near and grips
            self.lost[s] = 0 if sure else self.lost[s] + 1     # a grip shakes when the other hand lets go: wait ten ticks
            held[s] = bool(sure or self.held[s] and arm.jaw < .5 and self.lost[s] < 10)
        if held['R'] and not self.held['R']:
            # The jaws centred it and the table sets its height. The eyes are only needed along the pads.
            p, r = self.arms['R'].real
            along = np.cross(r[:, 1], [0, 0, 1])
            along /= np.linalg.norm(along)
            self.middle = r.T @ (((self.cube.pos - p) @ along) * along + [0, 0, HALF - p[2]])
        self.held = held
        return {'subject': 'cube', 'right': held['R'], 'left': held['L'], 'up': bool(self.cube.pos[2] > .06),
                'shown': bool(held['R'] and self.cube.last[2] > .15 and self.arms['R'].there())}

    def propose(self, s):
        if s['left'] and not s['right']:
            return None
        if s['left']:
            return {'let-go': {'act': {'do': 'give'}, 'expect': {'left': True, 'right': False, 'up': True}, 'within': 30}}
        if s['shown']:
            return {f'take{d:+d}': {'act': {'do': 'take', 'deep': d / 1000}, 'expect': {'left': True}, 'within': 80,
                                    'void': {'right': False}, 'want': w} for d, w in ((0, 1), (-6, .9))}
        if s['right']:
            return {'show': {'act': {'do': 'show'}, 'expect': {'shown': True, 'up': True}, 'within': 90, 'void': {'right': False}}}
        return {f'pick-{n}': {'act': {'do': 'pick', 'tilt': t}, 'expect': {'right': True}, 'within': 110, 'want': w}
                for n, t, w in (('steep', 1.35, 1), ('slant', 1.0, .9))}

    def pick(self, act, obs):
        arm = self.arms['R']
        if self.stage == 0:
            yaw = np.arctan2(self.cube.rot[1, 0], self.cube.rot[0, 0])
            yaw = (yaw + np.pi / 4) % (np.pi / 2) - np.pi / 4
            rot = hand(np.pi + yaw, act['tilt'])
            at = np.array([*self.cube.pos[:2], HALF - .002])
            at = at + self.aside * rot[:, 1]
            high = arm.off()[0] < .02 and self.cube.n > 3
            arm.goal, arm.jaw, arm.speed, arm.straight = (at - .07 * rot[:, 0], rot), 1, .7, False
            if high and arm.there(.02, .15):
                self.plan, self.stage = (at, rot), 1
        elif self.stage == 1:
            arm.goal, arm.speed, arm.straight = self.plan, .4, True
            if arm.there():
                arm.jaw, self.stage = 0, 2
            elif arm.still > 6:
                self.grope(obs)
        elif self.shut['R'] > 10 and arm.grip < .13:
            self.grope(obs)

    def grope(self, obs):
        """The descent was blocked or the jaws shut on nothing, so the thing is off to one side. The pad that landed on
        it says which. Without pads, try both sides, wider each time."""
        self.tries += 1
        felt = np.max(self.felt['R'], 0) if obs['touch'] else np.zeros(2)
        if abs(felt[0] - felt[1]) > .2:
            self.aside += .012 * np.sign(felt[0] - felt[1])
        else:
            self.aside = (0, .013, -.013, .026, -.026)[self.tries % 5]
        self.stage = 0

    def move(self, obs, bet):
        if bet is not self.bet:
            self.bet, self.stage = bet, 0
        act, right, left = (bet or {'act': {'do': 'rest'}})['act'], self.arms['R'], self.arms['L']
        if act['do'] == 'pick':
            left.straight = False
            left.goal, left.jaw = (MEET - [.16, 0, 0], hand(0, 0, DOWN)), 1
            self.pick(act, obs)
        elif act['do'] == 'show':
            right.goal, right.speed, right.straight = (MEET, hand(np.pi, 0)), .5, False
        elif act['do'] == 'take':
            spot = right.real[0] + right.real[1] @ self.middle
            if self.stage == 0:
                left.straight = False
                left.goal, left.jaw = (np.r_[-.16, spot[1:]], hand(0, 0, DOWN)), 1
                if left.there() and right.still > 3:
                    self.stage, self.plan = 1, spot + [act['deep'], 0, 0]
            else:
                left.goal, left.speed, left.straight = (self.plan, hand(0, 0, DOWN)), .4, True
                if left.there():
                    left.jaw = 0
        elif act['do'] == 'give':
            right.jaw = 1
            if right.grip > .85:
                right.goal = right.pos + [.1, 0, 0], right.rot
                self.stage = 1
        return np.concatenate([left.command(), right.command()])
