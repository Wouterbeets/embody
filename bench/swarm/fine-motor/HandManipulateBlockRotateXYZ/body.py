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

STEPS = np.array([0.03, 0.06, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 1.1, 1.5, 2, 2.6, 3.3, 4.1, 5, 6])     # rungs of "closer", radians left
WITHIN = 15                 # ticks (0.6 s) a reflex gets to climb one rung before its bet is a miss
THERE = 0.09                # radians that count as right; the scorer allows 0.1
LOST = 0.1                  # metres: a block lower than this is off the hand


class Body:
    def reset(self, obs, world):
        feel.PLACE = False
        self.limit, self.touch = world.limit, 'Touch' in world.task
        self.hand = feel.Hand(np.load(HERE.parent / 'inhand/hand.npz'))
        self.nets = {p.stem[7:]: dict(np.load(p)) for p in sorted(HERE.glob('reflex-*.npz')) if ('touch' in p.stem) == self.touch}
        self.rung, self.mark = 0, len(STEPS)

    # what is true right now
    def sense(self, obs):
        pose, goal = obs['raw']['achieved_goal'], obs['raw']['desired_goal']
        left = feel.gaps(pose, goal)[1]
        self.rung = int(np.searchsorted(STEPS, left))
        return {'subject': 'block', 'on_hand': bool(pose[2] > LOST), 'closer': self.rung < self.mark,
                'there': bool(left < THERE), 'end': obs['t'] >= self.limit - 1}

    # what to bet on
    def propose(self, state):
        if not state['on_hand'] or state['end']:
            return None
        self.mark = self.rung
        if state['there']:      # the grip only holds while the reflex keeps working it: a frozen one slipped five times an episode
            return {f'keep {k}': {'act': k, 'expect': {'there': True, 'end': True}, 'until': {'there': False}, 'within': self.limit}
                    for k in self.nets}
        return {f'turn {k}': {'act': k, 'expect': {'closer': True}, 'within': WITHIN} for k in self.nets}

    # how it is done
    def move(self, obs, bet):
        return self.turn(obs, self.nets[bet['act'] if bet else next(iter(self.nets))])

    def turn(self, obs, net):
        """The reflex: what is felt and seen in, 20 joint targets out."""
        raw = obs['raw']
        o, pose = raw['observation'], raw['achieved_goal']
        view = feel.state_view('block', self.hand, o[:24], o[24:48], o[48:54], pose, o[61:] if self.touch else None)
        return feel.act(net, np.concatenate([view, feel.goal_view(pose, raw['desired_goal'])]))
