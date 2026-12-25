"""STUMBLE: notice that the robot is far off plan, let the feet matter more than the trunk, and walk slower for a moment.

reads   mode since_step off_plan
writes  stumble (0 to 1, gone after 0.15 s), slow (0 to 1, gone after 1.2 s)
starts  the capture point is 10 cm off plan; full at 16 cm
ends    by itself
"""
from contract import DT, Promise, clip

FROM, RANGE = .10, .06      # m
CALM, CAREFUL = .15, 1.2    # s


class Stumble:
    PROMISES = [Promise("stumble: over within 1 s", lambda n: n.stumble == 0., lambda n: n.stumble, when=lambda n: n.stumble > .5,
                        until=lambda n: n.stumble == 0., within=1.)]

    def reset(self, n):
        n.stumble = n.slow = 0.

    def run(self, n):
        now = clip((abs(n.off_plan) - FROM) / RANGE, 0, 1) if n.mode == "walk" and n.since_step > .02 else 0.
        n.stumble = max(now, n.stumble - DT / CALM)
        n.slow = max(n.stumble, n.slow - DT / CAREFUL)
