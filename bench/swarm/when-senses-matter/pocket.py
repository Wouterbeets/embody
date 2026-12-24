"""A light part somewhere in a pocket the robot can't see into. Two dials: how much is hidden, how rough the joints are.

Units are metres, newtons and seconds. The hand comes in from the front (y < 0) and moves in x and y.
Physics is MuJoCo. The body gets `obs()` and nothing else.
"""
import math

import mujoco
import numpy as np

W, D = .15, .16                 # the pocket spans x in [-W, W], y in [0, D]
R = .012                        # radius of the part
LONG, THICK = .04, .005         # finger length (along y) and thickness
OPEN = .048                      # widest gap between the fingers
DT, SUB = .002, 5               # physics step, steps per control tick (100 Hz)
KP, KV, MASS = 1500., 60., .6   # arm servo and moving mass, per axis
CELL = .001                     # friction is redrawn every millimetre of travel
TOUCH_MIN, TOUCH_NOISE = .1, .03  # as the touch cells of ../sensors: silent below 0.1 N

XML = f"""
<mujoco>
  <option timestep="{DT}" integrator="implicitfast" cone="elliptic" impratio="5"/>
  <default><geom friction="0.5 0.005 0.0001" solref="0.006 1"/></default>
  <worldbody>
    <geom name="floor" type="plane" size="1 1 .1"/>
    <geom name="left" type="box" size=".01 {D/2+.01} .03" pos="{-W-.01} {D/2} .03"/>
    <geom name="right" type="box" size=".01 {D/2+.01} .03" pos="{W+.01} {D/2} .03"/>
    <geom name="back" type="box" size="{W} .01 .03" pos="0 {D+.01} .03"/>
    <body name="part" pos="0 .08 .015"><freejoint/>
      <geom name="part" type="cylinder" size="{R} .015" mass=".04" condim="4"/></body>
    <body name="hand" pos="0 0 .016">
      <joint name="x" type="slide" axis="1 0 0"/><joint name="y" type="slide" axis="0 1 0"/>
      <geom name="palm" type="box" size=".012 .004 .012" pos="0 {-LONG-.004} 0" mass="{MASS-.1}"/>
      <body name="fl"><joint name="fl" type="slide" axis="-1 0 0" range="0 {OPEN/2}" limited="true" damping="4"/>
        <geom name="fl" type="box" size="{THICK/2} {LONG/2} .012" pos="{-THICK/2} {-LONG/2} 0" mass=".05" friction="1 .005 .0001"/></body>
      <body name="fr"><joint name="fr" type="slide" axis="1 0 0" range="0 {OPEN/2}" limited="true" damping="4"/>
        <geom name="fr" type="box" size="{THICK/2} {LONG/2} .012" pos="{THICK/2} {-LONG/2} 0" mass=".05" friction="1 .005 .0001"/></body>
    </body>
  </worldbody>
  <contact><exclude body1="fl" body2="fr"/><exclude body1="hand" body2="fl"/><exclude body1="hand" body2="fr"/></contact>
  <actuator>
    <general name="x" joint="x" gaintype="fixed" gainprm="1"/><general name="y" joint="y" gaintype="fixed" gainprm="1"/>
    <general name="fl" joint="fl" gaintype="fixed" gainprm="1" ctrlrange="-4 4" ctrllimited="true"/>
    <general name="fr" joint="fr" gaintype="fixed" gainprm="1" ctrlrange="-4 4" ctrllimited="true"/>
  </actuator>
</mujoco>"""
MODEL = mujoco.MjModel.from_xml_string(XML)
GEOM = {n: MODEL.geom(n).id for n in ("floor", "part", "palm", "fl", "fr")}
HAND = {GEOM["fl"]: 0, GEOM["fr"]: 1, GEOM["palm"]: 2}


