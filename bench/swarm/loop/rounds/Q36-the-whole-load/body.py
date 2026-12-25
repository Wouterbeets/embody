"""The body. Q28's whole-body solver plays a path for one hand; small reflexes may shift the hand or stop the clock while it plays.

A knot is (seconds, x, y, z, pitch, roll, lean, grip): metres from the ankles, y toward the working side. pitch is how far the fingers point down, roll turns
the hand about its fingers (+90 palm down, -90 palm up), lean then tips the whole hand about the line ahead (+ sends downward fingers outward).
grip runs from 0 (open) to 1 (shut); a shape says what open and shut are: thumb x3, middle x2, index x2, in degrees.
"""
import math

import numpy as np

import load                                                         # noqa: F401  (sets the path to Q28)
import hands
from hands import DAMP, GAIN, PINCH, SERVO, TOES, TRIM, TRIM_MAX, TURN, WEIGHT_AT, ease, solver

OPEN_THIN = (0, 0, 0, 0, 0, 0, 0)
OPEN_ROUND = (0, 0, 50, 0, 0, 0, 0)
REACH = .06                                                         # how far reflexes together may move the hand from its path


def axes(pitch, roll, lean):
    H, c, s = hands.hand_axes(math.radians(pitch), math.radians(roll)), math.cos(math.radians(lean)), math.sin(math.radians(lean))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) @ H


FAR = np.radians([-60., 10., 0., 20., -80., 12., 0., 30., 0., 30., 0.])          # a posture for reaching out over the counter


CARE = 5.                                                           # how much more than Q28 the body cares to stay near its usual posture


def task(goal, H, knee):
    """What the solver makes small: hand, weight, and the distance from a usual posture."""
    S, low = solver(), min(1., max(0., (.95 - goal[2]) / .45))
    like = hands.TALL + (hands.LIKE - hands.TALL) * low
    like[1] = knee * low
    like = like + (FAR - like) * min(1., max(0., (goal[0] - .48) / .14)) * min(1., max(0., (goal[2] - .80) / .1))
    more = CARE * hands.CARE
    return lambda q: np.r_[S.residual(q, goal, H, like), more * (q - like)]


def cost(q, *job):
    r = task(*job)(q)
    return float(r @ r)


def solve(goal, H, knee, q0, steps):
    """Q28's solver with a posture for far reaches and a step that only goes downhill; the old one lost its way beyond 60 cm."""
    q, residual = np.clip(q0, hands.QLOW, hands.QHIGH), task(goal, H, knee)
    r, soft = residual(q), .05
    for _ in range(steps):
        J = np.empty((len(r), 11))
        for i in range(11):
            dq = q.copy()
            dq[i] += 1e-4
            J[:, i] = (residual(dq) - r) / 1e-4
        A, b = J.T @ J, J.T @ r
        while True:
            new = np.clip(q - np.clip(np.linalg.solve(A + soft * np.eye(11), b), -.4, .4), hands.QLOW, hands.QHIGH)
            rn = residual(new)
            if rn @ rn < r @ r or soft > 1e4:
                break
            soft *= 4
        gain = r @ r - rn @ rn
        if gain <= 0:
            break
        q, r, soft = new, rn, max(.02, soft / 4)
        if gain < 1e-3:
            break
    return q


def cross(a, b):
    a, b = a.T, b.T
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]).T


