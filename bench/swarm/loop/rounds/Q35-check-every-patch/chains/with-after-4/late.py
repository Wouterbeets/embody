"""Find a leg whose motors act late, from how the swinging knee answers to steps in its command.

In the air a change of command changes the knee's acceleration by a known amount in the same tick. The delay is the shift in
time at which past changes of command explain the changes of acceleration best.
"""
DT = .002
KNEE, HIP = 825., -341.     # rad/s2 of the knee for a full command of knee and hip pitch
MOST = 8                    # ticks, longest delay looked for
FADE = .985                 # how much of the evidence is still there a tick later
ENOUGH = 2e5                # evidence against "no delay" that must be there
AIR = 12                    # ticks since the foot left the floor


class Late:
    def __init__(self):
        self.ticks = [0, 0]                             # the delay of each leg
        self.miss = [[0.] * MOST for _ in (0, 1)]
        self.restart()

    def restart(self):
        self.sent, self.speed, self.air = [], [], [0, 0]

    def look(self, s):
        """This tick's state in, both legs' delays in ticks out."""
        dq = s["dq"]
        self.speed = (self.speed + [(dq[3], dq[9])])[-3:]
        for k in (0, 1):
            self.air[k] = 0 if s["contact"][k] else self.air[k] + 1
            if self.air[k] < AIR or len(self.sent) < MOST + 1:
                continue
            a, b, c = (v[k] for v in self.speed)
            jerk, miss = (c - 2 * b + a) / DT, self.miss[k]
            for n in range(MOST):
                miss[n] = FADE * miss[n] + (jerk - self.sent[-1 - n][k] + self.sent[-2 - n][k]) ** 2
            best = min(range(MOST), key=miss.__getitem__)
            if miss[self.ticks[k]] > ENOUGH and miss[best] < .3 * miss[self.ticks[k]]:
                self.ticks[k] = best
        return [float(n) for n in self.ticks]

    def did(self, u):
        self.sent = (self.sent + [(KNEE * u[3] + HIP * u[2], KNEE * u[9] + HIP * u[8])])[-MOST - 1:]
