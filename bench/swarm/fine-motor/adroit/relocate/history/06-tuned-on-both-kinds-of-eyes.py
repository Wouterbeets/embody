"""Adroit relocate: come down over the ball, close the hand, carry it to the target and keep it there."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hand import Hand  # noqa: E402

ARM = ['ARTx', 'ARTy', 'ARTz', 'ARRx', 'ARRy', 'ARRz']
KP, KD = np.array([1100, 1100, 1100, 420, 420, 700.]), np.array([90, 90, 90, 8, 8, 0.])
LIFT = np.array([0, 55, 0, -20, 0, 0.])
P = dict(px=0.006793, py=-0.04716, pz=0.09918, high=0.05204, low=-0.00333, yaw=0.001517, roll=0.005433, rise=0.1229, a=1.156, b=1.138, c=0.8983, th4=0.6236, th3=1.065, th1=0.1125, th0=-0.6151, o3=0.0034, close=12.28, lead=0.9568, pace=0.1354, trust=0.09377, clear=0.05319, hoist=0.1134, sure=5.09, lost=0.05642, spread=0.004191)


class Body:
    def reset(self, obs, world):
        self.hand = Hand('relocate')
        self.goal = np.zeros(30)
        self.pressed = 0
        self.act, self.shut, self.off, self.past = None, 0, np.zeros(3), []

    def read(self, obs):
        r = obs['raw']
        self.q = r[:30].copy()
        self.f = self.hand.fk(self.q)
        palm = self.f['S_grasp']
        self.ball, self.target = palm - r[30:33], palm - r[33:36]
        self.touch = obs['touch']

    def cup(self, f):
        """The hollow of the hand, where the ball should sit."""
        p, R = f['palm']
        return p + R @ np.array([P['px'], P['py'], P['pz']])

    def sense(self, obs):
        self.read(obs)
        gap = self.ball - self.cup(self.f)
        self.past = [self.cup(self.f)] + self.past[:14]
        late = [self.ball - c for c in self.past]            # the picture may be up to 14 ticks old: so was the hand
        then = min(late, key=np.linalg.norm)
        self.off += P['trust'] * (np.clip(then, -.03, .03) - self.off)     # where the ball sits in the hand, slowly: eyes lag
        return {'subject': 'hand', 'over': bool(np.hypot(*gap[:2]) < .02 and gap[2] < 0),
                'in': bool(np.linalg.norm(gap) < .025), 'shut': self.firm(), 'up': bool(self.ball[2] > P['clear']), 'held': bool(np.linalg.norm(then) < P['lost']),
                'there': bool(np.linalg.norm(self.ball - self.target) < .05), 'end': False}

    def firm(self):
        """Is the grip closed? With touch: thumb and two fingers have pressed for a few ticks. Without: count the ticks."""
        if self.touch is None:
            return self.shut >= P['close']
        press = self.touch['th'] + self.touch['palm'] > .3 and sum(self.touch[k] > .3 for k in ('ff', 'mf', 'rf', 'lf')) >= 2
        self.pressed = min(self.pressed + 1, P['sure'] + 8) if press else max(0, self.pressed - 1)
        return self.shut >= P['close'] and (self.pressed >= P['sure'] or self.shut >= 2 * P['close'])

    def propose(self, s):
        gone = {'held': False}
        if s['held'] and s['shut']:
            if s['there']:
                return {'hold': {'act': 'carry', 'expect': {'there': False}, 'within': 500, 'void': gone}}
            if s['up']:
                return {'carry': {'act': 'carry', 'expect': {'there': True, 'held': True}, 'within': 70, 'until': gone}}
            return {'lift': {'act': 'lift', 'expect': {'up': True, 'held': True}, 'within': 25, 'until': gone}}
        if s['in']:
            return {'close': {'act': 'close', 'expect': {'shut': True, 'held': True}, 'within': 40, 'until': gone}}
        if s['over']:
            return {'down': {'act': 'down', 'expect': {'in': True}, 'within': 40}}
        return {'reach': {'act': 'reach', 'expect': {'over': True}, 'within': 50}}

    def place(self, where, rise=0.):
        q = self.goal.copy()
        q[1], q[4], q[5] = rise, P['yaw'], P['roll']
        self.goal[:6] = self.hand.reach(q, [(self.cup, where, 1.)], ['ARTx', 'ARTz', 'ARRx'], steps=4, upto=3)[:6]

    def fingers(self, shut):
        g = self.goal
        for f in ('FF', 'MF', 'RF', 'LF'):
            for j, v in zip((2, 1, 0), (P['a'], P['b'], P['c'])):
                g[self.hand.at[f'{f}J{j}']] = v if shut else P['o3']
        for f, k in (('FF', 1), ('MF', .3), ('RF', -.3), ('LF', -1)):
            g[self.hand.at[f'{f}J3']] = k * P['spread']
        for j, v in ((4, P['th4']), (3, P['th3']), (1, P['th1']), (0, P['th0'])):
            g[self.hand.at[f'THJ{j}']] = v if shut else (v if j == 4 else 0)

    def move(self, obs, bet):
        act = self.act = bet['act'] if bet else 'reach'
        self.fingers(act in ('close', 'lift', 'carry'))
        self.shut = self.shut + 1 if act in ('close', 'lift', 'carry') else 0
        if act == 'reach':
            self.place(self.ball + [0, 0, P['high']])
        elif act in ('down', 'close'):
            self.spot = self.ball.copy()
            self.place(self.ball + [0, 0, P['low']])
        else:
            here = self.cup(self.f)
            to = self.target if act == 'carry' else np.r_[self.spot[:2], P['hoist']]      # first straight up
            step = to - P['lead'] * self.off - here
            step *= min(1, P['pace'] / (np.linalg.norm(step) + 1e-9))      # never more than this far ahead of the hand
            self.place(here + step, P['rise'])
        return self.hand.drive(self.q, self.goal, KP, KD, LIFT)

    def gauge(self):
        return 1 - min(1, np.linalg.norm(self.ball - self.target))

    def note(self):
        return f'ball {self.ball.round(3)} cup {self.cup(self.f).round(3)} target {self.target.round(2)}'
