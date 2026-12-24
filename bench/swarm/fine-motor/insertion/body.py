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
        self.trim, self.twist = np.zeros(3), np.zeros(3)
        self.path = deque(maxlen=3)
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
        left one is reported, so a thing held off centre reads up to a fifth narrower or wider than it is."""
        return abs(self.grip - width) < .2 and np.ptp(self.grips) < .03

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
            self.path.append((self.pos, self.rot))      # the arm hangs low and cuts corners by several mm:
            at, facing = self.path[0]                   # lean until it is where it was told to be two ticks ago
            self.trim = np.clip(self.trim + .15 * (at - self.real[0]), -.012, .012)
            self.twist = np.clip(self.twist + .15 * between(self.real[1], facing), -.06, .06)
            self.q = self.solve(self.pos + self.trim, Rot.from_rotvec(self.twist).as_matrix() @ self.rot, self.q)
        else:
            self.trim, self.twist = np.zeros(3), np.zeros(3)
            self.path.clear()
            step = self.solve(*self.goal, np.zeros(6)) - self.q
            self.q = self.q + step / max(1.0, abs(step).max() / (5 * self.speed * .02))
            self.pos, self.rot = self.chain(self.q)
        return np.append(self.q, self.jaw)


class Sight:
    """Smooths a tracked pose. Frames repeat between camera shots, so only new ones count; a jump starts afresh."""

    def __init__(self):
        self.last, self.raw, self.pos, self.n = None, None, None, 0
        self.shift, self.twist, self.sure = np.zeros(3), np.eye(3), False

    def see(self, pose):
        if self.raw is not None and np.array_equal(pose[0], self.raw):
            return
        self.raw = np.array(pose[0])
        p, r = self.raw + self.shift, self.twist @ Rot.from_quat(pose[1], scalar_first=True).as_matrix()
        if self.pos is None or np.linalg.norm(p - self.pos) > .012:
            self.pos, self.rot, self.n = p, r, 0
        self.n += 1
        w = max(.15, 1 / self.n)
        self.pos = self.pos + w * (p - self.pos)
        self.rot = Rot.from_rotvec(w * between(self.rot, r)).as_matrix() @ self.rot
        self.last = p.copy()

    def afresh(self):
        self.n = 0

    def correct(self, pos, rot):
        """The thing is known by touch to be here, so whatever the eye says instead is the eye's own error."""
        self.shift, self.twist = self.shift + pos - self.pos, rot @ self.rot.T @ self.twist
        self.pos, self.rot, self.last, self.sure = pos, rot, pos.copy(), True


THING = {'R': 'peg', 'L': 'socket'}
WIDE = {'R': .353, 'L': .656}           # jaw reading with a 20 mm peg and a 44 mm socket between the pads
GRAB = {'R': .012, 'L': .019}           # pad height for the grasp
REST = {'R': .010, 'L': .022}           # height of each centre when it lies on the table
LINE = np.array([0, .5, .2])            # where the two meet
GAP, DEEP = .15, .090                   # centre to centre: lined up with 30 mm of air; pressed 10 mm past the pin
NUDGES = {'push': (0, 0), 'push-low': (0, -.004), 'push-high': (0, .004), 'push-near': (-.004, 0), 'push-far': (.004, 0)}


