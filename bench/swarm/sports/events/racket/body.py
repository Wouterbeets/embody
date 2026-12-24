"""Table tennis body. Forehand and backhand compete for each ball; the winner bets on the contact, then on the landing.

A skill looks at the ball's fitted flight, picks where and when to meet it, works out the blade angle and speed that send
it to the target, and runs waist and arm there. The legs shuffle sideways so the ball passes on the good side.
"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2] / "kit"))
from arm import ARM, Arm, along, quintic
from flight import Flight, Tracker, racket_for, shot
from legs import Legs
from rig import DT, SERVO

HERE = Path(__file__).resolve().parent
STEP = DT * SERVO
HOME = np.array([-.45, 0.0])
#           ready pose of waist yaw + arm                             face  how far in front of the pelvis it meets the ball
STROKES = {"forehand": (np.array([.83, -.89, -.49, -2.05, .04, -.34, -.10, .14]), 1, .29),
           "backhand": (np.array([0, -.57, -.45, .76, .41, .83, -.56, 1.08]), -1, .21)}
BAND = {"forehand": (-.62, -.25), "backhand": (.02, .45)}      # how far left of the pelvis, in metres, the ball should pass
KP_ARM, KD_ARM = np.array([120, 90, 90, 90, 90, 60, 40, 40.]), np.array([5, 3, 3, 3, 3, 1.5, 1.2, 1.2])


def habits(ball, v_out, y):
    """What the body's own systematic error may depend on; learn.py fits the weights."""
    side, high = ball[1] - y, (ball[2] - 1.05) * 3
    return np.r_[1, side, high, side ** 2 * 2, high ** 2, side * high, ball[3] + 2.3, ball[4], ball[5], v_out - [3.7, 0, 3.5]]


def ready(stroke, rel):
    """The ready pose with the waist turned towards a ball that passes `rel` metres left of the pelvis. It turns early and holds still in the swing."""
    q = STROKES[stroke][0].copy()
    if stroke == "backhand":
        q[0] = np.clip(3.5 * (rel - .22), 0, 1.0)
    return q


def servo(kp, kd):
    """Joint gains for hitting: a stiff arm and trunk, ankles as in Unitree's own walking examples."""
    kp, kd = np.array(kp, float), np.array(kd, float)
    kp[ARM], kd[ARM] = KP_ARM, KD_ARM
    kp[[13, 14]], kd[[13, 14]] = 120, 5
    kp[[4, 5, 10, 11]], kd[[4, 5, 10, 11]] = 40, 2
    return kp, kd


class Base:
    """The learned lower body of base.py: legs, waist roll and pitch."""

    def __init__(self, path):
        import base
        from ppo import Policy
        self.b, self.pi, self.last = base, Policy(path), np.zeros((1, len(base.LOW)))

    def __call__(self, s, goal, ttc, arm_q, arm_dq, plan_q, plan_dq):
        row = lambda v: np.asarray(v, float)[None]
        o = self.b.observe(row(s["pos"] - [HOME[0], 0, 0]), row(s["quat"]), row(s["vel"]), row(s["gyro"]), row(s["q"]), row(s["dq"]), self.last,
                           row(goal) - [HOME[0], 0], row(ttc), row(arm_q), row(arm_dq), row(plan_q), row(plan_dq))
        self.last[:] = np.clip(self.pi(o), -3, 3)
        q = self.b.Q0.copy()
        q[self.b.LOW] += self.b.SCALE * self.last[0]
        return q


