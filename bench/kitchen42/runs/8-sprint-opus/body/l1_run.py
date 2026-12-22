"""L1: learned whole-body velocity gait (stand, walk, turn, run, brake) at 50 Hz over the 500 Hz joint servos, and its pose driver."""
import array
import ctypes
import json
import math
from pathlib import Path

from l0_spec import DT, N_MOTORS, clamp, wrap_angle

HERE = Path(__file__).resolve().parent
DEC = 10             # servo ticks per policy step
PAD = 128            # network input width
MIRROR = [*range(6, 12), *range(6), 12, 13, 14, *range(22, 29), *range(15, 22)]      # left <-> right joint
FLIP = [-1.0 if i in (1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28) else 1.0 for i in range(29)]
FLIP_HEAD = (-1, 1, -1, 1, -1, 1, 1, -1, -1, 1, -1, 1, 1, -1, -1, 1)


def mirrored(v):
    return [FLIP[i] * v[MIRROR[i]] for i in range(29)]


class VelocityGait:
    """Policy(body state, commanded (vx, vy, yaw rate), gait clock) -> 29 joint targets. The hands stay relaxed."""

    def __init__(self, robot):
        meta = json.loads((HERE / "run_policy.json").read_text(encoding="utf-8"))
        self.q0, self.scale, self.gain, self.dims = meta["q0"], meta["scale"], meta["gain"], (ctypes.c_int * len(meta["dims"]))(*meta["dims"])
        raw = array.array("f")
        raw.frombytes((HERE / "run_policy.bin").read_bytes())
        self.w = (ctypes.c_float * len(raw)).from_buffer(raw)
        self.lib = ctypes.CDLL(str(HERE / "librun_policy.so"))
        self.x, self.y = (ctypes.c_float * PAD)(), (ctypes.c_float * meta["dims"][-1])()
        self.vmax = meta["vmax"]
        self.kp, self.kd = meta["kp"] + [1.5] * 14, meta["kd"] + [0.15] * 14
        self.lo, self.hi = robot.q_min, robot.q_max
        self.reset()

    def reset(self):
        self.k, self.phase, self.act, self.q = 0, 0.0, [0.0] * 29, None
        self.cmd = (0.0, 0.0, 0.0)

    def step(self, state, axes, cmd):
        if self.k % DEC == 0:
            self._think(state["body"], state["motors"], axes, cmd)
        self.k += 1
        return list(self.q), self.kp, self.kd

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
            self.phase = (self.phase + DEC * DT * (1.1 + 0.28 * pace)) % 1.0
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
        x = self.x
        for i, v in enumerate((*head, *parts[0], *parts[1], *parts[2])):
            x[i] = self.gain[i] * v
        self.lib.policy(self.w, self.dims, len(self.dims) - 1, x, self.y)
        self.act = mirrored(self.y) if flip else list(self.y[:29])
        self.q = [clamp(self.q0[i] + self.scale[i] * self.act[i], self.lo[i], self.hi[i]) for i in range(29)] + [0.0] * (N_MOTORS - 29)


DRIVE = {"v": 1.2, "lead": 1.6, "brake": 1.3, "acc": 1.2, "face": 0.9, "near_v": 0.45, "k_near": 1.6, "k_yaw": 2.5, "yr": 1.4, "yr_fast": 0.45, "k_line": 0.9, "k_side": 0.9, "plant_p": 0.10, "plant_y": 0.10, "calm_v": 0.18, "settle_s": 0.40}


class RunWalker:
    """Drives the pelvis to (x, y, yaw) with VelocityGait; same contract as l1_omni.PoseWalker."""

    def __init__(self, robot):
        self.gait, self.n = VelocityGait(robot), dict(DRIVE)
        self.reset()

    def reset(self, q_now=None):
        self.gait.reset()
        self.mode, self.t = "go", 0.0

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
            return (min(n["v"], now + n["lead"]) * max(0.0, math.cos(ye)) ** 3, clamp(-n["k_side"] * off - 0.3 * slip, -0.2, 0.2), clamp(n["k_yaw"] * ye, -yr, yr)), dist, ye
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
            now = v[0] * c + v[1] * s       # brake by asking for a little less than the present speed, holding the line, then stand
            cmd = (now - n["brake"], 0.0, clamp(n["k_yaw"] * wrap_angle(goal[2] - math.atan2(axes[0][1], axes[0][0])), -0.4, 0.4)) if now > n["brake"] + 0.2 else (0.0, 0.0, 0.0)
            self.t = self.t + DT if math.hypot(v[0], v[1]) < n["calm_v"] else 0.0
        q, kp, kd = self.gait.step(state, axes, cmd)
        return q, kp, kd, self.mode == "plant" and self.t >= n["settle_s"]
