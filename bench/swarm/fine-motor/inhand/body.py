"""One body for the Shadow Hand egg and block, with or without touch sensors.

The moving is done by practised reflexes: small networks written by practice.py, each with one job, "bring the object to the
goal and keep it there". The code here reads the senses, bets on what a reflex should achieve, and lets another reflex take
over when a bet is missed. No simulator here, only the arithmetic in feel.py.

To patch it: a better reflex is a new reflex-KIND[-touch]-N.npz, nothing else changes. N is the order in which they are tried.
"""
from pathlib import Path

import numpy as np

import feel

HERE = Path(__file__).resolve().parent
TOL_M, TOL_RAD = .01, .1            # the benchmark's own tolerances
THERE = .9                          # share of both tolerances that counts as arrived; .3 to .9 made no difference
RUNGS = (.25, .5, 1, 2, 3, 4.5, 6, 8, 11, 15)   # ladder of remaining error, in tolerances
FALLEN_M = .1                       # below this height the object has left the hand for good
PATIENCE = 15                       # ticks (0.6 s) a reflex gets to climb down one rung
STAY = 5                            # ticks (0.2 s) one "it stays" bet looks ahead


class Body:
    def reset(self, obs, world):
        self.kind = 'egg' if 'Egg' in world.task else 'block'
        self.touch = 'Touch' in world.task
        self.hand = feel.Hand(np.load(HERE / 'hand.npz'))
        tail = self.kind + ('-touch' if self.touch else '')
        self.reflexes = [dict(np.load(p)) for p in sorted(HERE.glob(f'reflex-{tail}-[0-9].npz'))]
        self.last, self.stay = np.zeros(20), 0

    def sense(self, obs):
        """All facts the bets are judged on."""
        pose, goal = obs['raw']['achieved_goal'], obs['raw']['desired_goal']
        d, w = feel.gaps(pose, goal)
        far = max(d / TOL_M, w / TOL_RAD)
        there = bool(far < THERE)
        self.stay = min(self.stay + 1, 100) if there else 0
        return {'subject': 'hand', 'held': bool(pose[2] > FALLEN_M), 'there': there, 'stay': self.stay,
                'rung': int(np.searchsorted(RUNGS, far))}

    def propose(self, state):
        if not state['held']:
            return None
        if state['there']:      # keep it there: go on tending it, or hold the fingers where they are
            stays = {'stay': min(state['stay'] + STAY, 100)}
            return {'tend': {'act': ('reflex', 0), 'expect': stays, 'within': STAY},
                    'freeze': {'act': ('freeze', 0), 'expect': stays, 'within': STAY, 'want': .5}}
        closer = {'rung': state['rung'] - 1}
        return {f'way{i}': {'act': ('reflex', i), 'expect': closer, 'within': PATIENCE, 'want': 1 - .1 * i}
                for i in range(len(self.reflexes))}

    def move(self, obs, bet):
        how, which = bet['act'] if bet else ('reflex', 0)
        if how == 'reflex':
            self.last = self.reflex(self.reflexes[which], obs['raw'])
        return self.last

    def reflex(self, net, raw):
        """In: joints, object pose and speed, goal, touch if there is any. Out: 20 joint targets from -1 to 1."""
        o, pose, goal = raw['observation'], raw['achieved_goal'], raw['desired_goal']
        view = feel.state_view(self.kind, self.hand, o[:24], o[24:48], o[48:54], pose, o[61:] if self.touch else None)
        return feel.act(net, np.concatenate([view, feel.goal_view(pose, goal)]))
