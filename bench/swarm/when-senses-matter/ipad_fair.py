"""The frozen iPad body, except that without touch it knows how rough its joints are and asks for a push that stands out from that.

ROUGH is the wander of a finger angle in rad, BAR how many times that counts as contact (both set by real_bench.py).
"""
import importlib.util
import os
import sys
from pathlib import Path

import numpy as np

HOME = Path(__file__).resolve().parent.parent / "fine-motor/bimanual_unlock_ipad"
sys.path.insert(0, str(HOME))
spec = importlib.util.spec_from_file_location("frozen_ipad_body", HOME / "body.py")
frozen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frozen)
ROUGH, BAR = float(os.environ.get("ROUGH", 0)), float(os.environ.get("BAR", 3.5))


class Body(frozen.Body):
    def pressing(self, obs):
        if obs["touch"] or not ROUGH:
            return super().pressing(obs)
        lag = self.fingers["R"][:4] - obs["R"]["fingers"][:4]
        weight = float(np.linalg.norm(obs["R"]["wrist_force"]))
        if self.since <= 6:
            self.air = weight
            return False
        return bool(np.linalg.norm((lag - self.quiet)[1:]) > max(.009, BAR * ROUGH) or abs(weight - self.air) > max(.25, BAR * 50 * ROUGH))
