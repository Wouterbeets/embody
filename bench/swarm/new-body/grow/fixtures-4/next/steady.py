"""Two arms at once under a trunk that is told where to be, and what plans for two hands share (microwave.py, mw_button.py)."""
import math

import numpy as np

from arms import ARM, DT, SIGN, TAU, WAIST, Arms, rot_log

CURL = 0.30
MIDDLE = (0.114 + 0.098 * math.cos(CURL), -0.005 + 0.098 * math.sin(CURL), -0.0285)      # tip of the middle finger, curled in a little: with the hand raised it runs lower and further ahead than the index
_L = lambda *q: {"l": np.array(q, float), "r": np.array(q, float) * (1, -1, -1, 1, -1, 1, -1)}
BEHIND, BACK = _L(1.2, 0.10, 0.0, 0.5, 0.0, -1.45, 0.0), _L(1.7, 0.10, 0.0, -1.0, 0.0, -1.45, 0.0)       # upper arms back first: hands must not meet a drawer handle; elbows in: 0.35 rad out they met a counter beside the robot, and it fell
UP = _L(-0.2, 0.20, 0.0, -1.0, 0.0, -0.9, 0.0)                                                           # hands beside the face
BLADE = np.r_[-0.8, 1.0, 1.7, -CURL, 0, 0, 0, 0.6, -1.0, -1.7, CURL, 0, 0, 0]                                  # fingers straight, thumbs folded into the palms, one high and one low so that they pass each other


class Steady(Arms):
    """Two arms at once under a trunk that is told where to be (grow/fixtures-2). `push`: a force each hand is to exert (world, N), carried as
    torque from the waist out, so nothing winds up and letting go is instant."""
    SHIFT_T, KNEE, TOP = 0.35, 0.35, -2.85                   # s to learn where the real hand is; rad the knees bend at least; rad the upper arm may go up
    PATIENCE = 135                                           # ticks the balance point may be out before it counts as tipping: a pull and its end put it there for a moment

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.lo[23], self.hi[16] = -1.75, 1.75
        self.lo[[15, 22]] = self.TOP
        self.lo[16], self.hi[23] = 0.40, -0.40           # further in the upper arm lies on the torso and winds up

    def reset(self):
        super().reset()
        self.sit = self.bend = self.twist = 0.0
        self.over = 0
        self.posture, self.contact, self.soft = UP, MIDDLE, {}
        self.push = {"l": np.zeros(3), "r": np.zeros(3)}
        self.shift = {"l": np.zeros(3), "r": np.zeros(3)}

    def _reach(self, q, side, dt, waist):
        p, R, tool = self.goal[side]
        if self.line[side]:
            p, R = self.line[side].step(dt)
            self.goal[side] = (p, R, tool)
            if self.line[side].done: self.line[side] = None
        s, ids = self.cmd, ARM[side]
        k = ids[-1]
        tip = s.O[k] + s.R[k] @ tool
        a = self.meas                                    # the real chest is never quite where the command body has it: aim from the real one
        off = a.O[14] + a.R[14] @ (s.R[14].T @ (tip - s.O[14])) - tip
        self.shift[side] += min(dt / self.SHIFT_T, 1.0) * (off - self.shift[side])
        tip = tip + self.shift[side]
        rw = self.rot_weight * self.soft.get(side, 1.0)
        e = np.concatenate((np.clip(p - tip, -0.05, 0.05), np.clip(rw * rot_log(R @ s.R[k].T), -0.1, 0.1)))
        J = self.tree.jac(s, ids, tip - self.shift[side])
        J[3:] *= rw
        free = np.ones(7, bool)
        for _ in range(3):
            W = free.astype(float)
            A = np.linalg.inv((J * W) @ J.T + 4e-4 * np.eye(6))
            null = 0.01 * (self.posture[side] - q[ids]) * W
            dq = W * (J.T @ (A @ (e - J @ null))) + null
            bad = free & ((q[ids] + dq < self.lo[ids]) & (dq < 0) | (q[ids] + dq > self.hi[ids]) & (dq > 0))
            if not bad.any(): break
            free &= ~bad
        q[ids] += np.clip(np.where(free, dq, 0.0), -4.0 * dt, 4.0 * dt)
        return q

    def _forces(self, tau, s, grav):
        for side in "lr":
            ids = ARM[side]
            k = ids[-1]
            J = self.tree.jac(s, ids, s.O[k] + s.R[k] @ self.tool(side, self.contact))[:3]
            f = np.linalg.solve(J @ J.T + 1e-3 * np.eye(3), J @ (grav[ids] - tau[ids]))
            self.force[side] += 0.10 * (f - self.force[side])

    def pose(self, side, q, rate=1.6):
        """An arm that is led by its joints presses on nothing: whoever takes over, the frame included, starts without a force left behind."""
        self.push[side][:] = 0
        super().pose(side, q, rate)

    def tick(self, state):
        out = super().tick(state)
        self.over = self.over + 1 if self.tipping else 0
        self.tipping = max(0, self.over - self.PATIENCE)
        if self.n % self.EVERY == 0:
            for side, F in self.push.items():
                if F.any():
                    ids = np.concatenate((WAIST, ARM[side]))
                    k, s = ids[-1], self.meas
                    J = self.tree.jac(s, ids, s.O[k] + s.R[k] @ self.tool(side, self.contact))[:3]
                    out["tau"][ids] = np.clip(out["tau"][ids] + J.T @ F, -TAU[ids], TAU[ids])
        return out

    def _legs(self, q, dt):
        q[WAIST] += np.clip(np.array((self.twist, 0.0, self.bend)) - q[WAIST], -0.8 * dt, 0.8 * dt)
        knee = min(q[3], q[9])                               # a straight leg cannot hold the hips back: sit a little first
        self.sit = min(max(self.sit + min(max(min(max(self.KNEE - knee, -0.1), 0.2) * 0.6, -0.02), 0.06) * dt, 0.0), 0.05)
        self.h_now -= self.sit
        try: return super()._legs(q, dt)
        finally: self.h_now += self.sit


