"""Turn a pen in the Shadow Hand until it points the asked way.

skills.npz holds moves found by practice on random starts: 20 joint targets at 5 times, the direction the pen's axis ends in,
and how repeatable that was. The body bets that the move ending nearest the goal will leave the pen right. No simulator in here.
"""
from pathlib import Path

import numpy as np

KNOTS = np.array([0, 12, 26, 42, 60, 80])
TIGHT = 0.09                   # radians that count as pointing right


def axis(q):
    w, x, y, z = q
    return np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])


class Body:
    lib = None

    def reset(self, obs, world):
        if Body.lib is None:
            z = np.load(Path(__file__).with_name('skills.npz'))
            Body.lib = {k: z[k].astype(float) for k in z}
        self.limit, self.k = world.limit, None
        self.goal = axis(obs['raw']['desired_goal'][3:])
        self.away = np.degrees(np.arccos(np.clip(self.lib['end'] @ self.goal, -1, 1)))
        cost = self.away + .5 * self.lib['spread']
        self.rank, self.cost = np.argsort(cost)[:4], cost

    def sense(self, obs):
        off = np.arccos(np.clip(axis(obs['raw']['achieved_goal'][3:]) @ self.goal, -1, 1))
        return {'subject': 'pen', 'right': bool(off < TIGHT), 'end': obs['t'] >= self.limit - 1}

    def propose(self, state):
        if state['end'] or self.k is not None:
            return None
        return {f'move{k}': {'act': int(k), 'expect': {'right': True, 'end': True}, 'within': self.limit,
                             'want': float(np.exp(-self.cost[k] / 10))} for k in self.rank}

    def move(self, obs, bet):
        if self.k is None:
            self.k = bet['act']
            self.base = np.vstack([np.zeros(20), self.lib['keys'][self.k]])
        return np.array([np.interp(obs['t'] + 1, KNOTS, self.base[:, j]) for j in range(20)], np.float32)
