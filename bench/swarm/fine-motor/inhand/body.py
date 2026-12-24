"""One body for the Shadow Hand egg and block. The moving is a practised reflex; the betting decides whether to trust it.

The reflex (reflex-*.npz, made by practice.py) turns what is felt and seen into 20 joint targets, 25 times a second.
Every bet says "this way of moving gets the object a real step closer by then". A way that misses loses standing, and
another gets its turn. No simulator here, only the arithmetic in feel.py.
"""
from pathlib import Path

import numpy as np

import feel

HERE = Path(__file__).resolve().parent
STEPS = (0.25, 0.5, 1, 2, 3, 4.5, 6, 8, 11, 15)     # how far from done, 1 = just inside both tolerances


class Body:
    def reset(self, obs, world):
        self.kind = 'egg' if 'Egg' in world.task else 'block'
        self.touch = 'Touch' in world.task
        self.hand = feel.Hand(np.load(HERE / 'hand.npz'))
        tail = self.kind + ('-touch' if self.touch else '')
        self.nets = [dict(np.load(p)) for p in sorted(HERE.glob(f'reflex-{tail}-[0-9].npz'))]
        self.rng = np.random.default_rng(0)
        self.last = np.zeros(20)

    def sense(self, obs):
        raw = obs['raw']
        pose, goal = raw['achieved_goal'], raw['desired_goal']
        d, w = feel.gaps(pose, goal)
        far = max(d / .01, w / .1)
        return {'subject': 'hand', 'held': bool(pose[2] > .1), 'there': bool(far < .9),
                'step': int(np.searchsorted(STEPS, far))}

    def propose(self, state):
        if not state['held']:
            return None
        if state['there']:
            ways = {f'keep{i}': {'act': i, 'expect': {'there': False}, 'within': 5, 'want': 1} for i in range(len(self.nets))}
            return ways
        closer = {'step': state['step'] - 1}
        return {f'way{i}': {'act': i, 'expect': closer, 'within': 15, 'want': 1 - .1 * i} for i in range(len(self.nets))}

    def move(self, obs, bet):
        raw = obs['raw']
        o, pose, goal = raw['observation'], raw['achieved_goal'], raw['desired_goal']
        view = feel.state_view(self.kind, self.hand, o[:24], o[24:48], o[48:54], pose, o[61:] if self.touch else None)
        net = self.nets[bet['act'] if bet else 0]
        self.last = feel.act(net, np.concatenate([view, feel.goal_view(pose, goal)]))
        return self.last
