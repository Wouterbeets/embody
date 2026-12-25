#!/usr/bin/env python3
"""Four more faults no body has met, on version 3 of the walker's track, and Q25's four beside them.

    faults.py BODY CASE SEED [LOG]      CASE: a fault below, one of Q25's, a family of the track, or `clean`

Like the track's own faults they start at 10 to 16 s and stay. The body isn't told, and the log never names them.
"""
import importlib.util
import json
import random
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("q25_faults", HERE.parent / "Q25-how-patchable/faults.py")
old = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(old)
play, HZ = old.play, old.HZ
SIZES = json.loads((HERE / "faults.json").read_text())
NEW = tuple(SIZES)


def draw(case, seed):
    """When it starts and which leg or side it hits. A generator of its own, so the route and the noise stay the track's."""
    r = random.Random(f"q35:{case}:{seed}")
    return dict(SIZES[case], kind=case, at=int(r.uniform(10, 16) * HZ), leg=r.choice((0, 1)))


class Faulty(play.LiveHumanoid):
    fault = None
    started = False

    def tick(self, now, connected):
        f, asked = self.fault, self.u
        if self.t >= f["at"]:
            side = 1 - 2 * f["leg"]
            if not self.started:
                self.started = True
                self.queue = deque(maxlen=1 + int(f.get("late_ms", 0) * HZ / 1000))
                if f["kind"] == "gritty_knee":
                    self.model.dof_frictionloss[6 + 6 * f["leg"] + 3] = f["friction_nm"]
                if f["kind"] == "side_load":
                    self.model.body_ipos[self.torso_id, 1] += side * f["shift_m"]
            if f["kind"] == "wind":
                self.push, self.push_until = (0.0, side * f["newton"]), self.t + 1
            if f["kind"] == "slow_leg":
                at = 6 * f["leg"]
                self.queue.append(asked[at:at + 6])
                self.u = [*asked[:at], *self.queue[0], *asked[at + 6:]]
        super().tick(now, connected)
        self.u = asked


def run(body, case, seed, log=None):
    if case not in NEW:
        return old.run(body, case, seed, log)
    before = play.LiveHumanoid, play.plan
    play.LiveHumanoid, play.plan = type("World", (Faulty,), {"fault": draw(case, seed)}), lambda family, r: []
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
