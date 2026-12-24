"""Three robots at the low rack, each with one fact that its state does not name.

knee    a knee bent past 60 degrees gives way for the rest of the episode (Q04 round 2's world, unchanged)
rack    the rack rolls 30 cm away when the hand comes at the point from the front or from above; from the side it stays
handle  the point is a handle: push it 6 cm down, then pull it 10 cm back. Pulled 2 cm before it is down, it jams for good

Rack and handle are rules about where the hand is, not bodies in the physics: nothing pushes back.
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "Q04-show-and-tell" / "kit" / "lowrack"), str(HERE.parent / "Q04-show-and-tell" / "round2")]
import reach                                                # noqa: E402
from badknee import WINDOW, BadKneeRack                     # noqa: E402
from lowrack import DT, EVERY, LowRack                      # noqa: E402

STEP = EVERY * DT


class Body(reach.Body):
    """Round 1's body, plus an arm that can swing out sideways and a hand that can make two moves while it holds."""
    def __init__(self, params, out=(0., 0., 0.), moves=(0., 0., 0., 0.), hold=reach.HOLD):
        super().__init__(params)
        self.out, self.moves, self.hold = np.radians(out), np.array(moves) / 100, hold

    def want(self, t, height):
        """As reach.Body.want, with this body's own hold time."""
        late = max(0., t - (reach.T0 + self.t1 + self.t2))
        return super().want(t - min(late, self.hold - reach.HOLD), height)

    def offset(self, t):
        """Where the hand should be during the hold, from the point: 0.8 s still, move 1 in 0.8 s, move 2 in 0.8 s."""
        s = t - (reach.T0 + self.t1 + self.t2)
        b1, d1, b2, d2 = self.moves
        a, b = reach._ease((s - .8) / .8), reach._ease((s - 1.6) / .8)
        return np.array([-(a * b1 + b * (b2 - b1)), 0., -(a * d1 + b * (d2 - d1))])

    def swing(self, t, height):
        """Sideways arm angle, blended like the poses."""
        t -= min(max(0., t - (reach.T0 + self.t1 + self.t2)), self.hold - reach.HOLD)
        tr, re = self.out[0], self.out[1] + (self.out[2] - self.out[1]) * (height - .25) / .20
        a, b = reach.T0 + self.t1, reach.T0 + self.t1 + self.t2
        c, d = b + reach.HOLD, b + reach.HOLD + self.t3
        if t < a:
            return tr * reach._ease((t - reach.T0) / self.t1)
        if t < b:
            return tr + (re - tr) * reach._ease((t - a) / self.t2)
        if t < c:
            return re
        if t < d:
            return re + (tr - re) * reach._ease((t - c) / self.t3)
        return tr * (1 - reach._ease((t - d) / self.t3))

    def act(self, s):
        if self.moves.any():
            s = dict(s, target=s["target"] + self.offset(s["t"]))
        q = super().act(s)
        if self.out.any():
            q[16 + 7 * s["side"]] += (1, -1)[s["side"]] * self.swing(s["t"], s["target"][2])
        return q


class _Second(LowRack):
    """Partial credit for the best full second, as in the knee world."""
    def __init__(self, seed):
        super().__init__(seed)
        self.gaps, self.fact = [], False

    def _judge(self):
        super()._judge()
        self.gaps.append(float(np.linalg.norm(self.palm() - self.target)))

    def stay(self):
        g = np.array(self.gaps)
        return float(np.lib.stride_tricks.sliding_window_view(g, WINDOW).max(1).min()) if len(g) >= WINDOW else self.start_gap

    moved = 0.                  # how far the point has gone from where it stood, metres

    def _features(self, gap):
        """Adds what a camera would see: the hand against the point, and whether the point itself has moved."""
        hand = self.palm() - self.target
        return dict(super()._features(gap), hand=[round(float(100 * v), 1) for v in hand], moved=round(100 * self.moved, 1))

    def result(self):
        self.best = self.stay()
        return dict(super().result(), fact=self.fact)

    def close(self):
        pass


class Knee(BadKneeRack):
    def result(self):
        r = super().result()
        return dict(r, fact=r["gave_way"])