class Body:
    """Each hand picks its piece from above, both are brought onto one line in the air, and the peg is pushed in."""

    def reset(self, obs, world):
        self.arms = {s: Arm(s, obs[s]) for s in 'LR'}
        self.eye = {s: Sight() for s in 'LR'}
        self.felt = {s: deque(maxlen=5) for s in 'LR'}
        self.shut, self.bet, self.held = dict.fromkeys('LR', 0), None, dict.fromkeys('LR', False)
        self.aside, self.tries = dict.fromkeys('LR', 0.0), dict.fromkeys('LR', 0)
        self.lost, self.askew = dict.fromkeys('LR', 0), False   # askew: a finger is on top, or on one wall only
        self.grasp = {}                                # where each thing sits in its hand: (offset, attitude)

    def sense(self, obs):
        for s, arm in self.arms.items():
            eye = self.eye[s]
            eye.see(obs['things'][THING[s]])
            arm.feel(obs[s])
            self.shut[s] = self.shut[s] + 1 if arm.jaw < .5 else 0
            grips = arm.wraps(WIDE[s])
            if obs['touch']:
                self.felt[s].append((obs['touch'][s + 'left'], obs['touch'][s + 'right']))
                grips = np.max(self.felt[s], 0).min() > .2      # contact flickers, so a pad counts for five ticks
            sure = self.shut[s] > 6 and arm.beside(eye.last) < .08 and grips
            self.lost[s] = 0 if sure else self.lost[s] + 1     # a grip shakes: wait ten ticks before calling it lost
            self.held[s] = bool(sure or self.held[s] and arm.jaw < .5 and self.lost[s] < 10)
        quiet = min(a.still for a in self.arms.values()) > 8
        for s, eye in self.eye.items():
            if not quiet and s in self.grasp:
                eye.afresh()
        (pp, pr), (sp, sr) = self.where('R', quiet), self.where('L', quiet)
        along, *aside = sr.T @ (pp - sp)
        tilt = np.arccos(min(1, abs(pr[:, 0] @ sr[:, 0])))
        still = quiet and min(e.n for e in self.eye.values()) > 5
        up = min(pp[2], sp[2]) > .1
        return {'subject': 'pair', 'right': self.held['R'], 'left': self.held['L'], 'up': bool(up),
                'askew': self.askew, 'sure': self.eye['L'].sure and self.eye['R'].sure,
                'lined': bool(still and up and np.hypot(*aside) < .003 and tilt < .04 and abs(along) < .16),
                'in': bool(up and abs(along) < .11 and np.hypot(*aside) < .012 and still)}

    def where(self, s, quiet):
        """Pose of the thing. Once its place in the hand was felt, the hand knows it better than the eyes do,
        until they say it slipped by more than their noise."""
        eye, (p, r) = self.eye[s], self.arms[s].real
        if not self.held[s]:
            self.grasp.pop(s, None)
        if s not in self.grasp:
            return eye.pos, eye.rot
        at, facing = p + r @ self.grasp[s][0], r @ self.grasp[s][1]
        if quiet and eye.n > 5 and (np.linalg.norm(eye.pos - at) > .012 or np.linalg.norm(between(eye.rot, facing)) > .12):
            self.grasp[s] = r.T @ (eye.pos - p), r.T @ eye.rot
            return eye.pos, eye.rot
        return at, facing

    def propose(self, s):
        both = {'left': True, 'right': True}
        if not (s['left'] and s['right']):
            return {f'pick-{n}': {'act': {'do': 'pick', 'tilt': t}, 'expect': both, 'within': 110, 'want': w}
                    for n, t, w in (('steep', 1.25, 1), ('slant', 1.0, .9))}
        if s['in']:
            return None
        if s['lined']:
            return {k: {'act': {'do': 'push', 'by': v}, 'expect': {'in': True}, 'within': 70, 'want': 1 if k == 'push' else .7}
                    for k, v in NUDGES.items()}
        if not s['sure'] and not s['up']:
            return {'feel': {'act': {'do': 'feel'}, 'expect': {'sure': True}, 'within': 40, 'until': {'askew': True}}}
        return {'line-up': {'act': {'do': 'line'}, 'expect': {'lined': True} | both, 'within': 160}}

    def pick(self, s, act, obs):
        arm, eye, base = self.arms[s], self.eye[s], np.pi * (s == 'R')
        if self.held[s] and self.stage[s] != 1:
            return
        if self.stage[s] == 0:
            yaw = np.arctan(eye.rot[1, 0] / (eye.rot[0, 0] or 1e-9))
            rot = hand(base + yaw, act['tilt'])
            at = np.array([*eye.pos[:2], GRAB[s]])
            at = at + self.aside[s] * rot[:, 1]
            arm.goal, arm.jaw, arm.speed, arm.straight = (at - .07 * rot[:, 0], rot), 1, .7, False
            if eye.n > 3 and arm.there(.02, .15):
                self.plan[s], self.stage[s] = (at, rot), 1
        elif self.stage[s] == 1:
            arm.goal, arm.speed, arm.straight = self.plan[s], .4, True
            if arm.there():
                arm.jaw, self.stage[s] = 0, 2
            elif arm.still > 6:
                self.grope(s, obs)
        elif self.shut[s] > 10 and arm.grip < .13:
            self.grope(s, obs)

    def grope(self, s, obs):
        """The descent was blocked or the jaws shut on nothing, so the thing is off to one side. The pad that landed on
        it says which. Without pads, try both sides, wider each time."""
        self.tries[s] += 1
        felt = np.max(self.felt[s], 0) if obs['touch'] else np.zeros(2)
        if abs(felt[0] - felt[1]) > .2:
            self.aside[s] += .012 * np.sign(felt[0] - felt[1])
        else:
            self.aside[s] = (0, .013, -.013, .026, -.026)[self.tries[s] % 5]
        self.stage[s] = 0

    def feel(self, s):
        """Closed jaws centre a thing between them and square it up, and the table fixes its height and tilt. That is
        better than the eyes on every axis but the one along the jaws, so use it to find the eyes' bias."""
        (p, r), eye = self.arms[s].real, self.eye[s]
        level = r[:, 1] * [1, 1, 0]
        level /= np.linalg.norm(level)
        ahead = np.cross(level, [0, 0, 1])
        ahead = ahead * np.sign(ahead @ eye.rot[:, 0])
        rot = np.column_stack([ahead, np.cross([0, 0, 1], ahead), [0, 0, 1]])
        roll = np.arctan2(eye.rot[2, 1], eye.rot[2, 2])        # it may lie on another face
        rot = rot @ turn((1, 0, 0), np.round(roll / (np.pi / 2)) * np.pi / 2)
        spot = eye.pos + ((p - eye.pos) @ level) * level
        eye.correct(np.array([*spot[:2], REST[s]]), rot)
        self.grasp[s] = r.T @ (eye.pos - p), r.T @ eye.rot
        self.aside[s] = 0.0                            # now part of the correction

    def place(self, s, spot, turned):
        """Move the hand so that the thing in it ends up at this pose."""
        self.arms[s].goal = spot - turned @ self.grasp[s][1].T @ self.grasp[s][0], turned @ self.grasp[s][1].T

    def move(self, obs, bet):
        if bet is not self.bet:
            self.bet, self.stage, self.plan, self.askew = bet, dict.fromkeys('LR', 0), {}, False
        act = (bet or {'act': {'do': 'rest'}})['act']
        if act['do'] == 'pick':
            for s in 'LR':
                self.pick(s, act, obs)
        elif act['do'] == 'feel':
            if self.stage['L'] == 0:                   # look again, once the picture shows the closed jaws
                self.stage['L'], self.wait = 1, 5
            self.wait -= 1
            for s, eye in self.eye.items():
                if self.wait >= 0:
                    eye.afresh()
                elif eye.n > 4 and not eye.sure:
                    lean = self.arms[s].grip - WIDE[s]
                    if abs(lean) > .07:                # a clean grasp centres itself within ten ticks
                        self.aside[s] += .012 * np.sign(lean)
                        self.arms[s].jaw, self.askew = 1, True
                    else:
                        self.feel(s)
        elif act['do'] == 'line':
            for s, side in (('L', -1), ('R', 1)):
                arm, eye = self.arms[s], self.eye[s]
                if s not in self.grasp:                # picked up again after the eyes were corrected
                    p, r = arm.real
                    self.grasp[s] = r.T @ (eye.pos - p), r.T @ eye.rot
                arm.speed, arm.straight = .35, True
                self.place(s, LINE + [side * GAP / 2, 0, 0], np.eye(3) if eye.rot[0, 0] > 0 else hand(np.pi, 0))
        elif act['do'] == 'push' and self.stage['L'] == 0:
            self.stage['L'] = 1
            arm = self.arms['R']
            arm.speed, arm.straight = .08, True
            arm.goal = arm.goal[0] + [DEEP - GAP, *act['by']], arm.goal[1]
        return np.concatenate([self.arms['L'].command(), self.arms['R'].command()])
