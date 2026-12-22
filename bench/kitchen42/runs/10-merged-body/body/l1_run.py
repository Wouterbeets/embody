"""L1: learned whole-body velocity gait (stand, walk, turn, run, brake) at 50 Hz over the 500 Hz joint servos, and its pose driver."""
import math

from l0_net import DEC, Policy, mirrored
from l0_spec import DT, N_MOTORS, clamp, wrap_angle

FLIP_HEAD = (-1, 1, -1, 1, -1, 1, 1, -1, -1, 1, -1, 1, 1, -1, -1, 1)


CURVE = (0.77, 0.88)      # the run fades its drive earlier than a get-up: live jitter overshoots what the exact sim shows


class VelocityGait:
    """Policy(body state, commanded (vx, vy, yaw rate), gait clock) -> 29 joint targets. The hands stay relaxed."""

    def __init__(self, robot):
        self.net = net = Policy("run")
        self.q0, self.scale, self.gain, self.kp, self.kd = net.q0, net.scale, net.meta["gain"], net.kp, net.kd
        self.vmax, self.cad = net.meta["vmax"], net.meta.get("cad", 0.0)
        robot.curve = CURVE
        self.robot, self.lo, self.hi = robot, robot.q_min, robot.q_max
        self.reset()

    def reset(self):
        self.k, self.phase, self.rate, self.act, self.q = 0, 0.0, 1.0, [0.0] * 29, None
        self.cmd = (0.0, 0.0, 0.0)

    def step(self, state, axes, cmd):
        if self.k % DEC == 0:
            self._think(state["body"], state["motors"], axes, cmd)
        self.k += 1
        return list(self.robot.motor_curve(self.q, self.kp, self.kd, state["motors"])), self.kp, self.kd

    def _think(self, body, motors, axes, cmd):
        (xf, yl, zu), v, w = axes, body["pelvis_vel"], body["pelvis_angvel"]
        n = math.hypot(xf[0], xf[1]) or 1e-6
        c, s = xf[0] / n, xf[1] / n
        vx, vy = v[0] * c + v[1] * s, -v[0] * s + v[1] * c
        speed = math.hypot(vx, vy)

        def still(u):
            return abs(u[0]) + abs(u[1]) + abs(u[2]) < 0.05 and speed < 0.4

        if self.k and not still(self.cmd):
            pace = max(math.hypot(self.cmd[0], self.cmd[1]) + 0.3 * abs(self.cmd[2]), speed)
            self.phase = (self.phase + DEC * DT * (1.1 + 0.28 * pace) * self.rate) % 1.0
        self.cmd = cmd
        rest = still(cmd)
        th = 2.0 * math.pi * self.phase
        q, dq = motors["q"], motors["dq"]
        head = [0.25 * w[0], 0.25 * w[1], 0.25 * w[2], -xf[2], -yl[2], -zu[2], 0.3 * cmd[0], cmd[1], 0.5 * cmd[2],
                0.3 * vx, vy, v[2], 5.0 * (body["pelvis_pos"][2] - 0.75),
                0.0 if rest else math.sin(th), 0.0 if rest else math.cos(th), 1.0 if rest else 0.0]
        parts = [[q[i] - self.q0[i] for i in range(29)], [0.05 * dq[i] for i in range(29)], [0.5 * a for a in self.act]]
        flip = self.phase >= 0.5        # the second half of a stride is the mirror image of the first: one network, exact symmetry
        if flip:
            head, parts = [f * h for f, h in zip(FLIP_HEAD, head)], [mirrored(v) for v in parts]
        y = self.net([g * v for g, v in zip(self.gain, (*head, *parts[0], *parts[1], *parts[2]))])
        self.act = mirrored(y) if flip else list(y[:29])
        self.rate = 1.0 + self.cad * clamp(0.5 * y[29], -1.0, 1.0)       # the policy sets its own cadence around the nominal clock
        self.q = [clamp(self.q0[i] + self.scale[i] * self.act[i], self.lo[i], self.hi[i]) for i in range(29)] + [0.0] * (N_MOTORS - 29)


