"""For practice pictures only, never scored: body_full.py, but it lingers over the food, looking from many places before it grasps.
The first eye had never seen the food from above, because no earlier body looked at it that way.

  FM_SHADOW=1024 FM_AFTER=190 FM_PICTURES=18000 python pixels.py gather bimanual_microwave_cook ../bimanual_microwave_cook/gaze.py --full
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from body_full import Body as Full  # noqa: E402

LINGER, SPREAD = 520, (.06, .05, .06)       # step at which it stops looking; metres the viewpoint wanders


class Body(Full):
    def reset(self, obs, world):
        super().reset(obs, world)
        self.rng, self.steps = np.random.default_rng(int(1e6 * abs(obs['things']['hot_dog'][0][0]))), 0

    def sense(self, obs):
        self.steps += 1
        return dict(super().sense(obs), sure=self.steps > LINGER)

    def start(self, name):
        super().start(name)
        if name.startswith('look'):
            arm, p, r, f, speed, _ = self.path[0]
            self.path = [(arm, p + self.rng.normal(0, 1, 3) * SPREAD, r, f, .3, 25) for _ in range(6)]
