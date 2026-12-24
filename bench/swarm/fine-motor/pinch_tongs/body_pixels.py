"""The tongs body for eyes that are often blocked by the hand itself. Same grasp, same numbers as body.py.

What changed: once the fingers push, the opening of the tongs is read from the finger joints (feel.json), not from the eyes,
and "are they still in the hand?" is answered by the gap between thumb and finger whenever the eyes cannot say.
"""
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('tongs_body', HERE / 'body.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
FEEL = {k: np.array(v) for k, v in json.loads((HERE / 'feel.json').read_text()).items()}
EMPTY = .025                                     # m, thumb to finger: closer than this there is nothing between them


class Body(base.Body):
    def see(self, obs):
        super().see(obs)
        if not self.force:
            return
        joints = np.asarray(obs['R']['fingers'], float)
        gap = np.linalg.norm(base.tip('mf', joints[4:8]) - base.tip('th', joints[12:]))
        high = obs['R']['pos'][2] - self.spot[2] > .1
        self.angle = float(np.r_[joints, self.force, gap, gap ** 2, 1] @ FEEL['air' if high else 'table'])
        if not all(obs.get('seen', {'': True}).values()):
            self.up = .3 if high and gap > EMPTY else 0.
