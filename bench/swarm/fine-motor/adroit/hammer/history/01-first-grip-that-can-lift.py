"""Adroit hammer: pick the hammer up by the handle, bring the head beside the nail, swing it in, swing again if needed."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hand import Hand, rot  # noqa: E402

ARM = ['ARRx', 'ARRy', 'WRJ1', 'WRJ0']
KP, KD = np.array([420, 420.]), np.array([8, 8.])
LIFT = np.array([-20, 0.])
INTO = np.array([.93, .36, 0])       # the way the nail goes in
TIP = np.array([-.24, 0, -.04])      # middle of the striking face, in the hammer's own frame
P = dict(px=0., py=-.036, pz=.1, y1=0., u1=0., w1=0., sink=.0, high=.01, ia=1.0, ib=1.2, ic=.8, la=1.5, lb=1.5, lc=1.0, th4=.6, th3=1.1, th1=.1, th0=-.6, close=14, back=.09, aside=-.01, thru=.12, near=.04, pace=.2, zoff=0.)


class Body:
    def reset(self, obs, world):
        self.hand = Hand('hammer')
        self.goal = np.zeros(26)
        self.act, self.shut, self.off, self.past = None, 0, None, []

    def read(self, obs):
        r = obs['raw']
        self.q = r[:26].copy()
        self.f = self.hand.fk(self.q)
        self.depth, self.at, self.nail = float(r[26]), r[36:39].copy(), r[42:45].copy()
        e = r[39:42]
        self.R = rot([1, 0, 0], e[0]) @ rot([0, 1, 0], e[1]) @ rot([0, 0, 1], e[2])
        self.tip = self.at + self.R @ TIP
        self.touch = obs['touch']

    def cup(self, f):
        p, R = f['palm']
        return p + R @ np.array([P['px'], P['py'], P['pz']])

    def sense(self, obs):
        self.read(obs)
        gap = self.at - self.cup(self.f)
        p, R = self.f['palm']
        self.tool = R.T @ (self.tip - p)                 # where the striking face is, seen from the palm
        self.start = self.nail - P['back'] * INTO + [0, P['aside'], P['zoff']]
        return {'subject': 'hand', 'on': bool(abs(gap[2] + P['sink'] + P['high']) < .012), 'held': bool(np.linalg.norm(gap) < .05),
                'shut': self.shut >= P['close'], 'up': bool(self.at[2] > .06),
                'beside': bool(np.linalg.norm(self.tip - self.start) < P['near']), 'home': self.depth > .087}

    def propose(self, s):
        if s['home']:
            return {'done': {'act': 'swing', 'expect': {'home': False}, 'within': 500}}
        if s['shut'] and s['held']:
            if s['beside']:
                return {'swing': {'act': 'swing', 'expect': {'home': True}, 'within': 30}}
            return {'raise': {'act': 'raise', 'expect': {'beside': True}, 'within': 45}}
        if s['on']:
            return {'close': {'act': 'close', 'expect': {'shut': True, 'held': True}, 'within': 25}}
        return {'down': {'act': 'down', 'expect': {'on': True}, 'within': 40}}

    def fingers(self, shut):
        g = self.goal
        for k, f in enumerate(('FF', 'MF', 'RF', 'LF')):
            for j, n in zip((2, 1, 0), 'abc'):
                g[self.hand.at[f'{f}J{j}']] = shut * (P['i' + n] + (P['l' + n] - P['i' + n]) * k / 3)
        for j in (4, 3, 1, 0):
            g[self.hand.at[f'THJ{j}']] = P[f'th{j}'] if shut or j == 4 else 0

    def move(self, obs, bet):
        act = self.act = bet['act'] if bet else 'raise'
        self.fingers(act != 'down')
        self.shut = self.shut + 1 if act != 'down' else 0
        g = self.goal
        if act in ('down', 'close'):
            g[1], g[2], g[3] = P['y1'], P['u1'], P['w1']
            z = np.array([0, 0, 1.])
            up = P['sink'] + (P['high'] if act == 'down' else 0)
            g[:] = self.hand.reach(g, [(lambda f: z * self.cup(f), z * (self.at[2] + up), 1.)], ['ARRx'], steps=3, upto=3)
        else:
            face = lambda f: f['palm'][0] + f['palm'][1] @ self.tool
            to = self.start if act == 'raise' else self.nail + INTO * P['thru'] + [0, P['aside'], P['zoff']]
            here = face(self.f)
            step = to - here
            step *= min(1, P['pace'] / (np.linalg.norm(step) + 1e-9))
            g[:] = self.hand.reach(g, [(face, here + step, 1.)], ARM, steps=5, upto=3, damp=1e-4)
        return self.hand.drive(self.q, g, KP, KD, LIFT)

    def gauge(self):
        return 10 * self.depth + 3 * min(.15, self.at[2]) - min(.4, np.linalg.norm(self.tip - self.nail))

    def note(self):
        return f'hammer {self.at.round(3)} tip {self.tip.round(3)} nail {self.nail.round(3)} depth {self.depth:.3f} cup {self.cup(self.f).round(3)}'
