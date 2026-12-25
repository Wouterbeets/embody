"""Taking the hand back, holding it still, and handing it over to a new process.

Contract
  Inputs   self.trail (places the hand passed) and self.parks (postures), kept by `manip.py` and `hand_steps.py`; self.meas (m).
  Outputs  way_out(): a skill "withdraw" that backs out, or overhead goes back along the trail, and ends in the posture 'back'.
           reach(): a small JSON record of the arm's way out; resume(record, state): takes it up in a new process. freeze / thaw: hold the measured posture, and go on.
  When     way_out after a miss, freeze after FREEZE ticks of success (`task_act.py`); reach at every snapshot, resume after a restart (`task_tick.py`).
  Failure  none of its own; the withdrawal's bet is in `task_act.py`.
  Used by  `task_act.py`, `task_memory.py`, `task_tick.py`; `manip.py` adds to the trail every TRAIL metres.
  Numbers  OVERHEAD (m above the floor), BACK_OUT, TRAIL (m), RETRACE (m/s), HOLD_BACK (m of centre of mass).
"""
import math

from robot_core import Frame
from hand_command import F_MAX

HOLD_BACK = -0.03
OVERHEAD = 1.05                             # m: a hand above this comes down the way it went up
BACK_OUT, TRAIL, RETRACE = 0.12, 0.12, 0.35 # m a low hand backs out; m between places remembered; m/s on the way back


class Retreat:
    """Share of ManipServo: the way back, and holding still."""

    def reach(self):
        """What a fresh process needs to take this hand home: JSON, small."""
        f = self.frame
        return {'side': self.side, 'h': self.h, 'frame': [f.x, f.y, f.z, f.yaw], 'parks': self.parks,
                'trail': [[[round(c, 4) for c in p], [[round(c, 4) for c in row] for row in R], tool] for p, R, tool in self.trail]}

    def resume(self, out, state, kin=None):
        """Take over an arm another process left reaching: hold it where it is, knowing the way it came."""
        self.start({'side': out['side'], 'h': out['h'], 'steps': [{'hold': .1}]}, Frame(*out['frame']), state, kin)
        self.parks, self.trail = list(out['parks']), [tuple(t) for t in out['trail']]

    def way_out(self):
        """The skill that takes the working hand back to the body before the legs may walk. An arm sent straight from a reach to its
        walking pose sweeps metres of kitchen and hooks whatever handle it meets. Overhead it retraces its own path, a low hand
        just backs out; both keep yielding to contact."""
        w = [1, 1, 1, .05, .05, .05]
        if self.meas[2] + self.frame.z < OVERHEAD:
            steps = [{'by': [0, -BACK_OUT, 0], 't': .7, 'wait': .1}] if self.trail else []
        else:
            i, steps = len(self.trail) - 1, []
            while i > 0:                                     # back along the path, cutting its loops short
                q, near = self.trail[i][0], [j for j in range(i) if math.dist(self.trail[j][0], self.trail[i][0]) < 1.5 * TRAIL]
                i = min(near, default=i - 1)
                p, R, tool = self.trail[i]
                steps.append({'to': p, 'R': R, 'tool': tool, 't': max(.35, math.dist(p, q) / RETRACE), 'wait': .1})
            steps += [{'park': p, 't': .7, 'hand': 'tucked'} for p in self.parks[::-1]]
        steps = [s if 'park' in s else dict(s, hand='open', w=w, f_max=F_MAX) for s in steps]
        return {'id': 'withdraw', 'side': self.side, 'h': self.h, 'steps': steps + [{'park': 'back', 't': .7, 'hand': 'tucked'}]}

    def freeze(self, state):
        """Success: hold what is, not what was asked for, and ease the weight back."""
        if self.frozen is None:
            self.frozen = list(state['motors']['q'])
            self.lean = [self.lean[0], self.lean[1] + HOLD_BACK]

    def thaw(self):
        if self.frozen is not None:
            self.frozen = None
            self.lean = [self.lean[0], self.lean[1] - HOLD_BACK]
