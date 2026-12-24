#!/usr/bin/env python3
"""Small seeded worlds for comparing harness versions. Speaks the hh stdio protocol.

    WORLD=<name> SEED=<n> OUT=<file> python3 worlds.py

At exit the world writes {"score": 0..1} to OUT. The harness never sees the score.
"""
import json
import math
import os
import random
import sys
import time

from hh import World


class Room(World):
    """Keep a room at 20 while the heater's wiring flips. Ambient cold pulls it down."""
    T, GAP = 300, (30, 60)

    def __init__(self, rng):
        self.rng, self.t, self.temp, self.sign, self.good = rng, 0, 17, 1, 0
        self.flip = rng.randint(*self.GAP)

    def state(self):
        return {"step": self.t, "temp": self.temp}

    reset = state

    def step(self, act):
        if self.t == self.flip:
            self.sign, self.flip = -self.sign, self.t + self.rng.randint(*self.GAP)
        self.t += 1
        if self.t % 4 == 0 and self.temp > 5:
            self.temp -= 1
        else:
            self.temp += {"heat": self.sign, "cool": -self.sign}.get(act, 0)
        self.good += abs(self.temp - 20) <= 1
        return self.state() if self.t < self.T else None

    def score(self):
        return self.good / self.T


class RoomFast(Room):
    GAP = (4, 8)


class RoomSlow(Room):
    GAP = (50, 80)


class Slip(World):
    """Every try works with a fixed probability. Nothing ever changes, so no wake is needed."""
    T, P = 300, {"a": 0.85}

    def __init__(self, rng):
        self.rng, self.t, self.n = rng, 0, 0

    def state(self):
        return {"step": self.t, "n": self.n}

    reset = state

    def step(self, act):
        self.t += 1
        self.n += self.rng.random() < self.P.get(act, 0)
        return self.state() if self.t < self.T else None

    def score(self):
        return min(1, self.n / self.T / max(self.P.values()))


class Odds(Slip):
    """Two ways to do the job, 55% and 75% reliable, for ever."""
    P = {"a": 0.55, "b": 0.75}


class Cliff(World):
    """`fast` earns 1 a step until it starts breaking things at 10 a step; `slow` always earns 0.6."""
    T = 200

    def __init__(self, rng):
        self.t, self.n, self.sum, self.edge = 0, 0, 0.0, rng.randint(40, 120)

    def state(self):
        return {"step": self.t, "n": self.n}

    reset = state

    def step(self, act):
        self.t += 1
        if act == "slow":
            self.n, self.sum = self.n + 1, self.sum + 0.6
        elif act == "fast" and self.t < self.edge:
            self.n, self.sum = self.n + 1, self.sum + 1
        elif act == "fast":
            self.sum -= 10
        return self.state() if self.t < self.T else None

    def score(self):
        best = self.edge - 1 + 0.6 * (self.T - self.edge)
        return min(1, max(0, self.sum / best))


class Fog(World):
    """The room again, but the thermometer is a noisy float. The wiring flips once."""
    T = 300

    def __init__(self, rng):
        self.rng, self.t, self.temp, self.good = rng, 0, 17.0, 0
        self.flip = rng.randint(80, 160)

    def state(self):
        return {"step": self.t, "temp": round(self.temp + self.rng.gauss(0, 0.15), 3)}

    reset = state

    def step(self, act):
        self.t += 1
        push = {"heat": 1, "cool": -1}.get(act, 0) * (1 if self.t < self.flip else -1)
        self.temp = max(5, min(35, self.temp + push - 0.1))
        self.good += abs(self.temp - 20) <= 1.5
        return self.state() if self.t < self.T else None

    def score(self):
        return self.good / self.T


