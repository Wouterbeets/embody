"""The wiring: senses, then physics, then the reflexes in order. README.md says who does what. No behaviour lives here."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, d) for d in ("", "senses", "physics", "reflexes")]

from capture import Capture  # noqa: E402
from contract import DT, Ledger, shared  # noqa: E402
from grip import Grip  # noqa: E402
from joints import Joints  # noqa: E402
from meaning import Meaning  # noqa: E402
from robot import Robot  # noqa: E402
from motors import Motors  # noqa: E402
from route import Route  # noqa: E402
from stand import Stand  # noqa: E402
from stride import Stride  # noqa: E402
from stumble import Stumble  # noqa: E402
from swing import Swing  # noqa: E402
from tilt import Tilt  # noqa: E402
from trunk import Trunk  # noqa: E402
from weak_knee import WeakKnee  # noqa: E402


class Controller:
    def __init__(self):
        self.meaning, self.joints, self.tilt, self.robot = Meaning(), Joints(), Tilt(), Robot()
        self.weak_knee, self.route, self.capture, self.stand, self.stride = WeakKnee(), Route(), Capture(), Stand(), Stride()
        self.swing, self.stumble, self.trunk = Swing(), Stumble(), Trunk()
        self.grip, self.motors = Grip(), Motors()
        self.reflexes = [self.grip, self.motors, self.weak_knee, self.route, self.capture, self.stand, self.stride, self.swing, self.stumble, self.trunk]
        self.ledger, self.n, self.note, self.ticks = Ledger([self.robot, *self.reflexes]), shared(), None, 0
        self.fallen()

    def fallen(self):
        """Forget the walk, keep what was learned about the robot (knees, load, foot_ahead)."""
        self.n.mode = "init"
        for r in self.reflexes:
            r.reset(self.n)
        self.tilt.restart()
        self.ledger.drop()

    def act(self, message):
        n = self.n
        s = self.joints.fix(self.meaning.read(message))
        if s.get("status") != "ok":
            self.fallen()
            self.note = "down"
            return [0.] * 12
        s = self.tilt.fix(s)
        n.pos, n.vel, n.rpy, n.gyro = ([s[k] for k in names.split()] for names in ("x y z", "vx vy vz", "roll pitch yaw", "wx wy wz"))
        n.q, n.dq, n.contact, n.goal = s["q"], s["dq"], s["contact"], s["goal"]
        self.robot.look(n)

        if n.mode == "init":
            self.stand.begin(n)
        n.since_step += DT
        self.motors.look(n)
        self.grip.run(n)
        if n.mode == "walk":
            self.weak_knee.adapt_walk(n)
            self.route.run(n)
        n.heading += n.turn * DT
        self.capture.run(n)
        if n.mode == "stand":
            self.stand.run(n)
            if self.stand.done(n):
                n.mode = "walk"
                self.swing.lift(n)
        if n.mode == "walk":
            self.stride.run(n)
            self.swing.run(n)
            if self.swing.landed(n):
                n.stance, n.steps = 1 - n.stance, n.steps + 1
                self.swing.lift(n)
        self.stumble.run(n)
        self.trunk.run(n)
        if not self.robot.torques(n):
            return None                         # no answer this tick: the last command stays
        self.weak_knee.learn(n)
        command = self.robot.command(n)

        self.motors.ask(n, command)
        self.ledger.tick(n)
        self.ticks += 1
        self.trace = getattr(self, "trace", [])
        if self.ticks % 10 == 0 and n.mode == "walk":
            f = n.foot[n.stance]; d = complex(math.cos(n.heading), -math.sin(n.heading))
            v = complex(f[3], f[4]) * d; c = (complex(n.com[0], n.com[1]) - complex(f[0], f[1])) * d
            p = (n.cop - complex(f[0], f[1])) * d; o = n.off_plan * d
            self.trace = (self.trace + [[n.stance, round(n.since_step, 3), *[round(q, 2) for q in (v.real, v.imag, c.real, c.imag, p.real, p.imag, o.real, o.imag, n.com_vel[0]*d.real-n.com_vel[1]*d.imag, n.com_vel[0]*d.imag+n.com_vel[1]*d.real)], int(n.load[n.stance]), sum(n.contact)]])[-5:]
        if self.ticks % 10 == 0:
            self.note = {"mode": n.mode, "stance": n.stance, "steps": n.steps, "speed": round(n.speed, 2), "turn": round(n.turn, 2),
                         "off_plan": round(abs(n.off_plan), 3), "knee": [round(k, 2) for k in n.knee], "trunk_mass": round(n.trunk_mass, 1),
                         "tilt_bias": [round(b, 3) for b in self.tilt.bias], "grip": [round(g, 2) for g in n.grip], "zeros": [round(b, 3) for b in self.joints.bias], "zeros_found": self.joints.found, "strongest": max(range(12), key=lambda j: abs(command[j])),
                         "command": round(max(map(abs, command)), 2), **self.ledger.note(), "trace": self.trace, "strength": [round(v, 2) for v in n.strength], "cap": round(n.cap, 3), "gives": [round(g, 2) for g in n.gives], "lean": round(self.motors.lean, 3), "mean": round(self.motors.mean, 3), "raw": getattr(self.motors, "raw", None)}
        return command
