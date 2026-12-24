"""A body the search steers by hand positions. For each trial a whole-body solver turns those positions into joint angles.

The search sets a waypoint `via` in centimetres from the point (back toward the robot, out to the side of the working hand, up), two moves
that the hand makes once it is there, how far the knees like to bend, and three times. It sets no other joint angle.

The solver finds legs, waist and arm so that the hand is where it should be and the mass centre stays over the feet. It works on the robot's
own drawing (feet flat, both legs alike, no payload). While the robot moves, a hand servo and an ankle reflex remove what is left of the error.
"""
import math
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "Q16-teach-what-it-cant-guess"))      # at the end: both folders have a run.py and a teach.py
import facts                                                        # noqa: E402  (sets the path to the robot)
import reach                                                        # noqa: E402
from lowrack import DT, PALM, LowRack, _base                        # noqa: E402

NAMES = ["via.back", "via.out", "via.up", "move1.back", "move1.down", "move2.back", "move2.down", "knee_bend", "t_down", "t_in", "t_rise"]
LOW = np.array([-10., -25., -10., -15., -15., -15., -15., 0., .9, .4, .8])
HIGH = np.array([25., 25., 25., 15., 15., 15., 15., 110., 2.2, 1.2, 2.])
START = np.array([10., 0., 10., 0., 0., 0., 0., 25., 1.6, .8, 1.2])
SCALE = np.array([3., 3., 3., 1., 1., 1., 1., 10., .15, .15, .15])       # one search unit
T0, WAIT, STILL, MOVE, EPISODE = .3, .3, .8, .8, 9.3
WEIGHT_AT = .045
TILT = math.radians(68)                                                 # the pelvis may not tip past 78 degrees: the world calls that a fall
GAIN, DAMP, SERVO = 2., .004, math.radians(60)
TRIM, TRIM_MAX = .4, math.radians(15)            # slow: hip, knee and waist are pushed until they are where the solver put them
TRIMMED = [0, 3, 6, 9, 14]
# hip, knee, ankle, waist, then the arm: shoulder pitch, roll, yaw, elbow. Radians, in the robot's own signs; roll and yaw as for the left arm.
QLOW = np.radians([-140., 0., -48., -25., -165., -60., -60., -50.])
QHIGH = np.radians([20., 150., 25., 29., 60., 100., 60., 110.])
LIKE = np.radians([-70., 0., 0., 15., -95., 10., 0., 60.])
CARE = np.array([.15, .6, .15, .3, .15, .3, .6, .15])                    # how much each joint minds leaving LIKE


