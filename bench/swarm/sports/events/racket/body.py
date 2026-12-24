"""Table tennis body. Forehand and backhand compete for each ball; the winner bets on the contact, then on the landing.

A skill looks at the ball's fitted flight, picks where and when to meet it, works out the blade angle and speed that send
it to the target, and runs waist and arm there. The legs shuffle sideways so the ball passes on the good side.
"""
import mujoco
import numpy as np

from arm import ARM, Arm, along, quintic
from flight import Flight, Tracker, racket_for, shot
from legs import Legs
from rig import DT, SERVO

STEP = DT * SERVO
HOME = np.array([-.45, 0.0])
#           ready pose of waist yaw + arm                             face  pelvis is this far left of the ball
STROKES = {"forehand": (np.array([.05, -.55, -.35, -.85, .35, -.15, .2, -.6]), 1, .43),
           "backhand": (np.array([.05, -.54, -.40, .97, .15, .75, -.4, .64]), -1, -.13)}


class Player:
    x_hit = -.20
    kp_arm = np.array([120, 90, 90, 90, 90, 60, 40, 40.])
    kd_arm = np.array([5, 3, 3, 3, 3, 1.5, 1.2, 1.2])
    aim_fix = None                             # learned correction of the landing, see learn.py

    def __init__(self, rig):
        self.rig, self.arm, self.legs, self.flight = rig, Arm(rig), Legs(), Flight()
        self.tr = Tracker(self.flight)
        kp, kd = rig.kp.copy(), rig.kd.copy()
        kp[ARM], kd[ARM] = self.kp_arm, self.kd_arm
        rig.set_gains(kp, kd)
        self.dyn = mujoco.MjData(rig.m)
        self.reset()

    def reset(self):
        self.legs.reset()
        self.k, self.q = 0, self.rig.q0.copy()
        self.path = [(0.0, 9.0, quintic(self.q[ARM], np.zeros(8), np.zeros(8), STROKES["forehand"][0], np.zeros(8), np.zeros(8), 1.0), 1.0)]
        self.stroke, self.plan, self.target, self.goal_y = None, None, None, 0.0
        self.new_ball(None)

    def new_ball(self, target):
        self.tr.reset()
        self.target, self.stroke, self.plan, self.hit_at = target, None, None, None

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
        if self.tr.fit() is None:
            return None
        ts, o = self.tr.ahead(self.tr.T[0] + 1.6)
        self.x_hit = float(np.clip(s["pos"][0] + .25, -.30, -.08))
        on = np.flatnonzero((o[1:, 0] < self.x_hit) & (o[:-1, 0] >= self.x_hit))
        if not len(on):
            return None
        i = on[0]; f = (o[i, 0] - self.x_hit) / (o[i, 0] - o[i + 1, 0])
        return ts[i] + f * (ts[1] - ts[0]), o[i] * (1 - f) + o[i + 1] * f

    def options(self, s, meet):
        """How far the pelvis would have to go for each stroke."""
        return {k: abs(meet[1][1] + v[2] - s["pos"][1]) for k, v in STROKES.items()}

    def pose_at(self, s, left):
        """Pelvis pose expected `left` seconds from now. Close to contact it coasts; before that it reaches its goal."""
        w, h = s["gyro"], min(left, .10)
        turn, q = np.zeros(4), np.zeros(4)
        a = np.linalg.norm(w) * h
        mujoco.mju_axisAngle2Quat(turn, w / max(1e-9, np.linalg.norm(w)), a)
        mujoco.mju_mulQuat(q, s["quat"], turn)
        pos = s["pos"] + s["vel"] * h
        if left > .15:
            pos[1] += np.clip(self.goal_y - pos[1], -.5 * (left - .1), .5 * (left - .1))
            q = np.r_[np.cos(0), 0, 0, 0]
        return pos, q

    def think(self, s, meet):
        """Choose the shot for this meeting: outgoing velocity, blade angle, blade speed."""
        t_c, b = meet
        rest, face, off = STROKES[self.stroke]
        self.goal_y = b[1] + off
        aim = self.target if self.aim_fix is None else self.aim_fix(self, b, self.target)
        out = shot(self.flight, b[:3], b[3:6], b[6:], aim)
        if out is None:
            return False
        n, speed = racket_for(self.flight, b[3:6], b[6:], out[1])
        self.plan = {"q": rest, **(self.plan or {}), "t": t_c, "ball": b, "n": n, "speed": speed, "v_out": out[1], "aim": aim}
        return True

    def swing(self, s):
        """Bend the arm's path to where the pelvis will be at contact. Cheap, so it runs every 10 ms until 12 ms before."""
        pl, (rest, face, _) = self.plan, STROKES[self.stroke]
        left = pl["t"] - s["t"]
        pos, quat = self.pose_at(s, left)
        qb = s["q"].copy(); qb[13:15] += s["dq"][13:15] * min(left, .05)
        self.arm.body(pos, quat, qb)
        blade = pl["ball"][:3] - pl["n"] * (self.flight.r + .007 - .003)
        q, e, a = self.arm.ik(blade, face * pl["n"], pl["q"], rest, 12)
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
                if self.stroke is None or meet[0] - t > .45:
                    o = self.options(s, meet); self.stroke = min(o, key=o.get)
                self.think(s, meet)
        if waiting and self.plan and self.k % 5 == 0 and self.plan["t"] - t > .012:
            self.swing(s)
        if self.plan and self.hit_at is None and t > self.plan["t"] + .02:
            self.hit_at, self.goal_y = t, 0.0
        r = self.ref(t)
        if self.k % 10 == 0:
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
