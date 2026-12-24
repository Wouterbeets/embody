"""The confirmed body with one thing taken out. ABLATE=... python ../kit/run.py ablate.py bimanual_unlock_ipad"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body as b  # noqa: E402

OUT = os.environ['ABLATE']
if OUT == 'roll':
    b.ROLL = 0
elif OUT == 'aloft':  # lift straight up from the stand instead of carrying the tablet to a comfortable spot
    b.ALOFT = None


class Body(b.Body):
    def reset(self, obs, world):
        super().reset(obs, world)
        if OUT == 'aloft':
            b.ALOFT = self.home - [0, 0, self.table] + [0, 0, .09]
        if OUT == 'left hand':  # leave the tablet on its stand and type with the right hand only
            self.held, self.park = True, obs['L']['pos'].copy()
            self.left_goal = lambda slide, aloft=False: (self.park, self.arm['L'].rot.as_matrix())

    def look(self, obs):
        super().look(obs)
        if OUT == 'averaging':
            self.sharp, self.seen = True, None
            super().look(obs)

    def move(self, obs, bet):
        if OUT == 'settling' and self.held:
            self.still_for = 99
        return super().move(obs, bet)

    def right_goal(self, height, k):
        if OUT == 'settling' and self.held:
            height = min(height, .03)
        return super().right_goal(height, k)
