"""The wiring: senses, then physics, then the reflexes in order. README.md says who does what. No behaviour lives here."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, d) for d in ("", "senses", "physics", "reflexes")]

from capture import Capture  # noqa: E402
from contract import DT, Ledger, shared  # noqa: E402
from meaning import Meaning  # noqa: E402
from robot import Robot  # noqa: E402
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
        self.meaning, self.tilt, self.robot = Meaning(), Tilt(), Robot()
        self.weak_knee, self.route, self.capture, self.stand, self.stride = WeakKnee(), Route(), Capture(), Stand(), Stride()
        self.swing, self.stumble, self.trunk = Swing(), Stumble(), Trunk()
        self.reflexes = [self.weak_knee, self.route, self.capture, self.stand, self.stride, self.swing, self.stumble, self.trunk]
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
        s = self.meaning.read(message)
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

        self.ledger.tick(n)
        self.ticks += 1
        if self.ticks % 10 == 0:
            self.note = {"mode": n.mode, "stance": n.stance, "steps": n.steps, "speed": round(n.speed, 2), "turn": round(n.turn, 2),
                         "off_plan": round(abs(n.off_plan), 3), "knee": [round(k, 2) for k in n.knee], "trunk_mass": round(n.trunk_mass, 1),
                         "tilt_bias": [round(b, 3) for b in self.tilt.bias], "strongest": max(range(12), key=lambda j: abs(command[j])),
                         "command": round(max(map(abs, command)), 2), **self.ledger.note()}
        return command
