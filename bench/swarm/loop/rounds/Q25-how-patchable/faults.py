#!/usr/bin/env python3
"""Four faults no body has met, on version 3 of the walker's track. The physics, route, noise and score are that track's own.

    faults.py BODY CASE SEED [LOG]      CASE: a fault below, a family of the track, or `clean` (nothing happens)

Like the track's own faults they start at 10 to 16 s and stay. The body isn't told, and the log never names them.
"""
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "kit" / "robo12"))
import play  # noqa: E402

HZ = play.HZ
SIZES = json.loads((HERE / "faults.json").read_text())
NEW = tuple(SIZES)


def draw(case, seed):
    """When it starts and which leg it hits. A generator of its own, so the route and the noise stay the track's."""
    r = random.Random(f"q25:{case}:{seed}")
    return dict(SIZES[case], kind=case, at=int(r.uniform(10, 16) * HZ), leg=r.choice((0, 1)))


class Faulty(play.LiveHumanoid):
    fault = None

    def _since(self):
        return (self.t - self.fault["at"]) / HZ         # seconds since the onset, negative before

    def _recompute(self):
        """The world calls this whenever it resets its own gains, so a new fault has to be put back on top."""
        super()._recompute()
        f = self.fault
        if self._since() < 0:
            return
        if f["kind"] == "hot_motor":
            self.gains[6 * f["leg"] + f["joint"]] *= 1 - (1 - f["left"]) * min(1, self._since() / f["over_s"])
        if f["kind"] == "bald_foot":
            # Two geoms that touch use the larger friction of the two, unless one has priority.
            foot = (self.l_foot, self.r_foot)[f["leg"]]
            self.model.geom_priority[foot], self.model.geom_friction[foot, 0] = 1, f["friction"]

    def tick(self, now, connected):
        f, s = self.fault, self._since()
        asked = self.u
        if s >= 0:
            self._recompute()
            if f["kind"] == "low_battery":
                cap = 1 - (1 - f["cap"]) * min(1, s / f["over_s"])
                self.u = [max(-cap, min(cap, v)) for v in asked]
        super().tick(now, connected)
        self.u = asked

    def obs(self):
        s = super().obs()
        if self.fault["kind"] == "bent_encoder" and self._since() >= 0:
            j = 6 * self.fault["leg"] + self.fault["joint"]
            s["q"][j] = round(s["q"][j] + math.radians(self.fault["degrees"]), 5)
        return s


def run(body, case, seed, log=None):
    if case in play.FAMILIES:
        return play.run(body, case, seed, log, 3)
    fault = draw(case, seed) if case in NEW else dict(kind="clean", at=1 << 40)
    before = play.LiveHumanoid, play.plan
    play.LiveHumanoid, play.plan = type("World", (Faulty,), {"fault": fault}), lambda family, r: []
    try:
        return play.run(body, case, seed, log, 3)
    finally:
        play.LiveHumanoid, play.plan = before


if __name__ == "__main__":
    a = sys.argv
    try:
        print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None)))
    except play.BodyError as err:
        print(json.dumps({"body_error": str(err)}))