class Solver:
    def __init__(self):
        m, names, *_ = _base()
        self.m, self.d = m, mujoco.MjData(m)
        self.qa = [m.joint(n).qposadr[0] for n in names]
        self.pelvis = m.body("pelvis").id
        self.feet = [m.body(f"{s}_ankle_roll_link").id for s in ("left", "right")]
        self.hands = [m.body(f"{s}_wrist_yaw_link").id for s in ("left", "right")]
        kp = m.actuator_gainprm[_base()[2], 0]
        self.joints = [(i, m.joint(names[i]).id, float(kp[i])) for i in (0, 3, 4, 6, 9, 10, 14, *range(15, 19), *range(22, 26))]
        legs = {i: j for i, j, _ in self.joints if i < 12}
        self.twin = {j: legs[(i + 6) % 12] for i, j in legs.items()}
        self.total = float(m.body_subtreemass[0])
        self.home = None
        self.home = self.where(np.zeros(8), 0)[2]

    def full(self, q, side):
        out = np.zeros(43)
        for leg in (0, 6):
            out[leg], out[leg + 3], out[leg + 4] = q[0], q[1], q[2]
        out[14] = q[3]
        a, s = 15 + 7 * side, (1, -1)[side]
        out[a:a + 4] = q[4], s * q[5], s * q[6], q[7]
        return out

    def where(self, q, side):
        """Palm and mass centre with the feet flat on the floor, x from the ankles, z from where the feet stand."""
        d = self.d
        d.qpos[:] = 0
        d.qpos[2], d.qpos[3] = .79, 1.
        d.qpos[self.qa] = self.full(q, side)
        mujoco.mj_kinematics(self.m, d)
        mujoco.mj_comPos(self.m, d)
        R, p = d.xmat[self.feet[0]].reshape(3, 3), d.xpos[self.feet].mean(0)
        h = self.hands[side]
        palm = d.xpos[h] + d.xmat[h].reshape(3, 3) @ PALM
        lift = np.zeros(3) if self.home is None else np.array([0., 0., self.home[2]])
        return R.T @ (palm - p) + lift, (R.T @ (d.subtree_com[0] - p))[0], p

    def command(self, q, side):
        """The joint targets that hold the pose `q` still: springs sag under a load, so each aims past its angle by weight / stiffness."""
        m, d = self.m, self.d
        self.where(q, side)
        out = self.full(q, side)
        g = d.xmat[self.feet[0]].reshape(3, 3) @ np.array([0., 0., -9.81])
        whole = d.subtree_com[0] * self.total
        for i, j, kp in self.joints:
            b, a, c = m.jnt_bodyid[j], d.xaxis[j], d.xanchor[j]
            mass, first = float(m.body_subtreemass[b]), d.subtree_com[b] * m.body_subtreemass[b]
            if i < 12:                                              # a leg carries half of everything that is not a leg below this joint
                other = m.jnt_bodyid[self.twin[j]]
                rest = self.total - mass - m.body_subtreemass[other]
                centre = (whole - first - d.subtree_com[other] * m.body_subtreemass[other]) / rest
                centre = centre - np.array([0., centre[1] - c[1], 0.])
                torque = a @ np.cross(centre - c, rest * g) / 2
            else:
                torque = -a @ np.cross(first / mass - c, mass * g)
            out[i] += torque / kp
        return out

    def solve(self, hand, side, knee, q0, steps=12):
        """Damped least squares: hand on `hand` (x from the ankles), weight over the feet, joints near LIKE."""
        like, q = LIKE.copy(), q0.copy()
        like[1] = knee

        def cost(q):
            palm, com, _ = self.where(q, side)
            return np.r_[(palm - hand) / .01, (com - WEIGHT_AT) / .01, max(0., -q[0] - q[1] - q[2] - TILT) / .02, CARE * (q - like)]
        r = cost(q)
        for _ in range(steps):
            J = np.empty((13, 8))
            for i in range(8):
                dq = q.copy()
                dq[i] += 1e-4
                J[:, i] = (cost(dq) - r) / 1e-4
            step = np.linalg.solve(J.T @ J + .05 * np.eye(8), -J.T @ r)
            q = np.clip(q + np.clip(step, -.5, .5), QLOW, QHIGH)
            new = cost(q)
            if abs(new @ new - r @ r) < 1e-4:
                break
            r = new
        return q


_SOLVER = None