def wander(seed, metres=3., corr=.01):
    """Joint friction that changes along the way, rms 1, forgotten after about a centimetre of travel."""
    noise = np.random.default_rng([seed, 2]).normal(size=(2, int(metres / CELL))).tolist()
    a = math.exp(-CELL / corr)
    b = math.sqrt(1 - a*a)
    for row in noise:
        for i in range(1, len(row)):
            row[i] = a * row[i-1] + b * row[i]
    return noise


class Pocket:
    """rough: rms of the joint friction the body can't predict, in N. Its mean (3 x rms) is known to the body and taken off."""

    def __init__(self, part_xy, rough=0., touch=False, seed=0):
        self.m, self.d = MODEL, mujoco.MjData(MODEL)
        self.rough, self.touch = rough, touch
        # separate streams, so switching touch on leaves the joints' friction as it was
        self.rng_touch = np.random.default_rng([seed, 1])
        self.wander, self.travel = wander(seed) if rough else None, [0., 0.]
        d = self.d
        d.qpos[0:2] = part_xy
        d.qpos[7:9] = 0, -.03
        d.qpos[9:11] = 0, 0
        mujoco.mj_forward(self.m, d)
        self.cmd, self.vel = np.array([0., -.03]), np.zeros(2)
        self.fingers = 0.
        self.t = 0.
        self.lag = np.zeros(2)

    def step(self, cmd, vel, gap):
        """One control tick: where the arm should be, how fast it should move there, and the gap between the fingers."""
        d, rough, tanh = self.d, self.rough, math.tanh
        qpos, qvel, ctrl, applied = d.qpos, d.qvel, d.ctrl, d.qfrc_applied
        want, speed, lag = [float(cmd[0]), float(cmd[1])], [float(vel[0]), float(vel[1])], [0., 0.]
        for _ in range(SUB):
            before, known = [0., 0.], [0., 0.]
            for i in (0, 1):                    # plain floats: this loop is most of the running time
                v = before[i] = float(qvel[6+i])
                known[i] = KP * (want[i] - float(qpos[7+i])) + KV * (speed[i] - v)
                ctrl[i] = known[i]
                ctrl[2+i] = 400 * (gap/2 - float(qpos[9+i])) - 8 * float(qvel[8+i])
                want[i] += speed[i] * DT
                if rough:
                    self.travel[i] += abs(v) * DT
                    push = tanh(v / .005)
                    w = self.wander[i][int(self.travel[i] / CELL) % len(self.wander[i])]
                    applied[6+i] = -push * max(3 + w, 0) * rough
                    known[i] -= push * 3 * rough
            mujoco.mj_step(self.m, d)
            for i in (0, 1):    # what the joints say about the outside: mass x acceleration minus the forces the body knows of
                lag[i] += (MASS * (float(qvel[6+i]) - before[i]) / DT - known[i]) / SUB
        self.lag = np.array(lag)
        self.t += DT * SUB

    def obs(self):
        d = self.d
        o = dict(t=self.t, q=d.qpos[7:9].copy(), v=d.qvel[6:8].copy(), gap=float(d.qpos[9] + d.qpos[10]), lag=self.lag.copy())
        if self.touch:
            f = np.zeros((3, 2))
            buf = np.zeros(6)
            for c in range(d.ncon):
                con = d.contact[c]
                g = con.geom[0], con.geom[1]
                for a, b, sign in ((g[0], g[1], -1), (g[1], g[0], 1)):
                    if a in HAND and b != GEOM["floor"]:
                        mujoco.mj_contactForce(self.m, d, c, buf)
                        f[HAND[a]] += sign * (con.frame.reshape(3, 3).T @ buf[:3])[:2]
            f += self.rng_touch.normal(0, TOUCH_NOISE, f.shape)
            o["touch"] = np.where(np.abs(f) < TOUCH_MIN, 0, f)      # left finger, right finger, palm; x and y
        return o

    def part(self):
        """For scoring and debugging only."""
        return self.d.qpos[0:2].copy()

    def out(self):
        return self.d.qpos[1] < -R - .005
