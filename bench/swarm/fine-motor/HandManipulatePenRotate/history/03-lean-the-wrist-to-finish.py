"""Turn a pen in the Shadow Hand until it points the asked way.

skills.npz holds moves found by practice on random starts: 20 joint targets at 5 times, the direction the pen's axis ends in,
and how repeatable that was. The body bets that the move ending nearest the goal will leave the pen right. If the pen has
settled a little off, a second bet leans the wrist, which turns hand and pen together. No simulator in here.
"""
from pathlib import Path

import numpy as np

KNOTS = np.array([0, 12, 26, 42, 60, 80])
SETTLED, TIGHT = 78, 0.09      # tick when a move has played out; radians that count as pointing right
CENTRE, HALF = np.array([-.1745, -.1045]), np.array([.3145, .5935])      # wrist joint ranges, from the hand's XML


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
        self.limit, self.k, self.wrist = world.limit, None, np.zeros(2)
        self.goal = axis(obs['raw']['desired_goal'][3:])
        self.cost = np.degrees(off(self.lib['end'], self.goal)) + .5 * self.lib['spread']
        self.rank = np.argsort(self.cost)[:4]

    def sense(self, obs):
        self.pen = axis(obs['raw']['achieved_goal'][3:])
        return {'subject': 'pen', 'right': bool(off(self.pen, self.goal) < TIGHT), 'settled': obs['t'] >= SETTLED,
                'end': obs['t'] >= self.limit - 1}

    def propose(self, state):
        if state['end'] or state['settled'] and state['right']:
            return None
        if state['settled']:
            return {'lean': {'act': 'lean', 'expect': {'right': True}, 'within': 20}}
        return {f'move{k}': {'act': int(k), 'expect': {'right': True, 'settled': True}, 'within': SETTLED + 2,
                             'want': float(np.exp(-self.cost[k] / 10))} for k in self.rank}

    def move(self, obs, bet):
        t = obs['t']
        if self.k is None:
            self.k = bet['act']
            self.base = np.vstack([np.zeros(20), self.lib['keys'][self.k]])
        out = np.array([np.interp(t + 1, KNOTS, self.base[:, j]) for j in range(20)])
        if t >= SETTLED - 10:
            yaw = obs['raw']['observation'][0]
            turn = np.array([[0, 0, -1], [-np.cos(yaw), np.sin(yaw), 0]])      # wrist axes; the first turns the second
            J = np.cross(turn, self.pen).T
            err = self.goal - self.pen
            step = np.linalg.solve(J.T @ J + .05 * np.eye(2), J.T @ err)
            self.wrist = np.clip(self.wrist + .12 * step / HALF, -1.5, 1.5)
            out[:2] += self.wrist
        return np.clip(out, -1, 1).astype(np.float32)
