"""Remove a false tilt from roll and pitch, using only the gyro.

The gyro is integrated into a second opinion about roll and pitch. When the reported tilt walks away from it within a few
ticks, the robot did not turn: its tilt sensor changed its zero. The difference is the bias, and it is kept through falls.
"""
import math

DT = .002
WINDOW = 12         # ticks averaged before a jump is believed (24 ms)
JUMP = .03          # rad; half the smallest false tilt worth removing. At .012 it also fired on the gyro's own error after hard steps
FOLLOW = .002       # share of the remaining difference the second opinion takes over per tick


def rates(roll, pitch, wx, wy, wz):
    """Speeds of roll and pitch when the body turns at wx, wy, wz about its own axes."""
    sr, cr = math.sin(roll), math.cos(roll)
    return wx + math.tan(pitch) * (sr * wy + cr * wz), cr * wy - sr * wz


class Tilt:
    def __init__(self):
        self.bias = [0., 0.]
        self.true = None                        # roll and pitch by the gyro
        self.gyro, self.recent = None, []
        self.fresh = False                      # a jump was just found, and its size is still being measured

    def restart(self):
        """After a fall somebody stands the robot up, which the gyro doesn't feel. The bias stays."""
        self.true, self.gyro, self.recent = None, None, []

    def fix(self, s):
        """The same state with honest roll and pitch."""
        seen, gyro = (s["roll"], s["pitch"]), (s["wx"], s["wy"], s["wz"])
        if self.true is None:
            self.true = [seen[i] - self.bias[i] for i in (0, 1)]
        else:
            mid = [(a + b) / 2 for a, b in zip(gyro, self.gyro)]
            self.true = [a + DT * v for a, v in zip(self.true, rates(*self.true, *mid))]
        self.gyro = gyro
        off = [seen[i] - self.bias[i] - self.true[i] for i in (0, 1)]
        self.recent = (self.recent + [off])[-WINDOW:]
        mean = [sum(o[i] for o in self.recent) / len(self.recent) for i in (0, 1)]
        if len(self.recent) == WINDOW and (self.fresh or max(map(abs, mean)) > JUMP):
            # The window may begin before the jump: use its newest readings now, and a full window of later ones next.
            new = self.recent if self.fresh else self.recent[-WINDOW // 3:]
            self.bias = [self.bias[i] + sum(o[i] for o in new) / len(new) for i in (0, 1)]
            self.recent, self.fresh = [], not self.fresh
        elif self.fresh:
            pass
        elif max(map(abs, off)) < JUMP + .02:     # a sudden large difference is evidence, not drift to follow
            self.true = [self.true[i] + FOLLOW * off[i] for i in (0, 1)]
        return dict(s, roll=self.true[0], pitch=self.true[1])
