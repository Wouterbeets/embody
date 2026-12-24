"""The champion's two networks, unchanged, with reflexes around them. All knobs at 0 give the champion."""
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

KNOBS = dict(
    # slip reflexes: gate from s0 to s1 (m/s), averaged over slip_tau
    s0=.06, s1=.2, slip_tau=1., rate=0., crouch=0., brake=0., rise=0.,
    rate_all=0., dh_all=0.,                                 # the same, always on
    lean=0., lean0=.12,                                     # step toward a fall
    early_up=0.,                                            # give up walking below this uprightness
    kick=0., kick_s=.3,                                     # overdrive a new command
    stable=100, calm_z=.66, calm_up=.92, calm_v=.5, calm_w=1., calm_f=5.,      # when to hand over to walking
    carry=0., carry_s=1., low=0.,                           # after the handover: keep the speed, lower the hips
    spell=1250, up_gain=1., push=0., push_at=750, push_max=1.5, up_dh=0.,      # getting up
    vx=1., vxb=1., vy=1., wz=1., bx=0., by=0., bw=0., arc_w=1.)                # command table, never swept


class Controller:
    def __init__(self, spec, **knobs):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
            json.dump(spec, fh)
            fh.flush()
            self.robot = RobotModel(fh.name)
        lo, hi = self.robot.q_min, self.robot.q_max
        self.up, self.walk = PolicyRunner("getup_policy", lo, hi), PolicyRunner("loco_policy", lo, hi)
        self.down, self.good, self.low, self.flip, self.stuck = True, 0, 0, False, 0
        self.note, self.goal, self.jump, self.at = None, [0., 0., 0.], [0., 0., 0.], 0
        self.k = dict(KNOBS, **knobs)
        self.n, self.feet, self.slip, self.slow, self.gsum = 0, None, 0., 0., 0.

    def feel(self, b):
        """Speed of the loaded feet over the floor, averaged. Positions are rounded to 0.1 mm, so difference over 20 ms."""
        self.n += 1
        if self.n % 10:
            return
        now = (b["l_foot"], b["r_foot"])
        if self.feet:
            v = max((math.dist(p[:2], q[:2]) / .02 for p, q, f in zip(now, self.feet, b["foot_fn"]) if f > 80), default=None)
            if v is not None:
                v = min(v, 1.5)
                self.slip += .02 / self.k["slip_tau"] * (v - self.slip)
                self.slow += .02 / (3 * self.k["slip_tau"]) * (v - self.slow)
        self.feet = now

    def command(self, s):
        """The goal, corrected; and how strongly the floor slides, 0 to 1."""
        k, b, (vx, vy, wz) = self.k, s["body"], s["goal"]
        g = max(0., min(1., (self.slip - k["s0"]) / (k["s1"] - k["s0"])))
        if abs(vx) + abs(vy) + abs(wz) > .03:
            arc = vx and wz
            vx, vy, wz = vx * (k["vx"] if vx > 0 else k["vxb"]) + k["bx"], vy * k["vy"] + k["by"], wz * (k["arc_w"] if arc else k["wz"]) + k["bw"]
        if k["kick"]:
            if s["goal"] != self.goal:
                self.jump, self.goal, self.at = [a - c for a, c in zip(s["goal"], self.goal)], s["goal"], s["tick"]
            e = k["kick"] * (1 - g) * max(0., 1 - (s["tick"] - self.at) / (500 * k["kick_s"]))
            vx, vy, wz = (max(-c, min(c, a + e * j)) for a, j, c in zip((vx, vy, wz), self.jump, (1.2, .5, 1.3)))
            vx = max(-.6, vx)
        up = max(0., min(1., (self.slip - self.slow) / .05)) if k["rise"] else 0.
        f = 1 - k["brake"] * g - k["rise"] * g * up
        vx, vy, wz = vx * f, vy * f, wz * f
        if k["lean"]:
            w, x, y, z = b["pelvis_quat"]
            yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
            tx, ty = 2 * (x * z + w * y), 2 * (y * z - w * x)             # where the head points, in the world
            fx, fy = math.cos(yaw) * tx + math.sin(yaw) * ty, math.cos(yaw) * ty - math.sin(yaw) * tx
            t = math.hypot(fx, fy)
            if t > k["lean0"]:
                a = k["lean"] * (t - k["lean0"]) / t
                vx, vy = max(-.6, min(1.2, vx + a * fx)), max(-.5, min(.5, vy + a * fy))
        return (vx, vy, wz), g

    def act(self, s):
        b, m, k = s["body"], s["motors"], self.k
        z, fn = b["pelvis_pos"][2], b["foot_fn"]
        self.feel(b)
        if is_down(z, b["upright"], sum(fn)) or (not self.down and b["upright"] < k["early_up"]):
            if not self.down:
                self.up.reset()
                self.low, self.flip = 0, False
            self.down, self.good = True, 0
            self.low = self.low + 1 if z < .45 else 0
            self.stuck = self.stuck + 1 if z < .45 else 0
            if self.low >= k["spell"]:
                self.low, self.flip = 0, not self.flip
                self.up.reset()
        elif self.down:
            v, w = b["pelvis_vel"], b["pelvis_angvel"]
            calm = (z > k["calm_z"] and b["upright"] > k["calm_up"] and math.hypot(v[0], v[1]) < k["calm_v"]
                    and math.hypot(w[0], w[1]) < k["calm_w"] and min(fn) > k["calm_f"])
            self.good = self.good + 1 if calm else 0
            if self.good >= k["stable"]:
                self.down, self.since = False, 0
                self.walk.reset()
        run = self.up if self.down else self.walk
        self.note = "getup" if self.down else "walk"
        if self.down:
            q = run.step(mirror_state(s) if self.flip else s, dh=k["up_dh"]) + [0.] * 14
            q = mirror(q) if self.flip else q
        else:
            cmd, g = self.command(s)
            self.gsum += g                                                      # for the sweep's report
            self.since += 1
            fresh = max(0., 1 - self.since / (500 * k["carry_s"]))                     # 1 at the handover, 0 a second later
            if k["carry"] and fresh:                                            # keep stepping with the speed it got up with
                x, y, z = (sum(R[i] * v for R, v in zip(quat_rows(b["pelvis_quat"]), b["pelvis_vel"])) for i in range(3))
                c = k["carry"] * fresh
                cmd = (max(-.6, min(1.2, cmd[0] + c * x)), max(-.5, min(.5, cmd[1] + c * y)), cmd[2])
            q = run.step(s, cmd, k["dh_all"] - k["crouch"] * g - k["low"] * fresh, rate=1 + k["rate_all"] + k["rate"] * g) + [0.] * 14
        gain = 1.
        if self.down:                                                           # stuck on the floor: try harder, a little more each tick
            gain = k["up_gain"] + min(k["push_max"] - 1, k["push"] * max(0, self.stuck - k["push_at"]) / 500)
        return self.robot.act(q, [gain * x for x in run.net.kp], [gain ** .5 * x for x in run.net.kd], m["q"], m["dq"])
