"""Adroit pen: remember a string of finger postures for the wanted direction, play it, and bet that the pen gets there.

The postures were found by practice.py on a grid of directions, without drawing any benchmark seed. The pen starts in the
same place every time, so a good memory is most of the task. The body also remembers what the pen did during each move,
and picks the one that spends longest in the wanted direction. What is left for the bets is noticing that a move went wrong
and closing the hand the way a neighbouring move ends.
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
P = dict(edge=.95, margin=.012, enough=100, tries=3)


class Body:
    def reset(self, obs, world):
        z = np.load(HERE / 'moves.npz')
        self.keys, self.ticks = z['keys'].astype(float), z['ticks']
        want = obs['raw'][36:39]
        dot = z['path'].astype(float) @ (want / np.linalg.norm(want))                  # what each move did, against this goal
        hold = np.clip((dot - P['edge']) / P['margin'], 0, 1).sum(1)
        self.order = np.argsort(-np.minimum(hold, P['enough']) - .5 * dot.max(1))
        self.now, self.tries, self.settle, self.t = self.order[0], 0, None, 0
        line = [(z['rest'].astype(float), 0)] + [(k, n) for k, n in zip(self.keys[self.now], self.ticks[self.now]) if n]
        self.script = [a + (b - a) * i / n for (a, _), (b, n) in zip(line, line[1:]) for i in range(1, n + 1)]

    def sense(self, obs):
        r, self.t = obs['raw'], obs['t']
        dot = float(r[33:36] @ r[36:39] / np.linalg.norm(r[33:36]) / np.linalg.norm(r[36:39]))
        return {'subject': 'pen', 'right': bool(dot > .955 and np.linalg.norm(r[39:42]) < .072),
                'played': self.t >= len(self.script), 'fell': bool(r[26] < .14)}

    def propose(self, s):
        dropped = {'fell': True}
        if s['fell']:
            return None                                                # nothing in the hand, nothing to bet on
        if s['right']:
            return {'stays': {'act': 'play', 'expect': {'right': False}, 'within': 500, 'until': dropped}}
        if not s['played']:
            return {'turn it': {'act': 'play', 'expect': {'right': True}, 'until': dropped,
                                'within': len(self.script) - self.t + 8}}
        if self.tries < P['tries']:
            self.tries += 1
            return {f'close {self.tries}': {'act': self.tries, 'expect': {'right': True}, 'within': 15, 'until': dropped}}
        return None

    def move(self, obs, bet):
        if self.t < len(self.script):
            return self.script[self.t]
        if bet and isinstance(bet['act'], int):
            other = self.order[bet['act']]
            self.settle = self.keys[other][max(0, int((self.ticks[other] > 0).sum()) - 1)]
        return self.script[-1] if self.settle is None else self.settle
