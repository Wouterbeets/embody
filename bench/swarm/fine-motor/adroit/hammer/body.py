"""Adroit hammer: pick the hammer up by the handle, bring the head beside the nail, swing it in, swing again if needed."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hand import Glance, Hand, rot  # noqa: E402

ARM = ['ARRx', 'ARRy', 'WRJ1', 'WRJ0']
KP, KD = np.array([420, 420.]), np.array([8, 8.])
LIFT = np.array([-20, 0.])
INTO = np.array([.93, .36, 0])       # the way the nail goes in
TIP = np.array([-.24, 0, -.04])      # middle of the striking face, in the hammer's own frame
P = dict(px=-0.002237, py=-0.03131, pz=0.07872, y1=-0.003593, u1=0.001937, w1=0.3544, sink=0.01052, high=0.02787, ia=1.21, ib=0.9736, ic=0.7447, la=1.127, lb=1.611, lc=1.201, th4=0.2663, th3=1.166, th1=-0.07331, th0=-0.02443, close=18.1, back=0.08851, aside=-0.02514, thru=0.1154, near=0.04079, pace=0.1321, zoff=0.01378, trust=0.473, again=.08, sure=5, whip=0.2071, calm=12.09)


class Body:
    def reset(self, obs, world):
        self.hand = Hand('hammer')
        self.goal = np.zeros(26)
        self.loose = 0
        self.act, self.shut, self.past, self.tool, self.eyes = None, 0, [], None, Glance()

    def read(self, obs):
        r = obs['raw']
        self.q = r[:26].copy()
        self.f = self.hand.fk(self.q)
        self.depth, self.at, self.nail = float(r[26]), r[36:39].copy(), r[42:45].copy()
        e = r[39:42]
        self.R = rot([1, 0, 0], e[0]) @ rot([0, 1, 0], e[1]) @ rot([0, 0, 1], e[2])
        self.tip = self.at + self.R @ TIP
        self.touch = obs['touch']
        old = self.eyes.age(r[36:39])
        self.past = [self.f['palm'] + (self.cup(self.f),)] + self.past[:20]
        p, R, self.cup_then = self.past[min(old, len(self.past) - 1)]          # the hand as it was in this picture
        tool = R.T @ (self.tip - p)                                            # the striking face, seen from the palm
        if self.shut > P['close'] and old:
            if self.eyes.fresh:
                self.tool = self.tool + P['trust'] * (tool - self.tool)        # it sits still in a firm grip: average
        else:
            self.tool = tool
        self.face = self.f['palm'][0] + self.f['palm'][1] @ self.tool          # and where that puts it now

    def cup(self, f):
        p, R = f['palm']
        return p + R @ np.array([P['px'], P['py'], P['pz']])

    def sense(self, obs):
        self.read(obs)
        gap = self.at - self.cup_then
        back = P['back'] + (P['again'] if self.depth > .04 else 0)      # a nail that stopped halfway gets a longer swing
        self.start = self.nail - back * INTO + [0, P['aside'], P['zoff']]
        return {'subject': 'hand', 'on': bool(abs(self.at[2] - self.cup(self.f)[2] + P['sink'] + P['high']) < .015), 'held': bool(np.linalg.norm(gap) < .05 and not self.limp()),
                'shut': self.shut >= P['close'], 'up': bool(self.at[2] > .06),
                'beside': bool(self.shut > P['close'] + P['calm'] and np.linalg.norm(self.face - self.start) < P['near']), 'home': self.depth > .084}

    def limp(self):
        """With touch: nothing has pressed on fingers or palm for a while, so the hammer is gone whatever the eyes say.
        Waiting for a firm press before lifting was tried and is worse: a long squeeze pushes the handle out."""
        if self.touch is None or self.shut < P['close']:
            self.loose = 0
        else:
            self.loose = 0 if sum(self.touch.values()) > .3 else self.loose + 1
        return self.loose >= 2 * P['sure']

    def propose(self, s):
        if s['home']:
            return {'rest': {'act': 'rest', 'expect': {'home': False}, 'within': 500}}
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
        elif act != 'rest':
            face = lambda f: f['palm'][0] + f['palm'][1] @ self.tool
            to = self.start if act == 'raise' else self.nail + INTO * P['thru'] + [0, P['aside'], P['zoff']]
            here = face(self.f)
            step = to - here
            step *= min(1, P['pace' if act == 'raise' else 'whip'] / (np.linalg.norm(step) + 1e-9))
            g[:] = self.hand.reach(g, [(face, here + step, 1.)], ARM, steps=5, upto=3, damp=1e-4)
        return self.hand.drive(self.q, g, KP, KD, LIFT)

    def gauge(self):
        return 10 * self.depth + 3 * min(.15, self.at[2]) - min(.4, np.linalg.norm(self.tip - self.nail))

    def note(self):
        return f'hammer {self.at.round(3)} tip {self.tip.round(3)} nail {self.nail.round(3)} depth {self.depth:.3f} cup {self.cup(self.f).round(3)}'