DRIVE = {"v": 1.2, "lead": 5.0, "decel": 3.0, "acc": 0.7, "face": 0.9, "near_v": 0.45, "k_near": 1.6, "k_yaw": 4.0, "yr": 1.4, "yr_fast": 0.8, "k_line": 0.4, "keep": 1.35, "k_side": 0.9, "plant_p": 0.10, "plant_y": 0.10, "calm_v": 0.18, "settle_s": 0.40}


class RunWalker:
    """Drives the pelvis to (x, y, yaw) with VelocityGait; same contract as l1_omni.PoseWalker."""

    def __init__(self, robot):
        self.gait, self.n = VelocityGait(robot), dict(DRIVE)
        self.reset()

    def reset(self, q_now=None):
        self.gait.reset()
        self.mode, self.t, self.pace = "go", 0.0, None

    def command(self, state, axes, goal, through):
        n, body = self.n, state["body"]
        yaw = math.atan2(axes[0][1], axes[0][0])
        dx, dy = goal[0] - body["pelvis_pos"][0], goal[1] - body["pelvis_pos"][1]
        dist = math.hypot(dx, dy)
        if through:                 # run along the goal's own line: steer and side-step the cross-track error away
            c, s = math.cos(goal[2]), math.sin(goal[2])
            off, slip = dx * s - dy * c, body["pelvis_vel"][1] * c - body["pelvis_vel"][0] * s
            ye = wrap_angle(goal[2] - clamp(n["k_line"] * off, -0.5, 0.5) - yaw)
            yr = n["yr"] if abs(ye) > 0.6 else n["yr_fast"]
            now = max(0.0, body["pelvis_vel"][0] * c + body["pelvis_vel"][1] * s)
            return (min(n["v"], now + n["lead"]) * min(1.0, n["keep"] * max(0.0, math.cos(ye)) ** 3), clamp(-n["k_side"] * off - 0.3 * slip, -0.2, 0.2), clamp(n["k_yaw"] * ye, -yr, yr)), dist, ye
        if dist > n["face"]:
            ye = wrap_angle(math.atan2(dy, dx) - yaw)
            v = min(n["v"], math.sqrt(2.0 * n["acc"] * max(0.0, dist - 0.4)) + 0.3)
            yr = n["yr"] if v < 1.6 or abs(ye) > 0.5 else n["yr_fast"]
            return (v * max(0.0, math.cos(ye)) ** 3, 0.0, clamp(n["k_yaw"] * ye, -yr, yr)), dist, ye
        ye = wrap_angle(goal[2] - yaw)
        c, s, k, m = math.cos(yaw), math.sin(yaw), n["k_near"], n["near_v"]
        return (clamp(k * (dx * c + dy * s), -m, m), clamp(k * (dy * c - dx * s), -m, m), clamp(n["k_yaw"] * ye, -n["yr"], n["yr"])), dist, ye

    def step(self, state, q_cmd, goal, through=False):
        n, axes = self.n, state["derived"]["axes"]
        cmd, dist, ye = self.command(state, axes, goal, through)
        v = state["body"]["pelvis_vel"]
        if self.mode == "go" and not through and dist < n["plant_p"] and abs(ye) < n["plant_y"]:
            self.mode, self.t = "plant", 0.0
        if self.mode == "plant":
            c, s = math.cos(goal[2]), math.sin(goal[2])
            self.pace = max(0.0, (self.pace if self.pace is not None else v[0] * c + v[1] * s) - n["decel"] * DT)      # brake down a ramp, holding the line, then stand
            cmd = (self.pace, 0.0, clamp(n["k_yaw"] * wrap_angle(goal[2] - math.atan2(axes[0][1], axes[0][0])), -0.4, 0.4)) if self.pace > 0.3 else (0.0, 0.0, 0.0)
            self.t = self.t + DT if math.hypot(v[0], v[1]) < n["calm_v"] else 0.0
        q, kp, kd = self.gait.step(state, axes, cmd)
        return q, kp, kd, self.mode == "plant" and self.t >= n["settle_s"]
