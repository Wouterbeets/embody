"""Three stages of one job. Each is a path with a few numbers for the search to set, a way to begin, and a score.

    pull   standing            -> rack at its stop, hand open above the bar
    lift   (end of pull)       -> standing, the plate held upright in front of the chest
    put    (end of lift)       -> plate flat and still on the counter, hand away, standing

Distances in cm, angles in degrees, times in seconds.
"""
import math

import numpy as np

import hands
from washer import COUNTER_EDGE, COUNTER_TOP, PLATE_R, PLATE_T, Washer

#            name          low   high  start  one search unit
KNOBS = {
    "pull": [("past", -8, 8, 0, 1.5), ("down", -8, 8, 0, 1.5), ("pitch", 10, 85, 30, 8), ("roll", -100, 100, 0, 20), ("pull", 0, 30, 10, 3),
             ("knee", 0, 90, 20, 8), ("t_down", 1.2, 3., 2.2, .2), ("t_pull", .6, 2.5, 1.2, .2)],
    "lift": [("depth", -2, 8, 1, 1), ("pitch", 20, 85, 45, 8), ("roll", -100, 100, 0, 20), ("up", 0, 25, 5, 3), ("back", -5, 25, 0, 3),
             ("knee", 0, 90, 20, 8), ("t_squeeze", .2, 1.2, .3, .15), ("t_up", .5, 2., 1., .15), ("t_rise", 1., 3.5, 1.8, .2)],
    "put": [("roll", -100, 100, 0, 20), ("reach", -15, 10, -10, 2), ("height", -3, 10, 4, 1), ("pitch", -20, 40, 0, 6), ("t_over", .8, 2.5, 1.4, .2),
            ("t_lower", .4, 2., .8, .2), ("t_wait", 0, 1., .1, .15), ("back", 0, 22, 5, 3), ("knee", 0, 90, 20, 8)],
}
HAND = {        # found by hand before any search; it also makes the states in which `lift` and `put` begin
    "pull": dict(past=0, down=0, pitch=60, roll=90, pull=21.5, knee=20, t_down=2.3, t_pull=1.4),
    "lift": dict(depth=4.8, pitch=66, roll=0, up=17, back=17, knee=20, t_squeeze=.7, t_up=1., t_rise=2.2),
    "put": dict(roll=90, reach=-2, height=0, pitch=0, t_over=1.4, t_lower=1., t_wait=.4, back=14, knee=20),
}
ORDER = ("pull", "lift", "put")
CARRY = (.42, .16, 1.0)                 # where the hand holds the plate between `lift` and `put`


def knots(stage, p, s):
    """The path: (seconds, x, y, z, pitch, roll, grip) in metres from the ankles, y toward the working side."""
    if stage == "pull":
        x, y, z = s["bar"][0] - s["x0"] + p["past"] / 100, .12, s["bar"][2] - p["down"] / 100
        end, a = x - p["pull"] / 100, (p["pitch"], p["roll"])
        return [(.7 * p["t_down"], x, y, z + .12, *a, 0), (.3 * p["t_down"], x, y, z, *a, 0), (.4, x, y, z, *a, 1), (p["t_pull"], end, y, z, *a, 1),
                (.3, end, y, z, *a, 0), (.6, end, y, z + .16, *a, 0)]
    if stage == "lift":
        q = s["plate"]
        x, y, rim = q[0] - s["x0"], abs(q[1]), q[2] + PLATE_R
        z, a, up, back = rim - p["depth"] / 100, (p["pitch"], p["roll"]), p["up"] / 100, p["back"] / 100
        return [(.9, x, y, rim + .12, *a, 0), (.8, x, y, z, *a, 0), (p["t_squeeze"], x, y, z, *a, 1), (p["t_up"], x, y, z + up, *a, 1),
                (.8, x - back, y, z + up + .02, *a, 1), (p["t_rise"], *CARRY, 10, 0, 1), (.5, *CARRY, 10, 0, 1)]
    x, y, z = COUNTER_EDGE + p["reach"] / 100, CARRY[1], COUNTER_TOP + PLATE_T + p["height"] / 100
    a, out = (p["pitch"], p["roll"]), x - p["back"] / 100
    return [(1.4, CARRY[0] + .03, y, 1.05, 5, p["roll"], 1), (p["t_over"], x, y, z + .075, *a, 1), (p["t_lower"], x, y, z, *a, 1), (.05 + p["t_wait"], x, y, z, *a, 1),
            (.5, x, y, z, *a, 0), (1., out, y, z, *a, 0), (1.2, .36, y, 1., 0, 0, 0), (.5, .36, y, 1., 0, 0, 0)]


