"""Get-up network until nearly up, walking network from there; speed carry-over, stiffness ramp, patter on ice."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "nets"))
from net import Net  # noqa: E402

P = dict(up_z=0.50, up_c=0.83, feet=200.0,          # handover to the walker
         again_z=0.62, again_c=0.90,                # the same after a handover that failed within 1.5 s
         k_waist=48.0, k_hip=18.0, tau_max=60.0,
         k_ankle=30.0, ankle_max=14.0, k_roll=20.0, roll_max=8.0,      # yaw damping while walking, Nm per rad/s
         lost_z=0.42, lost_c=0.50,                  # walker loses the body
         fade=1.0,
         ready=0.8, creep=0.04, hurry=0.3, hurry_s=0.6)                     # step on the spot this long before the first command at 7 s
SWAP = list(range(6, 12)) + list(range(0, 6)) + [12, 13, 14] + list(range(22, 29)) + list(range(15, 22))
LEG, ARM = [1, -1, -1, 1, 1, -1], [1, -1, -1, 1, -1, 1, -1]
SIGN = LEG + LEG + [-1, -1, 1] + ARM + ARM


def clip(x, a, b):
    return a if x < a else b if x > b else x


def mirror(v):
    return [v[SWAP[i]] * SIGN[i] for i in range(29)]


def up_row(q):
    w, x, y, z = q
    return [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]


def to_body(q, v):
    w, x, y, z = q
    a, b, c = v
    return [(1 - 2 * (y * y + z * z)) * a + 2 * (x * y + w * z) * b + 2 * (x * z - w * y) * c,
            2 * (x * y - w * z) * a + (1 - 2 * (x * x + z * z)) * b + 2 * (y * z + w * x) * c,
            2 * (x * z + w * y) * a + 2 * (y * z - w * x) * b + (1 - 2 * (x * x + y * y)) * c]


class Controller:
    def __init__(self, spec):
        self.nets = {"getup": Net("getup"), "walk": Net("walk")}
        J = spec["joints"]
        self.lim = [(j["q_min"], j["q_max"]) for j in J]
        self.mode = "getup"
        self.mirrored = False
        self.low = 0.0       # seconds in a row below 0.45 m
        self.stuck = 0.0     # same, but restarted at each mirrored restart
        self.slip = 0.0
        self.feet_old = None
        self.n = 0           # global tick
        self.switches = 0
        self.failed = False
        self.goal, self.t_goal, self.jump = [0.0, 0.0, 0.0], -9.0, 0.0      # last command, its time, its step
        self.eff = None      # command the walker is following, None when it stands
        self.restart(0.0)

    def restart(self, t):
        self.k, self.prev, self.phase, self.t0 = 0, None, 0.0, t

    def act(self, s):
        b, m, t = s["body"], s["motors"], s["t"]
        z, c = b["pelvis_pos"][2], b["upright"]
        fl, fr = b["foot_fn"]
        if self.n % 10 == 0:
            self.watch_feet(b, fl, fr)
        self.n += 1

        if z < 0.45:
            self.low += 0.002
            self.stuck += 0.002
        else:
            self.low = self.stuck = 0.0
        if self.mode == "walk":
            if c < P["lost_c"] or z < P["lost_z"]:
                self.mode, self.mirrored = "getup", False
                self.failed = t - self.t0 < 1.5
                self.low = self.stuck = 0.0
                self.switches += 1
                self.restart(t)
        else:
            up_z, up_c = (P["again_z"], P["again_c"]) if self.failed else (P["up_z"], P["up_c"])
            if z > up_z and c > up_c and (z > 0.55 or fl + fr > P["feet"]):
                self.mode = "walk"
                self.switches += 1
                self.restart(t)
            elif self.stuck > 2.5:
                self.mirrored = not self.mirrored
                self.stuck = 0.0
                self.restart(t)

        cmd = None
        if self.k % 10 == 0:
            cmd = self.decide(b, m, s["goal"], t)
        elif self.mode == "getup" and z >= 0.45 and self.boost > 1.0:
            cmd = self.gains()
        self.k += 1
        if self.mode == "walk":
            cmd = cmd or {}
            cmd["tau"] = self.yaw_damping(b, c, fl, fr, t)
        return cmd

    def yaw_damping(self, b, c, fl, fr, t):
        """Turn the pelvis against its own yaw wobble, with the trunk and the standing leg as reaction masses."""
        tau = [0.0] * 43
        since = t - self.t_goal
        if self.eff is None and c > 0.9 and since < 0.8:        # brake while coming to a stop
            vx = to_body(b["pelvis_quat"], b["pelvis_vel"])[0]
            a = clip(P["k_ankle"] * vx, -P["ankle_max"], P["ankle_max"]) * clip((0.8 - since) / 0.2, 0, 1) * clip(t - self.t0, 0, 1)
            for j, f in ((4, fl), (10, fr)):
                tau[j] = a * clip(f / 300, 0, 1)
        if self.eff is not None and c > 0.9:
            e = (b["pelvis_angvel"][2] - self.eff[2]) * clip(t - self.t0, 0, 1)
            m = P["tau_max"]
            tau[12] = clip(P["k_waist"] * e, -m, m)
            for j, f, load in ((2, fl, fl + fr), (8, fr, fl + fr)):
                tau[j] = clip(P["k_hip"] * e, -m, m) * (f / load if load > 50 else 0.0)
            # shift the pressure point under the standing foot backwards to speed up, forwards to slow down
            vel, on = to_body(b["pelvis_quat"], b["pelvis_vel"]), clip(t - self.t0, 0, 1)
            top = P["ankle_max"]
            if since < 1.0 and self.eff[0] > 0:     # a long push at the start of a fast walk stalls the walker: kick, then let it lean
                top -= 9.0 * clip((since - 0.1) / 0.15, 0, 1) * clip((1.0 - since) / 0.2, 0, 1)
            a = clip(-P["k_ankle"] * (self.eff[0] - vel[0]) * on, -top, P["ankle_max"])
            r = clip(P["k_roll"] * (self.eff[1] - vel[1]) * on, -P["roll_max"], P["roll_max"])
            for j, f in ((4, fl), (10, fr)):
                tau[j] = a * clip(f / 300, 0, 1)
                tau[j + 1] = r * clip(f / 300, 0, 1)
        return tau

    def watch_feet(self, b, fl, fr):
        new = (b["l_foot"][:2], b["r_foot"][:2])
        if self.feet_old:
            v = [math.hypot(n[0] - o[0], n[1] - o[1]) / 0.02 for n, o, f in zip(new, self.feet_old, (fl, fr)) if f > 80]
            if v:
                self.slip += 0.02 * (min(max(v), 1.5) - self.slip)
        self.feet_old = [list(p) for p in new]

    def gains(self):
        self.boost = f = clip(1 + 0.5 * (self.low - 0.6), 1.0, 1.5) if self.mode == "getup" else 1.0
        net = self.nets[self.mode]
        return {"kp": [k * f for k in net.kp], "kd": [k * math.sqrt(f) for k in net.kd]}

    def decide(self, b, m, goal, t):
        net, walk = self.nets[self.mode], self.mode == "walk"
        q, dq = list(m["q"][:29]), list(m["dq"][:29])
        quat, w = b["pelvis_quat"], list(b["pelvis_angvel"])
        up, vel = up_row(quat), to_body(quat, b["pelvis_vel"])
        fl, fr = b["foot_fn"]
        flip = self.mirrored and not walk
        if flip:
            q, dq = mirror(q), mirror(dq)
            up[1], vel[1], w[0], w[2], fl, fr = -up[1], -vel[1], -w[0], -w[2], fr, fl
        if self.prev is None:
            self.prev = [clip((q[i] - net.q0[i]) / net.scale[i], -8, 8) for i in range(29)]

        cmd, sc = [0.0, 0.0, 0.0], [0.0, 0.0]
        if walk:
            left = max(0.0, 1 - (t - self.t0) / P["fade"])
            cmd = list(goal)
            if self.goal != cmd:
                self.jump = math.hypot(*cmd[:2]) - math.hypot(*self.goal[:2])
                self.goal, self.t_goal = list(goal), t
            if left > 0:
                cmd[0] = clip(goal[0] + left * vel[0], -0.6, 1.2)
                cmd[1] = clip(goal[1] + left * vel[1], -0.5, 0.5)
            if left == 0 and not any(goal) and 7.0 - P["ready"] <= t < 6.999:
                cmd[0] = P["creep"]
            if sum(map(abs, cmd)) > 0.03:
                rate = 1.45 + 0.35 * math.hypot(cmd[0], cmd[1])
                f = 0.4 * clip((self.slip - 0.12) / 0.08, 0, 1)
                if t - self.t_goal < P["hurry_s"]:      # shorter steps while the speed changes
                    f = max(f, P["hurry"] * clip(self.jump / 0.5, 0, 1))
                rate *= 1 + f
                self.phase = (self.phase + 0.02 * rate) % 1.0
                sc = [math.sin(2 * math.pi * self.phase), math.cos(2 * math.pi * self.phase)]
            else:
                cmd = [0.0, 0.0, 0.0]
            self.eff = cmd if any(cmd) else None
        obs = (up + [0.25 * x for x in w] + vel + [b["pelvis_pos"][2]] + cmd + [0.0] + sc
               + [float(fl > 5), float(fr > 5)] + [q[i] - net.q0[i] for i in range(29)]
               + [0.05 * x for x in dq] + [0.25 * x for x in self.prev])
        out = net([clip(x, -20, 20) for x in obs])
        raw = [net.q0[i] + net.scale[i] * clip(out[i], -10, 10) for i in range(29)]
        if flip:
            raw = mirror(raw)
        kept = [clip(raw[i], self.lim[i][0] + 0.1, self.lim[i][1] - 0.1) for i in range(29)]
        sent = [clip(raw[i], self.lim[i][0] + 0.03, self.lim[i][1] - 0.03) for i in range(29)]
        if flip:
            kept = mirror(kept)
        self.prev = [(kept[i] - net.q0[i]) / net.scale[i] for i in range(29)]
        self.note = [self.mode + ("M" if flip else ""), round(b["upright"], 3), round(self.slip, 3), self.switches]
        return {"q": sent + [0.0] * 14, "tau": [0.0] * 43, **self.gains()}
