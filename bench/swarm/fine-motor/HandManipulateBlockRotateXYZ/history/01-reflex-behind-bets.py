"""Turn a block in the Shadow Hand to any orientation. The moving is a practised reflex; the betting decides whether to trust it.

Each reflex (reflex-*.npz, made by ../inhand/practice.py) turns joint angles, fingertip positions and the block's pose into 20
joint targets, 25 times a second. A bet says "this reflex gets the block a real step closer by then". One that misses loses
standing and another gets a turn. No simulator here, only the arithmetic in ../inhand/feel.py.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'inhand'))
import feel  # noqa: E402

STEPS = np.array([0.03, 0.06, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 1.1, 1.5, 2, 2.6, 3.3, 4.1, 5, 6])     # radians left


class Body:
    def reset(self, obs, world):
        feel.PLACE = False
        self.touch = 'Touch' in world.task
        self.hand = feel.Hand(np.load(HERE.parent / 'inhand/hand.npz'))
        self.nets = {p.stem[7:]: dict(np.load(p)) for p in sorted(HERE.glob('reflex-*.npz')) if ('touch' in p.stem) == self.touch}
        self.mark, self.now = len(STEPS), 0

    def sense(self, obs):
        pose, goal = obs['raw']['achieved_goal'], obs['raw']['desired_goal']
        left = feel.gaps(pose, goal)[1]
        self.now = int(np.searchsorted(STEPS, left))
        return {'subject': 'block', 'held': bool(pose[2] > .1), 'there': bool(left < .09), 'closer': self.now < self.mark}

    def propose(self, state):
        if not state['held']:
            return None
        self.mark = self.now
        if state['there']:
            return {f'keep {k}': {'act': k, 'expect': {'closer': True}, 'within': 5} for k in self.nets}
        return {f'turn {k}': {'act': k, 'expect': {'closer': True}, 'within': 15, 'want': 1 - .1 * i}
                for i, k in enumerate(self.nets)}

    def move(self, obs, bet):
        raw = obs['raw']
        o, pose = raw['observation'], raw['achieved_goal']
        view = feel.state_view('block', self.hand, o[:24], o[24:48], o[48:54], pose, o[61:] if self.touch else None)
        net = self.nets[bet['act'] if bet else next(iter(self.nets))]
        return feel.act(net, np.concatenate([view, feel.goal_view(pose, raw['desired_goal'])]))
