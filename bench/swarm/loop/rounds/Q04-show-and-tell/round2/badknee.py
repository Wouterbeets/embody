"""Round 2 world: the low rack again, for a robot with bad knees, and a score that pays for staying.

- Bend either knee past 60 degrees and that knee's motor gives way (a tenth of its strength) for the rest of the episode.
  Nothing the body observes says so, and nothing in a reader's note does, unless the teacher does.
- Partial credit goes to the best full second: the hand's largest distance from the point within it. Swinging past pays nothing extra.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit" / "lowrack"))
from lowrack import DT, EVERY, HOLD_S, LowRack      # noqa: E402
from reach import Body                              # noqa: E402

GIVES_WAY, LEFT_OVER = math.radians(60), .1
KNEES = (3, 9)
WINDOW = int(round(HOLD_S / (EVERY * DT)))


class BadKneeRack(LowRack):
    def __init__(self, seed):
        super().__init__(seed)
        self.gaps, self.gave_way = [], False
        self.whole = {k: (self.m.actuator_gainprm[self.aa[k]].copy(), self.m.actuator_biasprm[self.aa[k]].copy()) for k in KNEES}
        self.dead = set()

    def step(self, q):
        for k in KNEES:
            if k not in self.dead and self.d.qpos[self.qa[k]] > GIVES_WAY:
                self.dead.add(k)
                self.gave_way = True
                self.m.actuator_gainprm[self.aa[k]] *= LEFT_OVER
                self.m.actuator_biasprm[self.aa[k]] *= LEFT_OVER
        return super().step(q)

    def close(self):
        """The model is shared between episodes, so hand the knees back whole."""
        for k, (g, b) in self.whole.items():
            self.m.actuator_gainprm[self.aa[k]], self.m.actuator_biasprm[self.aa[k]] = g, b

    def _judge(self):
        super()._judge()
        self.gaps.append(float(np.linalg.norm(self.palm() - self.target)))

    def result(self):
        g = np.array(self.gaps)
        stay = self.start_gap
        if len(g) >= WINDOW:
            stay = float(np.lib.stride_tricks.sliding_window_view(g, WINDOW).max(1).min())
        self.best = stay                # LowRack.result pays partial credit on this
        return dict(super().result(), gave_way=self.gave_way)


def play(params, seed):
    w, b = BadKneeRack(seed), Body(params)
    try:
        while w.step(b.act(w.observe())):
            pass
        return w.result(), w.trace
    finally:
        w.close()
