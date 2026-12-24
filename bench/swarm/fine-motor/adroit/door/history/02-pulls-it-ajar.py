"""Adroit door: get the fingers over and behind the lever, turn it, pull, then sweep the door open from the inside."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hand import Hand, rot  # noqa: E402

ARM = ['ARTz', 'ARRx', 'ARRy', 'ARRz']
KP, KD = np.array([1100, 420, 420, 700.]), np.array([90, 8, 8, 0.])
LIFT = np.array([0, -20, 0, 0.])
Y = np.array([0, 1., 0])
HINGE = np.array([.31, .15, 0])      # from the lever's middle point, door shut, to the door's hinge (x, y)
LEVER = np.array([.15, 0, 0])        # from the latch axle to the S_handle point


P = dict(grip=.085, lead=1.3, roll=.33, turned=1.05, pull=.4, up=.02)


class Body:
    def reset(self, obs, world):
        self.hand = Hand('door')
        self.goal = np.zeros(28)
        self.home = None
        self.t = 0

    def read(self, obs):
        r = obs['raw']
        h = self.hand
        q = np.r_[0, r[:27]]
        f = h.fk(q, 3)                              # the slide is the one joint not reported: the palm position gives it
        q[0] = r[29:32][1] - f['S_grasp'][1]
        self.q, self.latch, self.door, self.handle = q, float(r[27]), float(r[28]), r[32:35].copy()
        self.f = h.fk(q, 3)
        self.touch = obs['touch']
        if self.home is None:
            self.home = self.handle.copy()
            self.axle = self.home - LEVER

    def sense(self, obs):
        self.read(obs)
        self.t = obs['t']
        hook = self.hook(self.f)
        lever = self.point(self.latch, self.door)
        return {'subject': 'hand', 'over': bool(np.linalg.norm((hook - self.above())) < .035),
                'round': bool(np.linalg.norm(hook - lever) < .05), 'turned': self.latch > P['turned'],
                'ajar': self.door > .12, 'half': self.door > .6, 'open': self.door > 1.4}

    def propose(self, s):
        if s['open']:
            return {'stay': {'act': 'stay', 'expect': {'late': True}, 'within': 500}}
        if s['half']:
            return {'sweep': {'act': 'sweep', 'expect': {'open': True}, 'within': 60}}
        if s['ajar']:
            return {'pull on': {'act': 'pull', 'expect': {'half': True}, 'within': 50, 'want': .9},
                    'sweep early': {'act': 'sweep', 'expect': {'half': True}, 'within': 50, 'want': .7}}
        if s['turned']:
            return {'pull': {'act': 'pull', 'expect': {'ajar': True}, 'within': 40}}
        if s['round']:
            return {'turn': {'act': 'turn', 'expect': {'turned': True}, 'within': 45}}
        if s['over']:
            return {'drop': {'act': 'drop', 'expect': {'round': True}, 'within': 25}}
        return {'reach': {'act': 'reach', 'expect': {'over': True}, 'within': 60}}

    # where things are
    def point(self, latch, door):
        """A point 12 cm along the lever, for a given latch and door angle."""
        p = self.axle + rot(Y, latch) @ np.array([P['grip'], 0, 0])
        pivot = np.r_[self.home[:2] + HINGE[:2], p[2]]
        return pivot + rot([0, 0, 1], door) @ (p - pivot)

    def above(self):
        return self.point(0, 0) + [0, 0, .07]

    def hook(self, f):
        """The hollow under the first finger joints, where the lever should sit."""
        p, R = f['palm']
        return p + R @ np.array([0, -.035, .085])

    def aim(self, where, roll):
        """Arm joints that put the hollow at a place with a given roll."""
        q = self.goal.copy()
        q[3] = roll
        return self.hand.reach(q, [(self.hook, where, 1.)], ARM[:3], steps=4, upto=3)[:4]

    def fingers(self, a, b, c, thumb):
        for f in ('FF', 'MF', 'RF', 'LF'):
            for j, v in zip((2, 1, 0), (a, b, c)):
                self.goal[self.hand.at[f'{f}J{j}']] = v
        for j, v in zip((4, 3, 2, 1, 0), thumb):
            self.goal[self.hand.at[f'THJ{j}']] = v

    def move(self, obs, bet):
        act = bet['act'] if bet else 'pull'
        out, flat = (0, 0, 0, 0, 0), (0, 0, 0, 0, 0)
        if act == 'reach':
            self.fingers(.6, .2, .1, out)
            self.goal[:4] = self.aim(self.above(), 0)
        elif act == 'drop':
            self.fingers(1.3, 1.0, .6, out)
            self.goal[:4] = self.aim(self.point(0, 0), 0)
        elif act == 'turn':
            self.fingers(1.5, 1.5, 1.0, out)
            a = self.latch
            tip = rot(Y, a) @ np.array([P['up'], 0, -P['lead'] * .1])      # press square to the lever
            self.goal[:4] = self.aim(self.point(a, 0) + tip, a + P['roll'])
        elif act == 'pull':
            self.fingers(1.5, 1.5, 1.0, out)
            d = min(1.5, self.door + P['pull'])
            self.goal[:4] = self.aim(self.point(1.4, d), 1.2)
        elif act in ('sweep', 'stay'):
            self.fingers(1.0, .6, .3, out)
            d = min(1.57, self.door + .5)
            self.goal[:4] = self.aim(self.point(1.4, d), 1.2)
        return self.hand.drive(self.q, self.goal, KP, KD, LIFT)

    def note(self):
        return f'latch {self.latch:.2f} door {self.door:.2f} hook {(self.hook(self.f) - self.point(self.latch, self.door)).round(3)}'

    def gauge(self):
        return self.door + .3 * min(self.latch, 1.8)