class Body:
    """stand -> down with the hand at `via` -> straight in to the point -> still -> move 1 -> move 2 -> back past `via` -> stand."""
    def __init__(self, params, s):
        global _SOLVER
        _SOLVER = _SOLVER or Solver()
        p = np.clip(np.asarray(params, float), LOW, HIGH)
        side, self.side = s["side"], s["side"]
        y = (1, -1)[side]
        point = s["target"] - np.array([s["ankles"], 0., 0.])
        away = np.array([-p[0], y * p[1], p[2]]) / 100
        m1, m2 = (np.array([-b, 0., -d]) / 100 for b, d in (p[3:5], p[5:7]))
        self.moves = bool(p[3:7].any())
        knee, (down, go, rise) = math.radians(p[7]), p[8:]
        t = T0 + down
        spots = [(t, away), (t + WAIT, away)] + [(t + WAIT + go * k / 4, away * (1 - k / 4)) for k in (1, 2, 3, 4)]
        t += WAIT + go
        spots += [(t + STILL, 0 * m1), (t + STILL + MOVE, m1), (t + STILL + 2 * MOVE, m2)]
        t += STILL + 2 * MOVE
        self.leave = t
        spots += [(t + .4, away + m2)]
        q, self.times, self.keys, self.offs = LIKE.copy(), [0., T0], [np.zeros(8)] * 2, [away] * 2
        for when, off in spots:
            q = _SOLVER.solve(point + off, side, knee, q, 30 if len(self.keys) == 2 else 6)
            self.times.append(when)
            self.keys.append(q)
            self.offs.append(off)
        self.times += [t + .4 + rise, 99.]
        self.keys += [np.zeros(8)] * 2
        self.offs += [away] * 2
        self.keys, self.offs = np.array(self.keys), np.array(self.offs)
        self.plan = np.array([_SOLVER.full(k, side) for k in self.keys])
        self.cmds = np.array([_SOLVER.command(k, side) for k in self.keys])
        self.start = T0 + .4 * down
        self.last, self.fix, self.trim = None, np.zeros(4), np.zeros(43)

    def act(self, s):
        t = s["t"]
        i = int(np.searchsorted(self.times, t, side="right")) - 1
        f = (t - self.times[i]) / (self.times[i + 1] - self.times[i])
        f = f if 3 <= i <= 6 else reach._ease(f)                    # the way in is one straight, even movement
        plan = self.plan[i] + (self.plan[i + 1] - self.plan[i]) * f
        q = self.cmds[i] + (self.cmds[i + 1] - self.cmds[i]) * f
        self.trim[TRIMMED] = np.clip(self.trim + .01 * TRIM * (plan - s["q"]), -TRIM_MAX, TRIM_MAX)[TRIMMED]
        q += self.trim
        if self.start < t < self.leave:
            goal = s["target"] + self.offs[i] + (self.offs[i + 1] - self.offs[i]) * f
            e = np.clip(goal - s["palm"], -.08, .08)
            J = np.cross(s["axes"], s["palm"] - s["anchors"]).T     # one column per arm joint
            self.fix = np.clip(self.fix + .01 * GAIN * J.T @ np.linalg.solve(J @ J.T + DAMP * np.eye(3), e), -SERVO, SERVO)
        elif t >= self.leave:
            self.fix *= .97
        v = 0. if self.last is None else (s["weight"] - self.last) / .01
        self.last = s["weight"]
        toes = max(-reach.BALANCE_MAX, min(reach.BALANCE_MAX, reach.BALANCE_P * (s["weight"] - WEIGHT_AT) + reach.BALANCE_D * v))
        q[4] += toes
        q[10] += toes
        q[15 + 7 * self.side:19 + 7 * self.side] += self.fix
        return q


def steerable(kind):
    """The same world and rule, 9.3 s long, whose robot also feels where its arm joints are and which way they turn."""
    class Steerable(kind):
        def __init__(self, seed):
            super().__init__(seed)
            self.ticks = int(round(EPISODE / DT))
            first = self.names.index(("left", "right")[self.trial["side"]] + "_shoulder_pitch_joint")
            self.arm = [self.m.joint(n).id for n in self.names[first:first + 4]]

        def observe(self):
            return dict(super().observe(), axes=self.d.xaxis[self.arm].copy(), anchors=self.d.xanchor[self.arm].copy(), ankles=self.x0)
    return Steerable


class HardRack(facts.Rack):
    """The same rule, stricter: judged from 14 cm out, and the hand must be within 32 degrees of dead sideways (Q16: 10 cm, 46 degrees)."""
    ZONE, SIDEWAYS = .14, .85


class MovedRack(HardRack):
    """The strict rack somewhere else: 10 cm further away and 20 cm higher (0.50 to 0.70 m ahead, 0.45 to 0.65 m up)."""
    def __init__(self, seed):
        super().__init__(seed)
        self.target = self.target + np.array([.10, 0., .20])
        self.start_gap = float(np.linalg.norm(self.palm() - self.target))


KINDS = {"plain": steerable(facts._Second), "knee": steerable(facts.Knee), "rack": steerable(facts.Rack), "hardrack": steerable(HardRack), "movedrack": steerable(MovedRack), "handle": steerable(facts.Handle)}


class World:
    def __init__(self, name):
        self.name = name
        keep = [i for i, n in enumerate(NAMES) if name == "handle" or not n.startswith("move")]
        self.keep = np.array(keep)
        self.names = [NAMES[i] for i in keep]
        self.low, self.high, self.start, self.scale = (a[keep].copy() for a in (LOW, HIGH, START, SCALE))

    def play(self, params, seed):
        p = np.zeros(len(NAMES))
        p[self.keep] = np.clip(np.asarray(params, float), self.low, self.high)
        w = KINDS[self.name](seed)
        b = Body(p, w.observe())
        while w.step(b.act(w.observe())):
            pass
        return w.result(), w.trace
