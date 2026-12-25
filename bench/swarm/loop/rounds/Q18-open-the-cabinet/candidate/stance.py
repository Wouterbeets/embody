"""Planted stance: a CoM-balanced rise curve and an ankle/hip strategy that never steps.

Plant lends its legs to manipulation; Stand is the idle fallback when the learned policy is absent.
All feedback is on the true multi-body CoM.
"""
from __future__ import annotations

import math

from robot_core import DT, Kin, N, clamp

# (hip P, hip R, knee, ankle P, waist P, shoulder P, shoulder R, elbow) at rise 0, 0.5, 1
_RISE = ((-2.05, 0.14, 2.45, -0.84, 0.42, -1.55, 0.22, 1.45),
         (-1.45, 0.08, 1.90, -0.80, 0.35, -1.20, 0.22, 1.20),
         (-0.32, 0.03, 0.65, -0.36, 0.03, 0.10, 0.22, 0.80))
DOF = (0, 1, 2, 3, 4, 14, 15, 16, 17, 18)       # genome order: left side plus waist pitch
_FLIP = (1, -1, -1, 1, 1, 1, 1, -1, -1, 1)


def symmetric(vals):
    """Ten left-side values to a 43-joint posture."""
    q = [0.0] * N
    for d, v, f in zip(DOF, vals, _FLIP):
        q[d] = v
        if d != 14:
            q[d + (6 if d < 6 else 7)] = f * v
    q[5], q[11] = -0.25 * q[1], -0.25 * q[7]
    return q


def _balanced(s, aim=0.005):
    """The rise curve with hip pitch solved so the true CoM sits over the sole centre."""
    i, t = (0, 2 * s) if s < 0.5 else (1, 2 * s - 1)
    hp, hr, kn, ap, wp, sp, sr, el = (a + (b - a) * t for a, b in zip(_RISE[i], _RISE[i + 1]))
    lo, hi = hp - 0.3, min(hp + 0.9, 0.3)
    for _ in range(24):
        hp = 0.5 * (lo + hi)
        q = symmetric((hp, hr, 0.0, kn, ap, wp, sp, sr, 0.0, el))
        p = -0.5 * (hp + kn + ap)
        k = Kin(q, (math.cos(p), 0.0, math.sin(p), 0.0))
        ahead = k.com()[0] - k.point("l_foot")[0] - 0.035
        lo, hi = (hp, hi) if ahead > aim else (lo, hp)     # opening the hip rocks the trunk back
    return q


_CURVE = [_balanced(i / 20) for i in range(21)]


def squat_pose(s):
    x = clamp(s, 0.0, 1.0) * 20
    i = min(19, int(x))
    return [a + (b - a) * (x - i) for a, b in zip(_CURVE[i], _CURVE[i + 1])]


def smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Stander:
    """Rises along the balanced curve while ankles and hips keep the true CoM over the feet."""
    RISE = 0.45                 # curve per second
    LEAN_RATE = 0.03            # metres of CoM per second
    BOW_RATE = 0.15             # rad/s of trunk pitch at the hips
    TALL_RATE = 0.20            # rad/s of knee
    SAG = (7.0, 1.4, 0.35, 3.0, 0.3)      # forward: CoM error, its speed, lean, integral and its limit
    LAT = (7.0, 1.4, 0.35, 3.0, 0.2)      # sideways, the same
    ROLL = (0.08, 0.80, 0.25)               # sideways effort: ankle limit, hip share, hip limit

    def __init__(self, robot):
        self.robot = robot
        self.kp, self.kd = robot.gains("balance")
        self.reset()

    def reset(self):
        self.s, self.q0, self.t, self.ix, self.iy, self.bias = None, None, 0.0, 0.0, 0.0, None
        self.fwd = self.bow = self.tall = self.left = 0.0

    def legs(self, state, d, goal=1.0, planted=False, lean_to=0.0, bow_to=0.0, tall_to=0.0, left_to=0.0):
        """Full 43-joint target plus the sagittal effort; callers may replace the upper body.

        `bow_to` tilts the trunk forward at the hips (rad); the ankles take the hips back to balance it.
        `tall_to` straightens the knees (rad): knees come away from the cabinet, shoulders rise above the worktop.
        `left_to` carries the CoM to the left (m): a hand pushing right at worktop height unloads the right foot, and one
        foot alone cannot stop the push from spinning us round.
        `planted` keeps the feet exactly where walking left them instead of squaring the stance.
        """
        q = state["motors"]["q"]
        if self.s is None:
            knee = 0.5 * (q[3] + q[9])
            self.s = min(range(21), key=lambda i: abs(_CURVE[i][3] - knee)) / 20
            self.q0 = list(q)
            if planted:
                self.bias = [a - b for a, b in zip(q[:12], squat_pose(self.s))]
        self.t += DT
        w, c, s = d["w_world"], math.cos(d["yaw"]), math.sin(d["yaw"])
        roll_rate, pitch_rate = c * w[0] + s * w[1], c * w[1] - s * w[0]
        if d["margin"] > 0.015 and d["min_fn"] > 30.0 and abs(pitch_rate) < 0.8 and self.t > 0.25:
            self.s += clamp(goal - self.s, -self.RISE * DT, self.RISE * DT)
        t = squat_pose(self.s)
        self.fwd += clamp(lean_to - self.fwd, -self.LEAN_RATE * DT, self.LEAN_RATE * DT)
        self.left += clamp(left_to - self.left, -self.LEAN_RATE * DT, self.LEAN_RATE * DT)
        self.bow += clamp(bow_to - self.bow, -self.BOW_RATE * DT, self.BOW_RATE * DT)
        self.tall += clamp(tall_to - self.tall, -self.TALL_RATE * DT, self.TALL_RATE * DT)
        for a in (0, 6):
            t[a] += 0.5 * self.tall - self.bow
            t[a + 3] -= self.tall
            t[a + 4] += 0.5 * self.tall
        lean = d["pitch"] + t[0] + t[3] + t[4]      # pitch beyond what flat feet imply
        for i, b in enumerate(self.bias or ()):
            t[i] += b
        e, l = d["com_fwd"] - 0.005 - self.fwd, d["com_left"] - self.left
        (p, v, k, i, m), (P, V, K, I, M) = self.SAG, self.LAT
        self.ix = clamp(self.ix + i * e * DT, -m, m)
        self.iy = clamp(self.iy + I * l * DT, -M, M)
        sag = p * e + v * d["v_fwd"] + k * lean + 0.10 * pitch_rate + self.ix
        lat = P * l + V * d["v_left"] - K * d["roll"] - 0.08 * roll_rate + self.iy
        for a in (0, 6):
            t[a + 4] += clamp(sag, -0.35, 0.35)
            t[a] += clamp(0.35 * sag, -0.25, 0.25)
            t[a + 5] -= clamp(lat, -self.ROLL[0], self.ROLL[0])
            t[a + 1] += clamp(self.ROLL[1] * lat, -self.ROLL[2], self.ROLL[2])
        return t, sag

    def step(self, state, d, goal=1.0):
        t, sag = self.legs(state, d, goal)
        t[14] -= clamp(0.30 * sag, -0.2, 0.2)
        for a in (15, 22):
            t[a] += clamp(0.9 * sag, -0.7, 0.7)
        k = smooth(self.t / 0.25)
        if k < 1.0:
            t = [a + (b - a) * k for a, b in zip(self.q0, t)]
        return self.robot.act(t, self.kp, self.kd, state["motors"]["q"], state["motors"]["dq"])


class Stand:
    """Idle default whenever the robot is up; also lends its legs to manipulation."""
    GAP = 25                    # ticks; a telemetry fault is shorter, walking away and coming back is longer

    def __init__(self, ctx):
        self.ctx, self.body, self.lent, self.tick = ctx, Stander(ctx.robot), False, None

    def reset(self, reason="episode"):
        if reason == "episode":
            self.body.reset()

    def stand(self, state, upper17, dh=0.0, lean=0.0, bow=0.0, tall=0.0, left=0.0):
        """(q, kp, kd) for joints 0..28: balanced legs under the caller's waist and arms."""
        self.lent, tick = True, state.get("tick", 0)
        if self.tick is None or not 0 <= tick - self.tick <= self.GAP:
            self.body.reset()       # someone else moved the feet since
        self.tick = tick
        goal = clamp(1.0 + dh / 0.42, 0.45, 1.0)      # pelvis stays above the fall line
        t = self.body.legs(state, state["derived"], goal, planted=True, lean_to=clamp(lean, -0.04, 0.05), bow_to=clamp(bow, 0.0, 0.4), tall_to=clamp(tall, 0.0, 0.45), left_to=clamp(left, -0.06, 0.06))[0][:12] + list(upper17)
        return t, self.body.kp[:29], self.body.kd[:29]

    def propose(self, state):
        d = state["derived"]
        up = self.ctx.getup
        if getattr(up, "busy", False) or getattr(up, "active", False):
            self.body.reset()
            return None
        if self.lent:               # a task drove the legs last tick; do not integrate twice
            self.lent = False
            return {"stand": {"act": self.ctx.robot.hold(state["motors"]["q"], "balance"), "role": "idle", "want": 0.1}}
        return {"stand": {"act": self.body.step(state, d), "role": "idle", "want": 0.1}}


class Plant(Stand):
    """Legs for manipulation only: never steps, so a pull cannot turn the body. Proposes nothing."""

    def propose(self, state):
        return None
