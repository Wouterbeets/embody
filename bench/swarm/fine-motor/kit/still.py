"""The smallest body: hold still. The floor every score is read against."""
import numpy as np


class Body:
    def reset(self, obs, world):
        self.task = world.task
        if 'raw' in obs:
            self.hold = np.zeros({'Door': 28, 'Hammer': 26, 'Pen': 24, 'Relocate': 30}.get(self.task[10:].split('Sparse')[0], 20))
        elif 'joints' in obs.get('L', {}):
            self.hold = np.concatenate([np.append(obs[s]['joints'], obs[s]['grip']) for s in 'LR'])
        else:
            self.hold = np.concatenate([np.r_[obs[s]['pos'], obs[s]['quat'], np.clip(obs[s]['fingers'], 0, .263)]
                                        for s in 'RL' if s in obs])

    def sense(self, obs):
        return {'subject': 'hand', 'late': obs['t'] > 50}

    def propose(self, state):
        return None if state['late'] else {'wait': {'act': 'wait', 'expect': {'late': True}, 'within': 60}}

    def move(self, obs, bet):
        return self.hold
