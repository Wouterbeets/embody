"""Remove a false zero from the joint angles, using only the joint speeds.

The speeds are integrated into a second opinion about each angle. When a reported angle leaves it within a few ticks, the joint did
not turn: its sensor changed its zero. The difference is the bias. It is kept through falls, and measured again whenever the robot
has been stood up, because then its joints are where they always are at the start.
"""
DT = .002
WINDOW = 5          # ticks averaged before a jump is believed
JUMP = .045         # rad; angles are good to 0.004, and a heel strike moves the second opinion by less than 0.02
FOLLOW = .05        # share of the remaining difference the second opinion takes over per tick
UPRIGHT = [0., 0., -.12, .24, -.12, 0.] * 2         # angles of a robot that was just stood up
SETTLED = .06       # rad: closer to those than this is no evidence for a bias


class Joints:
    def __init__(self):
        self.bias = [0.] * 12
        self.true = self.speed = None           # angles by the joint speeds; speeds a tick ago
        self.recent, self.down = [[] for _ in range(12)], False
        self.found = 0                          # how many jumps were seen

    def fix(self, s):
        """The same state with honest joint angles."""
        q, dq = s["q"], s["dq"]
        if s.get("status") != "ok":
            self.down, self.true = True, None
            return dict(s, q=[a - b for a, b in zip(q, self.bias)])
        if self.down:
            self.down = False
            if s["z"] > .85 and max(abs(v) for v in dq) < .5:
                for j, (a, u) in enumerate(zip(q, UPRIGHT)):
                    if abs(a - self.bias[j] - u) > SETTLED:
                        self.bias[j] = a - u
        if self.true is None:
            self.true, self.speed = [a - b for a, b in zip(q, self.bias)], dq
            self.recent = [[] for _ in range(12)]
            return dict(s, q=list(self.true))
        for j in range(12):
            self.true[j] += DT * (dq[j] + self.speed[j]) / 2
            off = q[j] - self.bias[j] - self.true[j]
            recent = self.recent[j] = (self.recent[j] + [off])[-WINDOW:]
            mean = sum(recent) / len(recent)
            if len(recent) == WINDOW and min(map(abs, recent)) > JUMP and abs(mean) > JUMP:
                self.bias[j] += mean
                self.recent[j], self.found = [], self.found + 1
            elif abs(off) < JUMP:               # a sudden large difference is evidence, not drift to follow
                self.true[j] += FOLLOW * off
        self.speed = dq
        return dict(s, q=[t if abs(a - b - t) > JUMP else a - b for a, b, t in zip(q, self.bias, self.true)])