class Player:
    x_hit = -.20
    pace, freeze, clear = .20, .03, .15        # the pelvis leans sideways at about 0.2 m/s
    settled, coast = .25, .0
    deep = 2.36                                # never aim closer to the far edge than this, about 1.5 times the usual error
    settle = 34                                # sightings before a stroke is final; until then the body leans by its best guess
    mode = "plan"                              # or the baselines "block" and "blind"

    def __init__(self, rig, base=str(HERE / "base.npz"), habit=str(HERE / "habit.json"), **over):
        self.rig, self.arm, self.legs, self.flight = rig, Arm(rig), Legs(), Flight()
        self.tr = Tracker(self.flight)
        self.base = Base(base) if base else None
        self.habit = {k: np.array(v) for k, v in json.loads(Path(habit).read_text()).items()} if habit and Path(habit).exists() else None
        for k, v in over.items():
            setattr(self, k, v)
        rig.set_gains(*(servo(rig.kp, rig.kd) if base else (np.where(np.isin(np.arange(29), ARM), servo(rig.kp, rig.kd)[i], g) for i, g in enumerate((rig.kp, rig.kd)))))
        self.dyn = mujoco.MjData(rig.m)
        if self.base:                          # begin as base.py was trained to
            self.start = self.base.b.Q0.copy(); self.start[ARM] = STROKES["forehand"][0]
        self.reset()

    def reset(self):
        self.legs.reset()
        if self.base:
            self.base.last[:] = 0
        self.k, self.q = 0, self.rig.q0.copy()
        self.path = [(0.0, 9.0, quintic(self.q[ARM], np.zeros(8), np.zeros(8), STROKES["forehand"][0], np.zeros(8), np.zeros(8), 1.0), 1.0)]
        self.stroke, self.plan, self.target, self.goal_y = None, None, None, 0.0
        self.new_ball(None)

    def new_ball(self, target):
        self.tr.reset()
        self.target, self.stroke, self.plan, self.hit_at, self.final = target, None, None, None, False

    def ref(self, t):
        """Reference arm state (position, speed, acceleration) at time t."""
        t0, _, c, T = next(p for p in reversed(self.path) if t >= p[0] - 1e-9)
        s = t - t0
        if s <= T:
            return along(c, s)
        r = along(c, T); r[0] += r[1] * (s - T); r[2] = 0
        return r

    # --- thinking, at every eighth sighting or so ---
    def look(self, s):
        """Fit the flight; the predicted meeting (time, ball state) or None."""
        if self.mode == "blind":               # baseline: every ball is the average ball
            return self.tr.T[0] + .86, np.array([-.24, 0, 1.03, -2.3, 0, -.3, 0, -90, 0])
        if self.tr.fit() is None:
            return None
        ts, o = self.tr.ahead(self.tr.T[0] + 1.6)
        self.x_hit = float(np.clip(s["pos"][0] + STROKES[self.stroke or "backhand"][2], -.34, -.08))
        on = np.flatnonzero((o[1:, 0] < self.x_hit) & (o[:-1, 0] >= self.x_hit))
        if not len(on):
            return None
        i = on[0]; f = (o[i, 0] - self.x_hit) / (o[i, 0] - o[i + 1, 0])
        return ts[i] + f * (ts[1] - ts[0]), o[i] * (1 - f) + o[i + 1] * f

    def wants(self, s, meet):
        """How much each stroke wants this ball: less the further the pelvis would have to go to bring it into the arm's band."""
        rel = meet[1][1] - s["pos"][1]
        return {k: float(np.exp(-max(lo - rel, rel - hi, 0) / .15)) for k, (lo, hi) in BAND.items()}

    @staticmethod
    def arbiter(wants):
        """The referee puts the betting loop here."""
        return max(wants, key=wants.get)

    def pose_at(self, s, left):
        """Pelvis pose expected `left` seconds from now. Close to contact it coasts; before that it reaches its goal."""
        w, h = s["gyro"], min(left, self.coast)
        turn, q = np.zeros(4), np.zeros(4)
        a = np.linalg.norm(w) * h
        mujoco.mju_axisAngle2Quat(turn, w / max(1e-9, np.linalg.norm(w)), a)
        mujoco.mju_mulQuat(q, s["quat"], turn)
        pos = s["pos"] + s["vel"] * h
        if left > .15:
            pos[1] += np.clip(self.goal_y - pos[1], -self.pace * (left - .1), self.pace * (left - .1))
            q = s["quat"]
        return pos, q

    def think(self, s, meet):
        """Choose the shot for this meeting: outgoing velocity, blade angle, blade speed."""
        t_c, b = meet
        rest, face, _ = STROKES[self.stroke]
        lo, hi = BAND[self.stroke]
        self.goal_y = float(np.clip(0, b[1] - hi, b[1] - lo))     # move no more than it must
        out = shot(self.flight, b[:3], b[3:6], b[6:], np.minimum(self.target, [self.deep, 9]), clear=self.clear)
        if out is None:
            return False
        ask = out[1]
        if self.habit is not None:             # ask for what has to be asked for to get what is wanted
            ask = ask - self.habit[self.stroke] @ habits(b, out[1], s["pos"][1])
        n, speed = racket_for(self.flight, b[3:6], b[6:], ask)
        if self.mode == "block":               # baseline: right place, right time, but only holds the blade there
            n, speed = np.array([.97, 0, .243]), 0.0
        self.plan = {"q": rest, **(self.plan or {}), "t": t_c, "ball": b, "n": n, "speed": speed, "v_out": out[1], "aim": self.target, "ask": ask, "y": s["pos"][1]}
        return True

    def swing(self, s):
        """Bend the arm's path to where the pelvis will be at contact. Cheap, so it runs every 10 ms until the last moment."""
        pl, (rest, face, _) = self.plan, STROKES[self.stroke]
        left = pl["t"] - s["t"]
        pos, quat = self.pose_at(s, left)
        qb = s["q"].copy(); qb[13:15] += s["dq"][13:15] * min(left, .05)
        self.arm.body(pos, quat, qb)
        if "ready" not in pl or left > .30:
            pl["ready"] = ready(self.stroke, pl["ball"][1] - pos[1])
        hold = pl["ready"]
        blade = pl["ball"][:3] - pl["n"] * (self.flight.r + .007 - .003)
        near = left < self.settled and "dq" in pl
        q, e, a = self.arm.ik(blade, face * pl["n"], pl["q"], np.r_[hold[0], pl["q"][1:]] if near else hold, 12)     # late on, change only what the aim needs
        if e + .2 * a > .02 and left > .15:    # stuck in an awkward pose: try again from the ready pose
            q, e, a = min((q, e, a), self.arm.ik(blade, face * pl["n"], hold, hold, 25), key=lambda k: k[1] + .2 * k[2])
        dq = self.arm.rates(q, pl["speed"] * pl["n"] - np.r_[s["vel"][:2] * (left < .15), 0])
        pl.update(q=q, dq=dq, miss_mm=e * 1e3, tilt=a)
        self.path = [(s["t"], pl["t"], quintic(*self.ref(s["t"]), q, dq, 0 * q, left), left),
                     (pl["t"] + .03, 9e9, quintic(q + dq * .03, dq, 0 * q, rest, 0 * q, 0 * q, .55), .55)]

    def tick(self, s):
        """Called every 2 ms with what the body sees; sets the servo targets."""
        t = s["t"]
        fresh = self.tr.add(s["ball"]) if self.target is not None else False
        waiting = self.target is not None and self.hit_at is None
        if fresh and waiting and len(self.tr.T) >= 8 and len(self.tr.T) % 3 == 0 and not (self.plan and self.plan["t"] - t < .04):
            meet = self.look(s)
            if meet is not None and meet[0] > t + .03:
                if not self.final:
                    self.final, wants = len(self.tr.T) >= self.settle or meet[0] - t < .45, self.wants(s, meet)
                    stroke = self.arbiter(wants) if self.final else max(wants, key=wants.get)
                    if stroke != self.stroke:
                        self.stroke, self.plan = stroke, None
                self.think(s, meet)
        if waiting and self.plan and self.k % 5 == 0 and self.plan["t"] - t > self.freeze:
            self.swing(s)
        if self.plan and self.hit_at is None and t > self.plan["t"] + .02:
            self.hit_at, self.goal_y = t, 0.0
        r = self.ref(t)
        if self.k % 10 == 0 and self.base:
            pl = self.plan if self.hit_at is None or t < self.plan["t"] + .6 else None
            ttc = pl["t"] - t if pl else -.6
            self.q = self.base(s, [HOME[0], self.goal_y], ttc, r[0], r[1], pl["q"] if pl and "dq" in pl else r[0], pl["dq"] if pl and "dq" in pl else 0 * r[1])
        elif self.k % 10 == 0:
            w, x, y, z = s["quat"]
            yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
            e = np.array([HOME[0] - s["pos"][0], self.goal_y - s["pos"][1]])
            cmd = np.r_[np.clip(1.5 * e[0], -.3, .3), np.clip(3 * e[1], -.7, .7), np.clip(-2 * yaw, -.6, .6)]
            near = self.plan is not None and self.hit_at is None and self.plan["t"] - t < .30
            if near or (abs(e[0]) < .10 and abs(e[1]) < .05 and abs(yaw) < .12):
                cmd[:] = 0                 # stand still to swing
            self.q = self.legs(s, cmd, ARM[1:])
        self.k += 1
        q, dq, tau = self.q.copy(), np.zeros(29), np.zeros(29)
        q[ARM], dq[ARM] = r[0], r[1]
        tau[ARM] = self.torque(s, r)
        self.rig.aim(q, dq, tau)

    def torque(self, s, r):
        m, d, rig = self.rig.m, self.dyn, self.rig
        d.qpos[:3], d.qpos[3:7], d.qpos[rig.qa] = s["pos"], s["quat"], s["q"]
        d.qpos[rig.bq + 2], d.qvel[:], d.qacc[:] = 50, 0, 0
        d.qvel[rig.va[ARM]], d.qacc[rig.va[ARM]] = r[1], r[2]
        mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d); mujoco.mj_crb(m, d); mujoco.mj_comVel(m, d)
        out = np.zeros(m.nv)
        mujoco.mj_rne(m, d, 1, out)
        return (out + m.dof_armature * d.qacc)[rig.va[ARM]] + .15 * np.tanh(r[1] / .1)
