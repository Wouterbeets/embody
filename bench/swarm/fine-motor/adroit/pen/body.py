"""Adroit pen: remember a finger move for the wanted direction, play it, and bet that the pen gets there and stays.

The moves were found by practice.py, on a grid of directions, without looking at any benchmark seed. If the pen is not
where the move should have put it, the body tries the closing postures of neighbouring moves, one bet each.
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
P = dict(near=.06, tries=4)


class Body:
    def reset(self, obs, world):
        z = np.load(HERE / 'moves.npz')
        self.keys, self.times, self.best, self.goals = (z[k].astype(float) for k in ('keys', 'times', 'best', 'goals'))
        self.rest = z['rest'].astype(float)
        want = obs['raw'][36:39]
        far = np.arccos(np.clip(self.goals @ (want / np.linalg.norm(want)), -1, 1))
        # a well practised move a little off the mark beats a shaky one right on it
        worth = np.minimum(self.best, 120) / 120 - (far / P['near']) ** 2 * .1 - (self.best <= 0)
        self.order = np.argsort(-worth)
        self.move_now, self.miss, self.t = self.order[0], 0, 0

    def sense(self, obs):
        r = obs['raw']
        self.t = obs['t']
        dot = float(r[33:36] @ r[36:39] / np.linalg.norm(r[33:36]) / np.linalg.norm(r[36:39]))
        return {'subject': 'pen', 'right': bool(dot > .955 and np.linalg.norm(r[39:42]) < .072), 'played': bool(self.t >= self.times[self.move_now][-1]),
                'fell': bool(r[26] < .14), 'try': self.miss}

    def propose(self, s):
        if s['fell']:
            return None
        if s['right']:
            return {'hold': {'act': 'keep', 'expect': {'right': False}, 'within': 500, 'until': {'fell': True}}}
        if not s['played']:
            left = int(self.times[self.move_now][-1] - self.t) + 12
            return {'play': {'act': 'play', 'expect': {'right': True}, 'within': max(1, left), 'until': {'fell': True}}}
        if self.miss < P['tries']:
            self.miss += 1
            return {f'settle {self.miss}': {'act': int(self.miss), 'expect': {'right': True}, 'within': 15, 'until': {'fell': True}}}
        return None

    def move(self, obs, bet):
        keys, times = self.keys[self.move_now], self.times[self.move_now]
        if bet and isinstance(bet['act'], int):
            self.last = self.keys[self.order[bet['act']]][-1]
            return self.last
        if self.miss:
            return self.last
        k = int(np.searchsorted(times, self.t + 1))
        if k >= 4:
            return keys[-1]
        t0, a = (0, self.rest) if k == 0 else (times[k - 1], keys[k - 1])
        return a + (keys[k] - a) * (self.t + 1 - t0) / (times[k] - t0)
