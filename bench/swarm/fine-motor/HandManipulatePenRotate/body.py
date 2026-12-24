"""Turn a pen in the Shadow Hand until it points the asked way.

skills.npz holds moves found by practice: 20 joint targets at 6 times, and for 20 rehearsals of each, where the pen started and
which way it ended up. The body bets on the move whose rehearsals from starts like this one ended nearest the goal. No simulator in here.
"""
from pathlib import Path

import numpy as np

KNOTS = np.array([0, 12, 26, 42, 60, 80, 95])
SETTLED, TIGHT = 96, 0.09      # tick when a move has played out; radians that count as pointing right

NEAR = .0015                   # metres; how alike two starts must be to count as the same


def axis(q):
    w, x, y, z = np.moveaxis(np.asarray(q, float), -1, 0)
    return np.stack([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)], -1)


def lean(u):
    """The scorer drops the pen's own spin by writing its pose as Rx(a) Ry(b) Rz(spin). This is the quaternion of Rx(a) Ry(b)."""
    a, b = np.arctan2(-u[..., 1], u[..., 2]) / 2, np.arcsin(np.clip(u[..., 0], -1, 1)) / 2
    return np.stack([np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a) * np.sin(b)], -1)


def off(u, v):
    """Error in radians the way the scorer sees it: stricter than the angle between axes when the pen lies along x."""
    return 2 * np.arccos(np.clip(np.abs(np.sum(lean(u) * lean(v), -1)), 0, 1))


class Body:
    lib = None

    def reset(self, obs, world):
        if Body.lib is None:
            z = np.load(Path(__file__).with_name('skills.npz'))
            Body.lib = {k: z[k].astype(float) for k in z}
        self.limit, self.k = world.limit, None
        self.goal = axis(obs['raw']['desired_goal'][3:])
        here = obs['raw']['achieved_goal'][:3]
        like = np.exp(-.5 * np.sum((self.lib['start'] - here) ** 2, -1) / NEAR ** 2) + 1e-3        # moves x rehearsals
        held = np.any(self.lib['end'], -1)
        miss = np.where(held, np.minimum(off(self.lib['end'], self.goal), .3), .3)
        hit = 1 / (1 + np.exp((miss - .085) / .012))
        self.sure = np.sum(like * hit, 1) / np.sum(like, 1) - .3 * np.sum(like * miss, 1) / np.sum(like, 1)
        self.rank = np.argsort(-self.sure)[:4]

    def sense(self, obs):
        self.pen = axis(obs['raw']['achieved_goal'][3:])
        return {'subject': 'pen', 'right': bool(off(self.pen, self.goal) < TIGHT), 'settled': obs['t'] >= SETTLED,
                'end': obs['t'] >= self.limit - 1}

    def propose(self, state):
        if state['end'] or self.k is not None:
            return None
        return {f'move{k}': {'act': int(k), 'expect': {'right': True, 'settled': True}, 'within': SETTLED + 2,
                             'want': float(np.clip(self.sure[k], .01, 1))} for k in self.rank}

    def move(self, obs, bet):
        if self.k is None:
            self.k = bet['act']
            self.base = np.vstack([np.zeros(20), self.lib['keys'][self.k]])
        out = np.array([np.interp(obs['t'] + 1, KNOTS, self.base[:, j]) for j in range(20)])
        return np.clip(out, -1, 1).astype(np.float32)