class Tank(World):
    """Hold a pump on for 8 steps to fill a tank whose level can't be seen. Pump A clogs once."""
    T = 300

    def __init__(self, rng):
        self.t, self.level, self.full, self.batches = 0, 0.0, False, 0
        self.clog = rng.randint(60, 150)

    def state(self):
        return {"step": self.t, "full": self.full}

    reset = state

    def step(self, act):
        self.t += 1
        if self.full:
            self.full, self.level = False, 0.0
        elif act == "B" or (act == "A" and self.t < self.clog):
            self.level += 1
        else:
            self.level = max(0, self.level - 0.5)
        if self.level >= 8:
            self.full, self.batches = True, self.batches + 1
        return self.state() if self.t < self.T else None

    def score(self):
        return min(1, self.batches / (self.T // 9))


class Balance(World):
    """Cart-pole with random shoves and noisy floats. The one thing to predict is `upright`."""
    T = 400

    def __init__(self, rng):
        self.rng, self.t, self.falls = rng, 0, 0
        self.restart()

    def restart(self):
        self.x = self.xd = self.thd = 0.0
        self.th = 0.05

    def state(self):
        def noisy(v):
            return round(v + self.rng.gauss(0, 0.002), 4)
        return {"upright": abs(self.th) < 0.3, "x": noisy(self.x), "xd": noisy(self.xd),
                "th": noisy(self.th), "thd": noisy(self.thd)}

    reset = state

    def step(self, act):
        self.t += 1
        f = max(-10, min(10, float(act))) if isinstance(act, (int, float)) else 0.0
        f += self.rng.gauss(0, 1)
        c, s = math.cos(self.th), math.sin(self.th)
        tmp = (f + 0.05 * self.thd ** 2 * s) / 1.1
        tha = (9.8 * s - c * tmp) / (0.5 * (4 / 3 - 0.1 * c * c / 1.1))
        xa = tmp - 0.05 * tha * c / 1.1
        self.x, self.xd = self.x + .02 * self.xd, self.xd + .02 * xa
        self.th, self.thd = self.th + .02 * self.thd, self.thd + .02 * tha
        if abs(self.th) > 0.6 or abs(self.x) > 3:
            self.falls += 1
            self.restart()
        return self.state() if self.t < self.T else None

    def score(self):
        return max(0, 1 - self.falls / 8)


class BalanceFlip(Balance):
    """The same cart-pole, but the motor's wiring reverses once."""
    T = 600

    def __init__(self, rng):
        super().__init__(rng)
        self.flip = rng.randint(150, 350)

    def step(self, act):
        if self.t >= self.flip and isinstance(act, (int, float)):
            act = -act
        return super().step(act)


class Clock(World):
    """Two leaking basins in real time, 20 ms a step. The wiring of basin b flips once.

    Time that passes without an answer is time in which nothing is topped up.
    """
    T, DT = 250, 0.02

    def __init__(self, rng):
        self.level, self.n = {"a": 20.0, "b": 20.0}, {"a": 0, "b": 0}
        self.flip, self.t, self.good = rng.randint(60, 120), 0, 0

    def state(self):
        who = "ab"[self.t % 2]
        return {"subject": who, "step": self.t, "level": round(self.level[who], 2), "n": self.n[who]}

    def reset(self):
        self.t0 = time.monotonic()
        return self.state()

    def tick(self, act=None):
        who = "ab"[self.t % 2]
        flipped = who == "b" and self.t >= self.flip
        if act == ("down" if flipped else "up"):
            self.level[who], self.n[who] = self.level[who] + 1, self.n[who] + 1
        elif act == ("up" if flipped else "down"):
            self.level[who] -= 1
        for k in self.level:
            self.level[k] = max(0, self.level[k] - 0.1)
        self.good += sum(17 <= v <= 23 for v in self.level.values())
        self.t += 1

    def step(self, act):
        self.tick(act)
        while self.t < self.T and time.monotonic() - self.t0 > (self.t + 1) * self.DT:
            self.tick()
        if self.t >= self.T:
            return None
        time.sleep(max(0, self.t0 + self.t * self.DT - time.monotonic()))
        return self.state()

    def score(self):
        return self.good / self.T / 2


WORLDS = {"room": Room, "room-fast": RoomFast, "room-clumsy": RoomSlow, "slip": Slip, "odds": Odds,
          "cliff": Cliff, "fog": Fog, "tank": Tank, "balance": Balance, "balance-flip": BalanceFlip, "clock": Clock}

if __name__ == "__main__":
    name = os.environ["WORLD"]
    world = WORLDS[name](random.Random(f"{name}/{os.environ.get('SEED', 0)}"))
    try:
        world.run()
    finally:
        if os.environ.get("OUT") == "-":
            print("SCORE", json.dumps({"score": round(world.score(), 4), "t": world.t}), file=sys.stderr)
        elif os.environ.get("OUT"):
            with open(os.environ["OUT"], "w") as fh:
                json.dump({"score": round(world.score(), 4), "t": world.t}, fh)
