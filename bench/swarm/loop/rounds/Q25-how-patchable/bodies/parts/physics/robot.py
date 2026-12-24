"""PHYSICS: what the robot weighs, where its parts are, and which torques give a wanted motion. No walking knowledge.

look      reads   pos vel rpy gyro q dq trunk_mass
          writes  com com_vel momentum mass foot fall_rate
torques   reads   carries swings cop toe heel half_width trunk_acc height_acc swing_acc knee_floor knee_gain stumble phase
          writes  torque load accel vertical at_limit; returns False when there is no answer
command   reads   torque knee_gain      returns the 12 motor commands
A least-squares solver (wbc.c) weighs the wishes below against each other, inside the motors' limits, the friction cone and the sole.
"""
import ctypes
import os
import subprocess
import tempfile
from math import sqrt

from contract import DT, Promise, clip

LIMIT = [90, 140, 180, 180, 110, 80] * 2                # Nm at command 1: hip yaw, roll, pitch, knee, ankle pitch, roll. wbc.c has them too (lim)
TRUNK = [0., .20, 1.1, 1., .35, .06]                    # centre of mass ahead of and above the pelvis (m), inertia x y z (kg m2), hips below the pelvis (m)
FRICTION = .6                                           # the sideways force the solver may ask of a foot, as a share of its load
# How much each wish counts
UPRIGHT, UPRIGHT_STUMBLING = 20., -8.                   # trunk angle, and its change at full stumble
HEIGHT = 100.
SWING, SWING_STUMBLING = 1., 1.5                        # swing foot along the ground
SWING_UP_EARLY, SWING_UP_LATE = 5., 15.                 # its height, before and after 55% of the swing
PRESSURE = 30.                                          # pressure point where asked
SWING_TILT = .2
STANCE_STILL, STANCE_DAMPING = 300., 20.                # the standing foot does not move
YAW = 3.


def build():
    src, err = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbc.c"), None
    for d in (os.path.dirname(src), tempfile.gettempdir()):
        so = os.path.join(d, f"wbc_{os.getpid()}.so")
        try:
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"], check=True, capture_output=True)
            lib = ctypes.CDLL(so)
            os.remove(so)
            return lib
        except Exception as e:
            err = e
    raise err


class Robot:
    PROMISES = [
        Promise("robot: no motor at its limit for more than 0.1 s", lambda n: max(n.at_limit) < .1, lambda n: "joint %d" % max(range(12), key=lambda j: n.at_limit[j]),
                when=lambda n: n.mode == "walk"),
        Promise("robot: the standing foot does not slide (m/s)", lambda n: abs(complex(*n.foot[n.stance][3:5])) < .6,
                lambda n: abs(complex(*n.foot[n.stance][3:5])), when=lambda n: n.mode == "walk" and .08 < n.since_step < .1, hold=.08, within=.02,
                void=lambda n: n.since_step < .06),
    ]

    def __init__(self):
        self.lib = build()
        self.state, self.trunk, self.seen = (ctypes.c_double * 36)(), (ctypes.c_double * 7)(), (ctypes.c_double * 46)()
        self.ask, self.answer, self.matrix = (ctypes.c_double * 36)(), (ctypes.c_double * 35)(), (ctypes.c_double * 342)()

    def look(self, n):
        self.state[:] = [*n.pos, *n.vel, *n.rpy, *n.gyro, *n.q, *n.dq]
        self.trunk[:] = [n.trunk_mass, *TRUNK]
        self.lib.wbc_update(self.state, self.trunk, self.seen)
        o = list(self.seen)
        n.com, n.com_vel, n.momentum, n.mass, n.foot = o[0:3], o[3:6], o[6:9], o[9], [o[10:28], o[28:46]]
        n.fall_rate = sqrt(9.81 / n.com[2])

    def torques(self, n):
        a = self.ask
        a[0:2] = n.carries
        a[2:5] = n.trunk_acc
        a[5] = n.height_acc
        a[6:8] = n.cop.real, n.cop.imag
        a[8] = FRICTION
        a[9] = n.swings
        if n.swings >= 0:
            a[10:16] = n.swing_acc
        a[16:18] = n.knee_gain
        a[18:23] = UPRIGHT + UPRIGHT_STUMBLING * n.stumble, HEIGHT, SWING + SWING_STUMBLING * n.stumble, PRESSURE, SWING_TILT
        a[23:25] = 0, 0
        a[25:27] = STANCE_STILL, STANCE_DAMPING
        a[27:30] = n.toe, n.heel, n.half_width
        a[30] = YAW
        a[31], a[33] = n.knee_floor
        a[32] = SWING_UP_EARLY if n.phase < .55 else SWING_UP_LATE
        tries = self.lib.wbc_solve(a, self.answer)
        x = self.answer
        self.lib.wbc_M(self.matrix)
        n.torque, n.accel, n.load = x[0:12], x[12:30], x[30:32]
        # upward acceleration of the centre of mass that these joint accelerations mean
        n.vertical = sum(m * v for m, v in zip([m / n.mass for m in self.matrix[36:54]], n.accel)) + (self.matrix[326] / n.mass - 9.81)
        n.at_limit = [t0 + DT if abs(t) > .97 * m else 0. for t0, t, m in zip(n.at_limit, n.torque, LIMIT)]
        return tries >= 0

    def command(self, n):
        gain = [1.] * 12
        gain[3], gain[9] = n.knee_gain
        return [clip(t / m * g, -1, 1) for t, m, g in zip(n.torque, LIMIT, gain)]