class TwoHands:
    """What the microwave's plans share: a frame before the fixture, fingertips moved in it, and the words a contract needs (contract.py).

    Frame of a plan: x to the right when facing the fixture, y into it, z up; origin on the floor under the place given."""
    ARMS, BOTH, HOME = Steady, True, BACK                    # for works.py: arms of this kind, both come home, to here
    FACE, SOFT = 0.5, 0.3                                    # rad the palms turn away from the face, as arms are built; how much of its turn a hand insists on
    LEAN, base_lean = 0.03, 0.0                              # m ahead of the ankles the weight stands while the hands are up; and now
    PHASES, phase = {}, "raise"

    def __init__(self, arms, side="r"):
        self.a, self.side = arms, side
        self.status, self.why, self.log, self.t, self.tries = "idle", "", [], 0, 0
        self.known = {}

    def start(self, plan, spot, yaw, success=lambda: False, **how):
        """spot: place in the room; yaw: heading of a body facing it; success(): the task's own flag."""
        self.o, self.yaw, self.success = np.array(spot, float), yaw, success
        self.F = np.stack((np.array((math.sin(yaw), -math.cos(yaw), 0)), np.array((math.cos(yaw), math.sin(yaw), 0)), np.array((0, 0, 1.0))), 1)
        a = self.a
        a.fingers[:], a.finger_kp[:], a.finger_kd[:] = BLADE, 20.0, 0.6
        self.status, self.why, self.plan = "busy", "", self._run(getattr(self, "_" + plan))

    def _run(self, plan):
        ok = yield from plan()
        if not ok: yield from self.leave()
        self.status = "done" if ok else "failed"

    def leave(self):
        """The skill's own way home, before it says that it failed: the hands go up beside the shoulders first, clear of whatever stands before them."""
        a = self.a
        a.bow = a.height = a.bend = a.twist = a.lean[1] = self.base_lean = 0.0
        for q in (UP, BACK):
            for s in "lr" if self.BOTH else self.side: a.pose(s, q[s], 2.0)
            while a.moving("l") or a.moving("r"): yield

    def tick(self, state):
        self.t = state["tick"]
        a = self.a
        if a.meas is None: return
        if self.plan is not None:
            try: next(self.plan)
            except StopIteration: self.plan = None
        P = a.push["l"] + a.push["r"]                        # what is pulled out there weighs on the toes
        a.lean[0] = min(max(-max(-P @ self.F[:, 1], 0.0) * 1.35 / (a.tree.M * 9.81), -0.055), 0.0) + self.base_lean

    # ---- for the contract
    def facts(self): return self.known

    def enter(self, phase):
        self.phase = phase
        self.known = dict.fromkeys(("up", "gripped", "pulled", "behind", "touched", "success", "over"), False)

    def show(self, **facts):
        """Lets the contract see what came out before the plan goes on."""
        self.known.update({k: bool(v) for k, v in facts.items()}, over=True)
        yield

    def numbers(self):
        """tips: right, in, up of the place given (m); feel: N the world puts on the hands; last: the last steps of the log."""
        return {"tips": {s: self.tip(s).round(3).tolist() for s in "lr"}, "feel": {s: self.feel(s).round(1).tolist() for s in "lr"}, "tries": self.tries, "last": self.log[-3:]}

    def say(self, what, **k):
        self.log.append({"t": round(self.t * DT, 2), "what": what, **{n: (np.round(v, 3).tolist() if isinstance(v, (float, np.floating, np.ndarray)) else v) for n, v in k.items()}})

    def fail(self, why, **k):
        self.why = why; self.say("fail: " + why, **k)
        return False

    # ---- in the fixture's frame
    def world(self, p): return np.array((self.o[0], self.o[1], 0.0)) + self.F @ np.asarray(p, float)

    def tip(self, side, tool=MIDDLE):
        return self.F.T @ (self.a.where(side, tool)[0] - (self.o[0], self.o[1], 0.0))

    def feel(self, side):
        """What the world does to the hand, N."""
        return self.F.T @ self.a.force[side]

    def hand(self, side, up, turn=0.0, close=0.0):
        """Fingers point into the fixture and `up` from level, palms to the middle; the whole turned left by `turn` (rad). close: fingertips
        nearer to the middle than the wrist, which keeps the two thumbs apart."""
        s, c, n = SIGN[side], math.cos(up), math.sin(up)
        ahead, right = math.cos(turn) * self.F[:, 1] - math.sin(turn) * self.F[:, 0], math.cos(turn) * self.F[:, 0] + math.sin(turn) * self.F[:, 1]
        x, y, k = c * ahead + np.array((0, 0, n)), -right, s * close
        x, y = math.cos(k) * x + math.sin(k) * y, math.cos(k) * y - math.sin(k) * x
        z, w = np.cross(x, y), self.FACE                     # the palms turned a little away from the face: that is how arms are built
        y = math.cos(w) * y - s * math.sin(w) * z
        return np.stack((x, y, np.cross(x, y)), 1)

    def aim(self, side, p, R=None, tool=MIDDLE):
        """Put the goal there now: for paths laid tick by tick."""
        a = self.a
        if a.goal[side] is None: a.reach(side, self.world(p), R, tool=tool, seconds=0.02); return
        a.line[side] = None
        a.goal[side] = (self.world(p), a.goal[side][1] if R is None else R, a.tool(side, tool))

    def go(self, side, p, R=None, tool=MIDDLE, **kw):
        self.a.reach(side, self.world(p), R, tool=tool, **kw)
        while self.a.moving(side): yield

    def wait(self, s):
        for _ in range(int(s / DT)): yield

    @staticmethod
    def both(*plans):
        plans, end = list(plans), object()
        while plans:
            plans = [p for p in plans if next(p, end) is not end]
            if plans: yield

    def settle(self, side, p, tol=0.012, most=1.2, tool=MIDDLE):
        still, was = 0, self.tip(side, tool)
        for _ in range(int(most / DT)):
            t = self.tip(side, tool)
            slow = np.linalg.norm(t - was) < 0.06 * DT * 20
            was = was + (t - was) / 20
            still = still + 1 if np.linalg.norm(t - p) < tol and slow else 0
            if still * DT > 0.08: return True
            yield
        return False

    def raise_hands(self, sides="lr", height=0.735, then=None):
        """Up past the hips and the chest, then to the pose the plan works from."""
        a = self.a
        a.height = height - (a.p[2] - 0.5 * (a.feet[0][0][2] + a.feet[1][0][2]))
        for q in (BEHIND, BACK, UP, then):
            for s in sides: a.pose(s, q[s], 2.4)
            while any(a.moving(s) for s in sides): yield
