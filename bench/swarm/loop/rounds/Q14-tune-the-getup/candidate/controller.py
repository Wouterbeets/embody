"""The kitchen champion's legs on a bare floor: its get-up policy, then its walking policy.

Both networks and the policy code come from bench/kitchen60/runs/2-unknown-k54/body. Tuned on a CPU since: the last layer and motor gains of
both, and how loudly the walking network hears its inputs (Q06 and Q14, see REPORT.md). Their other layers are untouched.

Walking takes over after a calm stand, or 0.3 s after the body first stood if calm never comes: most falls came from waiting longer.
In that second case it starts with the body's own speed as its command, fading out over a second (Q05's catch).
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
from robot_core import RobotModel, is_down, mirror   # noqa: E402


class Controller:
    STABLE, SPELL = 100, 1250       # as in the champion's GetUp rung
    WAIT, CATCH = 150, 500          # ticks from first standing to the handover without calm; ticks over which its speed fades from the command

    def __init__(self, spec):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
            json.dump(spec, fh)
            fh.flush()
            self.robot = RobotModel(fh.name)
        lo, hi = self.robot.q_min, self.robot.q_max
        self.up, self.walk = PolicyRunner("getup_policy", lo, hi), PolicyRunner("loco_policy", lo, hi)
        self.down, self.good, self.low, self.flip = True, 0, 0, False
        self.stood, self.since = 0, self.CATCH
        self.note = None

    def command(self, s):
        """The goal, plus what is left of the speed it got up with, inside the range the network was trained on."""
        vx, vy, wz = s["goal"]
        self.since += 1
        left = 1 - self.since / self.CATCH
        if left <= 0:
            return vx, vy, wz
        R, v = quat_rows(s["body"]["pelvis_quat"]), s["body"]["pelvis_vel"]
        x, y = (sum(R[i][j] * v[i] for i in range(3)) for j in (0, 1))
        return max(-.6, min(1.2, vx + left * x)), max(-.5, min(.5, vy + left * y)), wz

    def act(self, s):
        b, m = s["body"], s["motors"]
        z, fn = b["pelvis_pos"][2], b["foot_fn"]
        if is_down(z, b["upright"], sum(fn)):
            if not self.down:
                self.up.reset()
                self.low, self.flip = 0, False
            self.down, self.good, self.stood = True, 0, 0
            self.low = self.low + 1 if z < .45 else 0
            if self.low >= self.SPELL:
                self.low, self.flip = 0, not self.flip
                self.up.reset()
        elif self.down:
            v, w = b["pelvis_vel"], b["pelvis_angvel"]
            calm = z > .66 and b["upright"] > .92 and math.hypot(v[0], v[1]) < .5 and math.hypot(w[0], w[1]) < 1. and min(fn) > 5.
            self.good = self.good + 1 if calm else 0
            if self.stood or (z > .6 and b["upright"] > .85):
                self.stood += 1
            catch = self.stood > self.WAIT and z > .5 and b["upright"] > .75
            if self.good >= self.STABLE or catch:
                self.down, self.since = False, self.CATCH if self.good >= self.STABLE else 0
                self.walk.reset()
        run = self.up if self.down else self.walk
        self.note = "getup" if self.down else "walk"
        if self.down:
            q = run.step(mirror_state(s) if self.flip else s) + [0.] * 14
            q = mirror(q) if self.flip else q
        else:
            q = run.step(s, self.command(s)) + [0.] * 14
        return self.robot.act(q, run.net.kp, run.net.kd, m["q"], m["dq"])
