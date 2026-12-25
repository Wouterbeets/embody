"""Small reflexes that correct the aim by feel. Each is one object, called at every step with the path and what the body senses. It may move the hand (`path.shift`:
metres ahead, toward the working side, up), hold the clock (`path.wait`) or move it on. Touch is in newtons on: palm, thumb 1, thumb 2, middle 0, middle 1, index 0,
index 1. The palm and the fingers sit on the outer side of a thing, the thumb on the inner side.

    Rim      on the way down: one side lands on the rim, so go back up a little, move toward that side, and come down again
    Centre   while closing: only one side feels the thing, so move toward that side until both do
    Settle   while lowering: stop when the counter carries the thing, and go on down, at most 3 cm, while it doesn't yet

Each has an off switch: put its name in `OFF`.
"""
import os

OFF = set(os.environ.get("SENSES_OFF", "").split())


def sides(s):
    return float(s["touch"][1] + s["touch"][2]), float(s["touch"][0] + s["touch"][3:].sum())


class Rim:
    """Entry: the way down of a take, a push of `PUSH` or more on one side only. Exit: `TIMES` corrections, or the way down ends."""
    LEG, PUSH, STEP, BACK, TIMES = 2, 8., .012, .35, 2              # leg, N, m, s of the way taken back, times

    def __init__(self):
        self.times, self.until = 0, 0.

    def __call__(self, path, s):
        if path.leg != self.LEG or self.times >= self.TIMES or path.clock < self.until:
            return
        inner, outer = sides(s)
        if max(inner, outer) < self.PUSH or min(inner, outer) > .3 * max(inner, outer):
            return
        self.times += 1
        self.until = path.clock
        path.shift[1] += self.STEP * (1 if outer > inner else -1)
        path.clock = max(path.legs[self.LEG], path.clock - self.BACK)
        path.notes["rim"] = self.times


class Centre:
    """Entry: the closing leg of a take. Exit: it ends."""
    LEG, SPEED, LIMIT, LEAST = 3, .03, .02, 2.                      # leg, m/s, m, N

    def __init__(self):
        self.moved = 0.

    def __call__(self, path, s):
        if path.leg != self.LEG:
            return
        inner, outer = sides(s)
        if max(inner, outer) < self.LEAST or min(inner, outer) > self.LEAST:
            return
        step = self.SPEED * .01 * (1 if outer > inner else -1)
        if abs(self.moved + step) < self.LIMIT:
            self.moved += step
            path.shift[1] += step
        path.notes["centred_cm"] = round(100 * self.moved, 1)


class Settle:
    """When the counter carries the thing, the arm can't follow its plan down any more: the hand stays above it. That gap is the feeling used here.
    Entry: the lowering leg of a put. Exit: the hand is `GAP` above its plan, or it went `DEEPER` below the plan without a gap."""
    LEG, GAP, NONE, DEEPER, SPEED = 2, .045, .015, .03, .06         # leg, m, m, m, m/s

    def __init__(self):
        self.felt = False

    def __call__(self, path, s):
        if path.leg != self.LEG or self.felt:
            return
        end, gap = path.legs[self.LEG + 1] - .02, float((path.at(s) - path.want[1:4] - path.shift)[2])
        if gap > self.GAP and path.clock > path.legs[self.LEG] + .3:
            self.felt = True                                        # press no harder: the plan ends where the hand is, less the gap that carries the weight
            path.shift[2] += path.want[3] - path.goal(self.LEG + 1)[2]
            path.clock = end
            path.notes["counter_felt"] = True
        elif path.clock >= end and gap < self.NONE and path.shift[2] > -self.DEEPER:
            path.shift[2] -= self.SPEED * .01
            path.wait = True
            path.notes["deeper_cm"] = round(-100 * path.shift[2], 1)


def for_pull(on):
    return []


def for_take(on, t):
    return [r() for n, r in (("rim", Rim), ("centre", Centre)) if on and n not in OFF]


def for_put(on, t):
    return [r() for n, r in (("settle", Settle),) if on and n not in OFF]