class Judge:
    """Scores one stage from what happened in the world; the body never sees it."""
    def __init__(self, stage, w):
        self.stage, self.w, self.z0 = stage, w, float(w.d.xpos[w.plate][2])
        self.high, self.gap0, self.near = 0., None, None

    def height(self):
        return min(1., max(0., (float(self.w.d.xpos[self.w.plate][2]) - self.z0) / (.90 - self.z0)))

    def gap(self):
        p = self.w.d.xpos[self.w.plate]
        return float(np.hypot(max(0., COUNTER_EDGE + .02 - (p[0] - self.w.x0)), p[2] - COUNTER_TOP - PLATE_T))

    def watch(self):
        w = self.w
        if self.stage == "lift" and w.touching(w.plate, w.fingers):
            self.high = max(self.high, self.height())
        if self.stage == "put":
            g = self.gap()
            self.gap0 = self.gap0 or max(g, .01)
            self.near = min(self.near or g, g)

    def result(self):
        w, d = self.w, self.w.d
        plates = [d.xpos[p] for p in w.plates]
        rack_x = w.x0 + w.trial["bar"] - w.out()
        inside = [bool(abs(p[0] - rack_x - .17) < .2 and abs(p[2] - w.trial["floor"] - .115) < .04) for p in plates]
        on_counter = bool(plates[w.lane][2] > COUNTER_TOP - .01 and w.touching(w.plate, {w.counter}))
        held = w.touching(w.plate, w.fingers)
        others = all(x for i, x in enumerate(inside) if i != w.lane)
        dropped = not (inside[w.lane] or on_counter or held)
        if self.stage == "pull":
            free, share = not w.touching(w.rack, w.fingers), min(1., w.out() / .19)
            good = w.out() >= .19 and all(inside) and free
            score = .7 * share + .3 * good
        elif self.stage == "lift":
            good = held and self.height() > .95 and w.standing() and others and not w.touching(w.rack, {w.plate})
            score = .3 * self.high + .3 * self.height() * held + .4 * good
        else:
            still = float(np.abs(w.d.cvel[w.plate]).max()) < .05
            flat = w.plate_tilt() < 5
            good = on_counter and flat and still and not held and w.standing() and others
            score = .3 * max(0., 1 - self.near / self.gap0) + .3 * on_counter * (1 - w.plate_tilt() / 90) + .4 * good
        if w.fell or w.broke:
            good, score = False, 0.
        return {"score": round(float(score), 4), "success": bool(good), "fell": w.fell, "broke": w.broke, "dropped": bool(dropped), "why": w.why,
                "out": round(w.out(), 3), "plate": [round(float(v), 3) for v in plates[w.lane] - [w.x0, 0, 0]], "tilt": round(w.plate_tilt(), 1), "held": bool(held)}


def play(w, stage, p, begin, look=None):
    """Runs one stage in a world that is already in its opening state. Returns the result and what the next stage needs."""
    s, j = w.observe(), Judge(stage, w)
    f = hands.Follow(knots(stage, p, s), s, p["knee"], begin)
    going = True
    while going and not f.done(s):
        going = w.step(f.act(s))
        s = w.observe()
        j.watch()
        if look:
            look(w, stage)
    return j.result(), f.leave()


def chain(seed, params, look=None):
    """All three stages in one go, from standing. A stage that fails ends it."""
    w, begin, out = Washer(seed), None, {}
    for st in ORDER:
        out[st], begin = play(w, st, params[st], begin, look)
        if not out[st]["success"]:
            break
    return out


def named(stage, v):
    return {k[0]: float(x) for k, x in zip(KNOBS[stage], v)}


def bounds(stage):
    a = np.array([k[1:] for k in KNOBS[stage]], float)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]                       # low, high, start, unit


START = {st: named(st, bounds(st)[2]) for st in ORDER}
