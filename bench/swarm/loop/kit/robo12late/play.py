#!/usr/bin/env python3
"""robo12, version 4: version 3 with motors that answer slowly, senses that arrive late, and full marks only at 2.5 m/s.

Every trial draws both from its seed, and the body isn't told. With no delay and version 3's pace a trial is version 3's
to the last digit, but for ice. The pace went up because 2 m/s was reached: a walker scored 0.96 of 1.
Ice is slippery here. Until version 3 it changed nothing: it lowered the floor's friction only, and a contact takes the larger of its two sides.
It lives in its own folder because a file beside version 3 would change that track's fingerprint.
"""
import json
import math
import random
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "robo12"))
import play  # noqa: E402

MOTOR_MS = 2., 8.       # time constant with which torque follows a command
SENSE_TICKS = 1, 4      # age of what the body sees, in ticks of 2 ms
ICE = .4, .6            # friction. Version 3 names .2 to .35, but no walker so far stays up below .45, with or without delays
PACE = 2.5              # m/s along the route for full marks


def draw(family, seed):
    """A generator of its own, so the route, the faults and the noise stay those of version 3."""
    r = random.Random(f"late:{family}:{seed}")
    return r.uniform(*MOTOR_MS), r.randint(*SENSE_TICKS)


def plan(family, r):
    """Version 3's faults, on ice that a walker can learn to cross."""
    events = version3_plan(family, r)
    for e in events:
        if e["kind"] == "ice":
            e["fric"] = ICE[0] + (ICE[1] - ICE[0]) * (e["fric"] - .2) / .15
    return events


version3_plan = play.plan


class Late(play.LiveHumanoid):
    """The same robot. `command` is what the body asks for; torque creeps towards it. `obs` is what was true some ticks ago."""
    motor_ms, sense_ticks = 0., 0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.share = 1 - math.exp(-1000 / play.HZ / self.motor_ms) if self.motor_ms else 1.
        self.torque, self.seen = [0.] * 12, deque(maxlen=self.sense_ticks + 1)

    def _recompute(self):
        super()._recompute()
        self.model.geom_friction[[self.l_foot, self.r_foot], 0] = self.model.geom_friction[self.floor_id, 0]

    def tick(self, now, connected):
        asked = self.u
        self.torque = [t + self.share * (u - t) for t, u in zip(self.torque, asked)] if self.motor_ms else asked
        self.u = self.torque
        super().tick(now, connected)
        self.u = asked
        if self.down_until >= 0:
            self.torque = [0.] * 12

    def obs(self):
        self.seen.append(super().obs())
        return self.seen[0]


def run(body, family, seed, log=None, motor_ms=None, sense_ticks=None, pace=PACE):
    """The delays are drawn unless they are given, which is for tests and for sweeps in practice."""
    drawn = draw(family, seed)
    motor_ms, sense_ticks = drawn[0] if motor_ms is None else motor_ms, drawn[1] if sense_ticks is None else sense_ticks
    world = type("World", (Late,), {"motor_ms": motor_ms, "sense_ticks": sense_ticks})
    before = play.LiveHumanoid, play.PACE, play.plan
    play.LiveHumanoid, play.PACE, play.plan = world, pace, plan
    try:
        out = play.run(body, family, seed, log, 3)
    finally:
        play.LiveHumanoid, play.PACE, play.plan = before
    return dict(out, motor_ms=round(motor_ms, 3), sense_ms=sense_ticks * 1000 // play.HZ)


if __name__ == "__main__":
    a = sys.argv
    try:
        print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None, *([float(a[5]), int(a[6])] if len(a) > 6 else []))))
    except play.BodyError as err:
        print(json.dumps({"body_error": str(err)}))