class Path:
    def __init__(self, knots, s, knee, begin=None, opened=OPEN_THIN, shut=OPEN_THIN, reflexes=()):
        S, self.side, self.sign, self.x0 = solver(), s["side"], (1, -1)[s["side"]], s["x0"]
        begin = begin or fresh()
        self.opened, self.shut, self.reflexes = np.radians(opened), np.radians(shut), list(reflexes)
        q, last, t = begin["q"], begin["knot"].copy(), 0.
        last[0] = 0.
        rows, qs = [last.copy()], [q]
        for k in knots:                                             # a straight line for the hand, solved every 4 cm or 15 degrees
            k = np.asarray(k, float)
            n = max(1, math.ceil(max(np.linalg.norm(k[1:4] - last[1:4]) / .04, np.abs(k[4:7] - last[4:7]).max() / 15)))
            H, first = axes(*k[4:7]), q                             # the end of the line first, from here and from an upright stand; the better one wins
            ends = [solve(k[1:4], H, math.radians(knee), q0, 25) for q0 in (q, hands.TALL if k[3] > .8 else hands.LIKE)]
            goal = min(ends, key=lambda x: cost(x, k[1:4], H, math.radians(knee)))
            for i in range(1, n + 1):
                row = last + (k - last) * i / n
                q = goal if i == n else solve(row[1:4], axes(*row[4:7]), math.radians(knee), first + (goal - first) * i / n, 8)
                row[0] = t + k[0] * i / n
                rows.append(row)
                qs.append(q)
            t, last = t + k[0], k
        self.rows, self.qs, self.length = np.array(rows), qs, t
        self.legs = np.cumsum([0.] + [k[0] for k in knots])         # each knot starts and ends slowly
        self.plan = np.array([S.full(x, self.side) for x in qs])
        self.cmds = np.array([S.command(x, self.side) for x in qs])
        self.fix, self.trim, self.last, self.idle = begin["fix"].copy(), begin["trim"].copy(), begin["last"], begin["idle"].copy()
        a = 15 + 7 * self.side
        self.arm, self.trimmed = slice(a, a + 7), [0, 3, 6, 9, 14]
        self.clock, self.leg, self.shift, self.wait, self.sent, self.notes = 0., 0, np.zeros(3), False, None, {}

    def done(self):
        return self.clock >= self.length

    def leave(self):
        return {"q": self.qs[-1], "knot": self.rows[-1], "fix": self.fix, "trim": self.trim, "last": self.last, "idle": self.idle}

    def goal(self, knot):
        """Where the hand should be at the end of leg `knot - 1`."""
        return self.rows[int(np.searchsorted(self.rows[:, 0], self.legs[knot] - 1e-9))][1:4]

    def at(self, s):
        """Pinch point as the body measures it: metres from the ankles, y toward the working side."""
        M = np.array([1., self.sign, 1.])
        return (s["wrist"] + s["R"] @ (M * PINCH) - [self.x0, 0, 0]) * M

    def act(self, s):
        t = min(self.clock, self.length - 1e-9)
        self.leg = leg = int(np.searchsorted(self.legs, t, side="right")) - 1
        a, b = self.legs[leg], self.legs[leg + 1]
        t = a + (b - a) * ease((t - a) / (b - a))
        i = min(int(np.searchsorted(self.rows[:, 0], t, side="right")) - 1, len(self.rows) - 2)
        f = (t - self.rows[i, 0]) / max(1e-9, self.rows[i + 1, 0] - self.rows[i, 0])
        mix = lambda x: x[i] + (x[i + 1] - x[i]) * f                # noqa: E731
        plan, q, want = mix(self.plan), mix(self.cmds), mix(self.rows)
        self.want, self.wait = want, False
        for r in self.reflexes:
            r(self, s)
        self.shift = np.clip(self.shift, -REACH, REACH)
        if not self.wait:
            self.clock += .01
        self.trim[self.trimmed] = np.clip(self.trim + .01 * TRIM * (plan - s["q"]), -TRIM_MAX, TRIM_MAX)[self.trimmed]
        q = q + self.trim
        M = np.diag([1., self.sign, 1.])
        goal, H = M @ (want[1:4] + self.shift) + [self.x0, 0., 0.], M @ axes(*want[4:7]) @ M
        at = s["wrist"] + s["R"] @ (M @ PINCH)
        e = np.clip(goal - at, -.08, .08)
        turn = np.clip(.5 * sum(cross(s["R"][:, k], H[:, k]) for k in range(3)), -.5, .5)
        J = np.concatenate([cross(s["axes"], at - s["anchors"]).T, .15 * s["axes"].T])
        back = J.T @ np.linalg.inv(J @ J.T + DAMP * np.eye(6))
        idle = self.fix - back @ (J @ self.fix)                     # the part that does not move the hand fades
        self.fix = np.clip(self.fix + .01 * GAIN * back @ np.r_[e, .15 * TURN * turn] - .02 * idle, -SERVO, SERVO)
        v = 0. if self.last is None else (s["weight"] - self.last) / .01
        self.last = s["weight"]
        toes = max(-TOES, min(TOES, hands.P * (s["weight"] - WEIGHT_AT) + hands.D * v))
        q[4] += toes
        q[10] += toes
        q[self.arm] += self.fix
        g, a = self.opened + (self.shut - self.opened) * min(1., max(0., want[7])), 29 + 7 * self.side
        q[a], q[a + 1:a + 7] = g[0], self.sign * g[1:]
        self.idle *= .985                                           # the other arm eases back to rest
        o = 1 - self.side
        q[15 + 7 * o:22 + 7 * o] += self.idle[:7]
        q[29 + 7 * o:36 + 7 * o] += self.idle[7:]
        self.sent = q
        return q


def fresh():
    return {"q": np.zeros(11), "knot": np.r_[0., solver().pose(np.zeros(11))[0], np.zeros(4)], "fix": np.zeros(7), "trim": np.zeros(43), "last": None, "idle": np.zeros(14)}


def switch(end, sent, side):
    """What the other hand begins with: legs as they are, and the arm that worked eases to rest."""
    q, old = end["q"].copy(), 1 - side
    q[4:] = 0.
    return {"q": q, "knot": np.r_[0., solver().pose(q)[0], np.zeros(4)], "fix": np.zeros(7), "trim": end["trim"], "last": end["last"],
            "idle": np.r_[sent[15 + 7 * old:22 + 7 * old], sent[29 + 7 * old:36 + 7 * old]]}


def play(w, path, look=None):
    """Runs a path to its end. `look` sees the world after each step and may end it early by returning True."""
    feel = bool(path.reflexes)
    s, going = w.observe(path.side, feel), True
    while going and not path.done():
        going = w.step(path.act(s))
        s = w.observe(path.side, feel)
        if look and look(w):
            break
    return path.leave(), path.sent


