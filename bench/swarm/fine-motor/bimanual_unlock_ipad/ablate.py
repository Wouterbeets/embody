"""The frozen body with one thing taken out. ABLATE='firm grip' python ../kit/run.py ablate.py bimanual_unlock_ipad"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body as b  # noqa: E402

OUT = os.environ['ABLATE']
assert OUT in ('firm grip', 'lifting clear', 'left hand', 'averaging', 'standing back', 'wrist and outer joints'), OUT
if OUT == 'firm grip':  # the first frozen body's hand
    b.DEPTH, b.GAP = .075, .0385
    b.OPEN = np.r_[np.tile([0, 1.05, .35, .1], 3), 1.396, .75, .0, .25]
    b.SHUT = np.r_[np.tile([0, 1.60, .35, .1], 3), 1.396, .46, .45, 1.10]


class Body(b.Body):
    def reset(self, obs, world):
        super().reset(obs, world)
        if OUT == 'left hand':  # leave the tablet on its stand and type with the right hand only
            self.held, self.park = True, (obs['L']['pos'].copy(), self.arm['L'].rot.as_matrix())

    def left_goal(self, slide, where='stand'):
        if OUT == 'left hand':
            return self.park
        return super().left_goal(slide, 'aloft' if OUT == 'lifting clear' and where == 'clear' else where)

    def look(self, obs):
        if OUT == 'averaging':
            self.seen, self.sharp = None, True
        super().look(obs)

    def right_goal(self, height, k):
        return super().right_goal(min(height, .03) if OUT == 'standing back' else height, k)

    def pressing(self, obs):
        if OUT == 'wrist and outer joints' and not obs['touch']:
            return float((self.fingers['R'][1] - obs['R']['fingers'][1]) - self.quiet[1]) > .012
        return super().pressing(obs)
