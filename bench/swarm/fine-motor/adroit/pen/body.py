"""Adroit pen: watch the pen on every beat and let a practised reflex correct the fingers; bet that the pen arrives and that it stays.

The reflex is a small network that train.py taught by trial and error, with shifted starts, noisy motors and late pictures.
The first body played remembered postures back and only looked at the goal. This one looks at the pen.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reflex import BEAT, SMOOTH, features, forward  # noqa: E402

P = dict(past=.6, patience=60)


class Body:
    def reset(self, obs, world):
        z = np.load(HERE / 'reflex.npz')
        self.net = [z[f'w{i}'] for i in range(len(z.files) - 3)]
        self.mean, self.std = z['mean'], z['std']
        self.last, self.t, self.late, self.tries = z['rest'].astype(float), 0, False, 0
        r = obs['raw']
        self.first = r[24:27].copy()
        self.q, self.pen = [r[None, :24].copy()] * 5, [self.see(r)] * 5

    def see(self, r):
        return np.r_[r[24:27], r[33:36] / np.linalg.norm(r[33:36])][None]

    def sense(self, obs):
        r, t = obs['raw'], obs['t']
        if t == 1:                                              # a picture that does not change in a hundredth of a second is a camera's
            self.late = bool((r[24:27] == self.first).all())
        self.t = t
        self.goal = r[36:39] / np.linalg.norm(r[36:39])
        pen = self.see(r)
        if t and t % BEAT == 0:
            self.q, self.pen = [r[None, :24].copy(), *self.q[:4]], [pen, *self.pen[:4]]
        return {'subject': 'pen', 'right': bool(pen[0, 3:] @ self.goal > .955 and np.linalg.norm(r[39:42]) < .072), 'fell': bool(r[26] < .14)}

    def propose(self, s):
        dropped = {'fell': True}
        if s['fell']:
            return None                                         # nothing in the hand, nothing to bet on
        if s['right']:
            return {'stays': {'act': 0., 'expect': {'right': False}, 'within': 500, 'until': dropped}}
        self.tries += 1
        aim = 0. if self.tries % 2 else P['past']               # a miss: aim past the goal by a part of what is still wrong
        return {f'turn it {self.tries}': {'act': aim, 'expect': {'right': True}, 'within': P['patience'], 'until': dropped}}

    def move(self, obs, bet):
        if self.t % BEAT == 0:
            aim = self.goal + (bet['act'] if bet else 0.) * (self.goal - self.pen[0][0, 3:])
            aim = aim / np.linalg.norm(aim)
            age = self.t - 7 * max(0, self.t // 7 - 1) if self.late else 0
            x = features(self.q[::2], self.pen[::2], self.last[None], aim[None], np.array([age]))
            ask = forward(self.net, np.clip((x - self.mean) / self.std, -6, 6))[0]
            self.last = self.last + SMOOTH * (np.clip(ask, -1, 1) - self.last)
        return self.last