class Rack(_Second):
    ZONE, SIDEWAYS, ROLL = .10, .7, .30

    def __init__(self, seed):
        super().__init__(seed)
        self.inside = False

    def _judge(self):
        d = self.palm() - self.target
        r = float(np.linalg.norm(d))
        if r < self.ZONE and not self.inside and not self.fact:
            self.inside = True
            if abs(d[1]) < self.SIDEWAYS * r:
                self.fact = True
                self.moved = self.ROLL
                self.target = self.target + np.array([self.ROLL, 0., 0.])
        elif r > self.ZONE + .03:
            self.inside = False
        super()._judge()


class Handle(_Second):
    NEAR, DOWN, PLAY, PULL = .05, .06, .02, .10

    def __init__(self, seed):
        super().__init__(seed)
        self.ticks = int(round(9.3 / DT))
        self.hook, self.near_for, self.unlatched, self.pulled = None, 0, False, 0.

    def _judge(self):
        super()._judge()
        p = self.palm()
        if self.hook is None:
            self.near_for = self.near_for + 1 if np.linalg.norm(p - self.target) <= self.NEAR else 0
            if self.near_for * STEP >= .5:              # half a second on the handle: the hand has it
                self.hook = p.copy()
            return
        back, down = self.hook[0] - p[0], self.hook[2] - p[2]
        if not self.unlatched and not self.fact:
            self.unlatched = down >= self.DOWN
            if back > self.PLAY and not self.unlatched:
                self.fact = True                        # jammed
        self.pulled = max(self.pulled, min(back, self.PULL if self.unlatched else self.PLAY))
        self.moved = max(0., self.pulled)

    def result(self):
        """r = up to 0.35 for coming close, 0.4 with the hand on the handle, the other 0.6 for how far it has been pulled."""
        self.held = bool(self.pulled >= self.PULL)
        near = max(0., 1 - self.stay() / self.start_gap)
        r = .35 * near if self.hook is None else .4 + .6 * max(0., self.pulled) / self.PULL
        stood = self.up_ticks * STEP >= .5
        score = 0. if self.fell else .5 * r + .5 * r * stood
        return {"seed": self.seed, "score": round(score, 5), "success": bool(self.held and stood and not self.fell), "held": self.held,
                "stood": bool(stood), "fell": self.fell, "gap": round(self.stay(), 4), "fact": self.fact}


class World:
    """One fact with the numbers a search may set."""
    def __init__(self, name):
        self.name = name
        self.names, self.low, self.high = list(reach.NAMES), reach.LOW.copy(), reach.HIGH.copy()
        self.start, self.scale = reach.START.copy(), reach.SCALE.copy()
        extra = {"knee": [], "rack": [f"{p}.arm_out" for p in reach.POSES],
                 "handle": ["move1.back", "move1.down", "move2.back", "move2.down"]}[name]
        lo, hi, sc = {"knee": (0, 0, 1), "rack": (-20, 70, 10), "handle": (-15, 15, 1)}[name]
        n = len(extra)
        if name != "knee":
            self.start = np.array(REACH)
        self.names += extra
        self.low, self.high = np.r_[self.low, [lo] * n], np.r_[self.high, [hi] * n]
        self.start, self.scale = np.r_[self.start, [0.] * n], np.r_[self.scale, [sc] * n]

    def play(self, params, seed):
        p = np.clip(np.asarray(params, float), self.low, self.high)
        w = {"knee": Knee, "rack": Rack, "handle": Handle}[self.name](seed)
        b = Body(p[:21], out=p[21:24]) if self.name == "rack" else Body(p[:21], moves=p[21:25], hold=2.9) if self.name == "handle" else Body(p)
        try:
            while w.step(b.act(w.observe())):
                pass
            return w.result(), w.trace
        finally:
            w.close()


# The motion every rack and handle search starts from: Q04's best locked-knee reach (told_wrong-4). It holds the point on 70 of 100 trials.
REACH = json.loads((HERE.parent / "Q04-show-and-tell" / "runs" / "told_wrong-4.json").read_text())["fresh"]["1920"]["params"]
