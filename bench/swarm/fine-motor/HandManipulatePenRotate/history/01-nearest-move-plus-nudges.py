"""Turn a pen in the Shadow Hand until it points the asked way.

skills.npz holds moves found by practice on random starts: 20 joint targets at 5 times, where the pen's axis went, and how each
joint nudges the pen in the final grip. The body picks a move that ends near the goal, bets the pen will follow the remembered
path, and steers the end point with the nudges. No simulator runs in here.
"""
from pathlib import Path

import numpy as np

KNOTS = np.array([0, 12, 26, 42, 60, 80])
STEER, TIGHT = 58, 0.09        # tick at which feedback starts; radians that count as pointing right


def axis(q):
    w, x, y, z = q
    return np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])


def angle(a, b):
    return np.arccos(np.clip(np.dot(a, b), -1, 1))


class Library:
    def __init__(self, path):
        z = np.load(path)
        self.keys, self.path, self.jac = z['keys'].astype(float), z['path'].astype(float), z['jac'].astype(float)
        self.end = self.path[:, -1] / np.linalg.norm(self.path[:, -1], axis=1)[:, None]
        self.power = np.linalg.norm(self.jac, axis=(1, 2))


class Body:
    lib = None

    def reset(self, obs, world):
        if Body.lib is None:
            Body.lib = Library(Path(__file__).with_name('skills.npz'))
        self.limit = world.limit
        self.goal = axis(obs['raw']['desired_goal'][3:])
        away = np.arccos(np.clip(self.lib.end @ self.goal, -1, 1))
        self.rank = np.argsort(away)[:4]
        self.away = away
        self.nudge, self.now = np.zeros(20), np.zeros(20)

    def sense(self, obs):
        self.pen = axis(obs['raw']['achieved_goal'][3:])
        return {'subject': 'pen', 'steer': obs['t'] >= STEER, 'right': bool(angle(self.pen, self.goal) < TIGHT),
                'end': obs['t'] >= self.limit - 1}

    def propose(self, state):
        if state['end']:
            return None
        return {f'move{k}': {'act': int(k), 'expect': {'right': True}, 'within': 99, 'want': float(np.exp(-self.away[k] / .3))}
                for k in self.rank}

    def move(self, obs, bet):
        if bet is not None:
            self.k = bet['act']
        k, t = self.k, obs['t']
        base = np.array([np.interp(t + 1, KNOTS, np.r_[0, self.lib.keys[k][:, j]]) for j in range(20)])
        if t >= STEER:
            ramp = min(1, (t - STEER + 1) / 14)
            want = self.lib.path[k][min(t, 99)] + ramp * (self.goal - self.lib.end[k])
            err = want - self.pen
            err = err - self.pen * (err @ self.pen)
            if t == STEER:
                self.last = 0
            J = self.lib.jac[k]
            gain = J.T @ np.linalg.inv(J @ J.T + .02 * np.eye(3))
            ff = gain @ (self.goal - self.lib.end[k])
            self.nudge = np.clip(self.nudge + .08 * gain @ err, -1, 1)
            return np.clip(base + ramp * ff + self.nudge, -1, 1).astype(np.float32)
        return np.clip(base, -1, 1).astype(np.float32)
