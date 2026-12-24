"""The kitchen champion's legs on a bare floor, with three reflexes around its two networks.

1. Catch: walking takes over as soon as the body is nearly up, and starts by stepping along at the speed it got up with.
2. Push: while it stays stuck on the floor, the motors get stiffer, up to half again.
3. Patter: when loaded feet slide, the gait clock runs faster, so steps get shorter at the same speed.

Weights come from bench/kitchen60/runs/2-unknown-k54/body; the walking network's last layer and motor gains were tuned afterwards.
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not (HERE / "libloco_net.so").exists():
    subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(HERE / "libloco_net.so"),
                    str(HERE / "loco_net.c"), "-lm"], check=True)

from loco_policy import PolicyRunner, mirror_state, quat_rows   # noqa: E402
from robot_core import RobotModel, is_down, mirror              # noqa: E402

HZ = 500


class Controller:
    SPELL = 1250                        # ticks on the floor before trying it the other way round
    UP_Z, UP_COS = .5, .75              # high and upright enough for the walking network to take over
    CATCH = HZ                          # ticks over which the speed at the handover fades out of the command
    PUSH_AT, PUSH, PUSH_MAX = 300, .5, .5   # stuck this many ticks, then this much stiffer per second, up to this much
    SLIP, PATTER = (.12, .20), .4      # m/s of sliding from none to full reflex; how much faster the gait clock then runs. Turning on good floor reads up to .13

    def __init__(self, spec):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
            json.dump(spec, fh)
            fh.flush()
            self.robot = RobotModel(fh.name)
        lo, hi = self.robot.q_min, self.robot.q_max
        self.up, self.walk = PolicyRunner("getup_policy", lo, hi), PolicyRunner("loco_policy", lo, hi)
        self.down, self.low, self.flip, self.stuck, self.since = True, 0, False, 0, 0
        self.n, self.feet, self.slip = 0, None, 0.
        self.note = None

    def feel(self, b):
        """Speed of the loaded feet over the floor, averaged over a second. Positions come rounded, so compare 20 ms apart."""
        self.n += 1
        if self.n % 10:
            return
        now = (b["l_foot"], b["r_foot"])
        if self.feet:
            v = [math.dist(p[:2], q[:2]) / .02 for p, q, f in zip(now, self.feet, b["foot_fn"]) if f > 80]
            if v:
                self.slip += .02 * (min(max(v), 1.5) - self.slip)
        self.feet = now

    def command(self, s):
        """The goal, plus what is left of the speed it got up with, inside the range the network was trained on."""
        b, (vx, vy, wz) = s["body"], s["goal"]
        self.since += 1
        left = 1 - self.since / self.CATCH
        if left <= 0:
            return vx, vy, wz
        R, v = quat_rows(b["pelvis_quat"]), b["pelvis_vel"]
        x, y = (sum(R[i][j] * v[i] for i in range(3)) for j in (0, 1))
        return max(-.6, min(1.2, vx + left * x)), max(-.5, min(.5, vy + left * y)), wz

    def act(self, s):
        b, m = s["body"], s["motors"]
        z = b["pelvis_pos"][2]
        self.feel(b)
        if is_down(z, b["upright"], sum(b["foot_fn"])):
            if not self.down:
                self.up.reset()
                self.low, self.flip = 0, False
            self.down = True
            self.low, self.stuck = (self.low + 1, self.stuck + 1) if z < .45 else (0, 0)
            if self.low >= self.SPELL:
                self.low, self.flip = 0, not self.flip
                self.up.reset()
        elif self.down and z > self.UP_Z and b["upright"] > self.UP_COS:
            self.down, self.since = False, 0
            self.walk.reset()
        self.note = "getup" if self.down else "walk"
        if self.down:
            net, gain = self.up.net, 1 + min(self.PUSH_MAX, self.PUSH * max(0, self.stuck - self.PUSH_AT) / HZ)
            q = self.up.step(mirror_state(s) if self.flip else s) + [0.] * 14
            q = mirror(q) if self.flip else q
        else:
            net, gain = self.walk.net, 1.
            g = max(0., min(1., (self.slip - self.SLIP[0]) / (self.SLIP[1] - self.SLIP[0])))
            q = self.walk.step(s, self.command(s), rate=1 + self.PATTER * g) + [0.] * 14
        return self.robot.act(q, [gain * x for x in net.kp], [gain ** .5 * x for x in net.kd], m["q"], m["dq"])
