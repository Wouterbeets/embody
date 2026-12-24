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
EDGE = .56                           # from the hinge to the free edge of the door
LEVER = np.array([.15, 0, 0])        # from the latch axle to the S_handle point


P = dict(grip=0.09365, lead=2.187, roll=0.351, turned=1.254, pull=0.3254, up=0.029, hang=1.292, tilt=1.416, half=0.7261, out=0.1026, wide=0.1311, deep=0.2859, push=0.8431, flat=0.4276, under=0.02396, side=0.0111, veto=0.359)


class Body:
    def reset(self, obs, world):
        self.hand = Hand('door')
        self.goal = np.zeros(28)
        self.home, self.loose = None, False
        self.t, self.act, self.felt, self.held = 0, None, [], 0.

    def read(self, obs):
        r = obs['raw']
        h = self.hand
        q = np.r_[0, r[:27]]
        f = h.fk(q, 3)                              # the slide is the one joint not reported: the palm position gives it
        q[0] = r[29:32][1] - f['S_grasp'][1]
        self.q, self.latch, self.door, self.handle = q, float(r[27]), float(r[28]), r[32:35].copy()
        self.f = h.fk(q)
        self.touch = obs['touch']
        if self.home is None:
            self.home = self.handle.copy()
            self.axle = self.home - LEVER
        self.feel_angles()

    def feel_angles(self):
        """While the hand holds the lever, the hand's own joints say where lever and door are, sooner than any camera.
        The eyes keep a veto: if what they show now is far from what was felt when that picture was taken, believe them."""
        seen = self.latch, self.door
        self.felt.append(None)
        if self.act not in ('turn', 'pull'):
            return
        h = self.hook(self.f)
        latch, door = seen
        if self.act == 'turn':
            v = h - self.axle
            r = max(.05, np.hypot(v[0], v[2]))
            latch = np.clip(np.arctan2(-v[2], v[0]) - np.arcsin(min(.9, P['under'] / r)), 0, 1.8)
            self.held = latch
        else:
            latch = max(self.held, P['turned'] - .1)
            pivot = self.home[:2] + HINGE[:2]
            a, b = self.point(latch, 0)[:2] + [P['side'], 0] - pivot, h[:2] - pivot
            door = np.clip(np.arctan2(a[0] * b[1] - a[1] * b[0], a @ b), 0, 1.57)
        self.felt[-1] = latch, door
        then = self.felt[-11] if len(self.felt) > 10 else None
        if then and max(abs(then[0] - seen[0]), abs(then[1] - seen[1])) > P['veto']:
            return
        self.latch, self.door = float(latch), float(door)

    def sense(self, obs):
        self.read(obs)
        self.t = obs['t']
        hook = self.hook(self.f)
        lever = self.point(self.latch, self.door)
        u, n = self.beside(self.f['S_mftip'])
        if self.door > P['half']:
            self.loose = True                       # far enough to walk round the edge
        elif self.door < .3:
            self.loose = False
        curl = np.mean([self.q[self.hand.at[f'{k}J{j}']] for k in ('FF', 'MF', 'RF', 'LF') for j in (0, 1, 2)])
        free = bool(curl < P['flat'])              # straight fingers slide off the lever
        back = bool(max(self.f[k][1] for k in ('S_fftip', 'S_mftip', 'S_rftip', 'S_lftip')) < lever[1] - .02)
        return {'subject': 'hand', 'over': bool(np.linalg.norm((hook - self.above())) < .035),
                'round': bool(np.linalg.norm(hook - lever) < .05), 'turned': self.latch > P['turned'],
                'ajar': self.door > .12, 'half': self.door > P['half'], 'loose': self.loose, 'free': free, 'back': back, 'clear': u > EDGE + .03, 'inside': u < EDGE + .03 and n > .04, 'open': self.door > 1.4}

    def propose(self, s):
        if s['open']:
            return {'stay': {'act': 'stay', 'expect': {'late': True}, 'within': 500}}
        if s['loose']:
            if s['inside']:
                return {'push': {'act': 'push', 'expect': {'open': True}, 'within': 50}}
            if s['clear']:
                return {'go in': {'act': 'go in', 'expect': {'inside': True}, 'within': 30}}
            if s['back']:
                return {'go round': {'act': 'go round', 'expect': {'clear': True}, 'within': 25}}
            if s['free']:
                return {'back off': {'act': 'back off', 'expect': {'back': True}, 'within': 25}}
            return {'let go': {'act': 'let go', 'expect': {'free': True}, 'within': 20}}
        if s['ajar']:
            return {'pull on': {'act': 'pull', 'expect': {'half': True}, 'within': 50, 'want': .9}}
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

    def beside(self, p):
        """How far a point is from the hinge along the door, and how far it is on the inner side of it."""
        v = p[:2] - self.home[:2] - HINGE[:2]
        c, s = np.cos(self.door), np.sin(self.door)
        return float(-v[0] * c - v[1] * s), float(-v[0] * s + v[1] * c)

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
        act = self.act = bet['act'] if bet else 'pull'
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
            self.goal[:4] = self.aim(self.point(P['hang'], d), P['tilt'])
        elif act == 'let go':
            self.fingers(0, 0, 0, out)
            self.goal[:4] = self.aim(self.point(self.latch, self.door) + [.09, -.02, 0], P['tilt'])
        elif act == 'back off':
            self.fingers(0, 0, 0, out)
            self.goal[:4] = self.aim(self.hook(self.f) + [0, -.15, 0], P['tilt'])
        else:
            self.fingers(0, 0, 0, out)
            d = self.door
            u, n = {'go round': (EDGE + P['out'] + .02, -P['wide']), 'go in': (P['deep'], P['wide'])}.get(act, (P['deep'], .06))
            if act == 'go in' and self.beside(self.f['S_mftip'])[1] < .05:
                u = EDGE + P['out']                                # round the edge first, then in
            if act == 'push':
                d = min(1.7, d + P['push'])
            pivot = self.home[:2] + HINGE[:2]
            along, inside = np.array([-np.cos(d), -np.sin(d)]), np.array([-np.sin(d), np.cos(d)])
            tip = np.r_[pivot + u * along + n * inside, .2]
            self.goal[3] = 0
            q = np.r_[self.goal[:4], np.zeros(24)]
            self.goal[:4] = self.hand.reach(q, [(lambda f: f['palm'][0] + f['palm'][1] @ [-.0, 0, .19], tip, 1.)], ARM[:3], steps=4, upto=3)[:4]
        return self.hand.drive(self.q, self.goal, KP, KD, LIFT)

    def note(self):
        return f'latch {self.latch:.2f} door {self.door:.2f} hook {(self.hook(self.f) - self.point(self.latch, self.door)).round(3)} tip {np.round(self.beside(self.f["S_mftip"]), 2)}'

    def gauge(self):
        return self.door + .3 * min(self.latch, 1.8)
