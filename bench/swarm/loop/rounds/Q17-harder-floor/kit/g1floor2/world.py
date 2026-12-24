#!/usr/bin/env python3
"""The G1's floor, version 2: random command times, late and noisy senses, a watched torso, exact stops and loaded hands.

    world.py BODY FAMILY SEED [LOG]

Physics, motors, robot and the first five families are version 1's (../g1floor/world.py), which this file doesn't change. New in the state:
"spot" [forward m, left m, turn rad] still to go, or null; "arms" 14 targets for joints 15 to 28 that another controller now holds, or null.
A body made for version 1 can ignore both.
"""
from __future__ import annotations

import importlib.util
import json
import math
import random
import sys
from collections import deque
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cage import Body, BodyError  # noqa: E402

_spec = importlib.util.spec_from_file_location("g1floor_v1", Path(__file__).resolve().parents[1] / "g1floor/world.py")
v1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v1)

DT, N, N_BODY, EPISODE_S = v1.DT, v1.N, v1.N_BODY, 22.0
FAMILIES = (*v1.FAMILIES, "spot", "hands")
FIRST_S, LENGTH_S, SPOT_S = (6., 8.), (2., 4.), (4., 6.)    # when commands start, how long one lasts, how long one spot lasts
GYRO, TILT, SPEED = .2, .05, 1.5            # rad/s, rad, rad/s: ranges G1 controllers are trained with; a trial has 0.3 to 1 times these
NOISE_S, DELAY_S = .01, (.004, .02)         # how long noise remembers itself; how late the whole sensed state is
HOLD = .4                                   # share of a spot's time, at its end, in which the robot should stand there
ARMS_OUT = [-.55, .2, 0., .35, 0., 0., 0., -.55, -.2, 0., .35, 0., 0., 0.]      # hands in front of the belly, palms level
ARM_KP, ARM_KD, ARMS_S, HAND_KG = 60., 3., .7, 1.
SHAKE_FROM = None                           # rad/s of torso sway that nobody is blamed for
KP_CAP, KD_CAP = np.r_[np.full(N_BODY, 250.), np.full(14, 25.)], np.r_[np.full(N_BODY, 40.), np.full(14, 5.)]


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def yaw_of(q):
    w, x, y, z = q
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


class G1Floor2(v1.G1Floor):
    def __init__(self, seed, family="plain", episode_s=EPISODE_S):
        if family not in FAMILIES:
            raise ValueError(f"family must be one of {FAMILIES}")
        super().__init__(seed, family if family in v1.FAMILIES else "plain", episode_s)
        self.family = family
        r = random.Random(f"2:{family}:{seed}")
        # commands: (start tick, velocity goal or None, spot offset or None)
        self.first = t = int(r.uniform(*FIRST_S) / DT)
        self.plan = []
        while t < self.ticks:
            if family == "spot":
                d, a = r.uniform(.1, .5), r.uniform(-math.pi, math.pi)
                self.plan.append((t, None, (d * math.cos(a), d * math.sin(a), r.uniform(-.5, .5))))
                t += int(r.uniform(*SPOT_S) / DT)
            else:
                self.plan.append((t, self._goal(r), None))
                t += int(r.uniform(*LENGTH_S) / DT)
        if family == "spot" and self.ticks - self.plan[-1][0] < SPOT_S[0] / DT:
            self.plan.pop()                             # too short to get there: the last spot simply lasts longer
        self.k, self.spot = -1, None
        # senses
        size = r.uniform(.3, 1.)
        rng = self.noise_rng = np.random.default_rng(r.getrandbits(64))
        self.noise_size = size * np.r_[np.full(3, GYRO), np.full(2, TILT), np.full(N, SPEED)] / math.sqrt(3)
        self.tilt_bias = size * TILT * .4 * rng.uniform(-1, 1, 2)
        self.keep = math.exp(-DT / NOISE_S)
        self.noise = rng.standard_normal(len(self.noise_size))
        self.late = int(round(r.uniform(*DELAY_S) / DT))
        self.past = deque(maxlen=self.late + 1)
        # hands
        self.arms_at = self.first - int(1. / DT) if family == "hands" else self.ticks + 1
        self.arms, self.arms_from, self.loaded = None, None, False
        self.sway_sum = self.sway_n = 0
        self.score_n = 0
        self.foot_of = [self.feet.index(b) if b in self.feet else -1 for b in self.m.geom_bodyid.tolist()]

    # ------------------------------------------------------------ the task ---

    def _advance(self):
        """Move on to the command that holds at this tick."""
        while self.k + 1 < len(self.plan) and self.t >= self.plan[self.k + 1][0]:
            self.k += 1
            to = self.plan[self.k][2]
            if to:                  # the spot is laid out from where the robot is now
                x, y, a = *self.d.qpos[:2].tolist(), yaw_of(self.d.qpos[3:7].tolist())
                c, s = math.cos(a), math.sin(a)
                self.spot = (x + c * to[0] - s * to[1], y + s * to[0] + c * to[1], wrap(a + to[2]))

    @staticmethod
    def _to_go(spot, x, y, a):
        c, s = math.cos(a), math.sin(a)
        dx, dy = spot[0] - x, spot[1] - y
        return c * dx + s * dy, c * dy - s * dx, wrap(spot[2] - a)

    def goal(self):
        self._advance()
        if self.k < 0:
            return (0., 0., 0.)
        if self.spot is None:
            return self.plan[self.k][1]
        x, y, a = self._to_go(self.spot, *self.d.qpos[:2].tolist(), yaw_of(self.d.qpos[3:7].tolist()))
        v = math.hypot(x, y)        # a plain planner: speed in proportion to the distance
        cut = min(1., .35 / (1.5 * v)) if v > 1e-9 else 1.
        return (1.5 * x * cut, 1.5 * y * cut, max(-.8, min(.8, 1.5 * a)))

    # ---------------------------------------------------------- the senses ---

    def _foot_forces(self):
        d, fn, w = self.d, [0., 0.], np.zeros(6)
        for i, (a, b) in enumerate(d.contact.geom.tolist()):
            for k in {self.foot_of[a], self.foot_of[b]} - {-1}:
                mujoco.mj_contactForce(self.m, d, i, w)
                fn[k] += max(0., float(w[0]))
        return fn

    def observe(self):
        d = self.d
        r = lambda v, n: [round(x, n) for x in v.tolist()]      # noqa: E731
        self.noise = self.keep * self.noise + math.sqrt(1 - self.keep ** 2) * self.noise_rng.standard_normal(len(self.noise))
        e = self.noise * self.noise_size
        # tilt error: a small extra turn about the pelvis' own x and y axes
        ax, ay = (.5 * (e[3:5] + self.tilt_bias)).tolist()
        w, x, y, z = d.qpos[3:7].tolist()
        q = [w - x * ax - y * ay, x + w * ax - z * ay, y + w * ay + z * ax, z + x * ay - y * ax]
        n = math.sqrt(sum(v * v for v in q))
        q = [v / n for v in q]
        up, high = 1 - 2 * (q[1] * q[1] + q[2] * q[2]), float(d.qpos[2])
        goal = self.goal()
        spot = self._to_go(self.spot, *d.qpos[:2].tolist(), yaw_of(q)) if self.spot else None
        self.past.append({
            "body": {"pelvis_pos": r(d.qpos[:3], 4), "pelvis_quat": [round(v, 4) for v in q], "pelvis_vel": r(d.qvel[:3], 3),
                     "pelvis_angvel": r(d.qvel[3:6] + e[:3], 3), "upright": round(up, 4), "fallen": high < .45 or up < .45,
                     "foot_fn": [round(v, 1) for v in self._foot_forces()], "valid": True,
                     "l_hand": r(d.xpos[self.hands[0]], 4), "r_hand": r(d.xpos[self.hands[1]], 4),
                     "l_foot": r(d.xpos[self.feet[0]], 4), "r_foot": r(d.xpos[self.feet[1]], 4)},
            "motors": {"q": r(d.qpos[self.qa], 4), "dq": r(d.qvel[self.va] + e[5:], 3), "tau": r(d.actuator_force[self.aa], 2)}})
        # the command is fresh; everything the robot senses about itself is late
        return {"t": round(self.t * DT, 3), "tick": self.t, "goal": [round(v, 4) for v in goal],
                "spot": [round(v, 4) for v in spot] if spot else None, "arms": self.arms, **self.past[0]}

    # -------------------------------------------------------- the physics ---

    def _take(self, cmd):
        """Version 1's rule: a missing or malformed part leaves the previous one in force."""
        if not isinstance(cmd, dict):
            return
        for k, cap in (("q", None), ("kp", KP_CAP), ("kd", KD_CAP), ("tau", None)):
            v = cmd.get(k)
            if v is None:
                continue
            try:
                v = np.array(v, float)
            except (TypeError, ValueError):
                v = np.zeros(0)
            if v.shape != (N,) or not np.isfinite(v).all():
                self.bad += 1
                continue
            if cap is not None:
                v = np.minimum(np.maximum(v, 0), cap)
            self.cmd[k] = np.minimum(np.maximum(v, self.lo), self.hi) if k == "q" else v

    def _hold_arms(self, tau):
        """In `hands`, someone else holds the arms, but only of a robot that stands. The load comes into the hands once."""
        d = self.d
        standing = d.qpos[2] > .6 and 1 - 2 * float(d.qpos[4] ** 2 + d.qpos[5] ** 2) > .85
        if self.t < self.arms_at or not standing:
            if self.arms is not None and (d.qpos[2] < .45):
                self.arms = self.arms_from = None
            if self.arms is None:
                return
        if self.arms is None:
            self.arms, self.arms_from = list(ARMS_OUT), (self.t, d.qpos[self.qa[15:29]].copy())
        if not self.loaded:
            for h in self.hands:
                self.m.body_mass[h] += HAND_KG
            mujoco.mj_setConst(self.m, mujoco.MjData(self.m))
            self.loaded = True
        a = min(1., (self.t - self.arms_from[0]) * DT / ARMS_S)
        want = (1 - a) * self.arms_from[1] + a * np.array(ARMS_OUT)
        hold = ARM_KP * (want - d.qpos[self.qa[15:29]]) - ARM_KD * d.qvel[self.va[15:29]] + d.qfrc_bias[self.va[15:29]]
        tau[15:29] = np.minimum(np.maximum(hold, -self.tmax[15:29]), self.tmax[15:29])

    def step(self, cmd):
        self._take(cmd)
        d, c = self.d, self.cmd
        goal = self.goal()
        tau = c["kp"] * (c["q"] - d.qpos[self.qa]) - c["kd"] * d.qvel[self.va] + c["tau"]
        tau = np.minimum(np.maximum(tau, -self.tmax), self.tmax) * self.strength
        if self.family == "hands":
            self._hold_arms(tau)
        d.ctrl[self.aa] = tau
        d.xfrc_applied[self.torso, :2] = self.push if 0 <= self.t - self.push_at < 50 and self.push_at >= 0 else 0.
        mujoco.mj_step(self.m, d)
        self.t += 1
        self._judge(goal, tau)
        return self.t < self.ticks

    # ------------------------------------------------------------ the score ---

    def _judge(self, goal, tau):
        d = self.d
        x, y, high, w, qx, qy, qz = d.qpos[:7].tolist()
        up = 1 - 2 * (qx * qx + qy * qy)
        standing = high > .6 and up > .85
        if standing:
            self.up_ticks += 1
            if self.stood_at < 0:
                self.stood_at = self.t
        if self.was_up and (high < .45 or up < .45):
            self.falls += 1
            self.was_up = False
        elif standing:
            self.was_up = True
        share = tau[:N_BODY] / self.tmax[:N_BODY]
        self.effort += float(share @ share) / N_BODY
        if self.k < 0:
            return
        if self.spot:               # only the end of a spot's time counts
            a, b = self.plan[self.k][0], self.plan[self.k + 1][0] if self.k + 1 < len(self.plan) else self.ticks
            if self.t <= b - HOLD * (b - a):
                return
        self.score_n += 1
        if not standing:
            return
        vx, vy, _, _, _, wz = d.qvel[:6].tolist()
        if self.spot:
            dx, dy, turn = self._to_go(self.spot, x, y, yaw_of((w, qx, qy, qz)))
            ramp = lambda v, full, none: max(0., min(1., (none - v) / (none - full)))   # noqa: E731
            self.score_sum += ramp(math.hypot(dx, dy), .02, .1) * ramp(abs(turn), .05, .25) * ramp(math.hypot(vx, vy), .05, .25)
            goal = (0., 0., 0.)
        else:
            yaw = yaw_of((w, qx, qy, qz))
            c, s = math.cos(yaw), math.sin(yaw)
            err = (c * vx + s * vy - goal[0]) ** 2 + (c * vy - s * vx - goal[1]) ** 2 + (.5 * (wz - goal[2])) ** 2
            self.score_sum += math.exp(-err / .09)
        t = d.cvel[self.torso, :3].tolist()     # the torso's turning, world axes
        self.sway_sum += t[0] ** 2 + t[1] ** 2 + (t[2] - goal[2]) ** 2
        self.sway_n += 1

    def result(self):
        out = super().result()
        sway = math.sqrt(self.sway_sum / self.sway_n) if self.sway_n else 0.
        out["score"] = round(self.score_sum / max(1, self.score_n), 5)
        out["guards"].update(sway=round(sway, 4), shake=round(max(0., sway - (SHAKE_FROM or 0.)), 4))
        return out


def run(body_dir, family, seed, log=None, episode_s=EPISODE_S):
    """One episode of the body in `body_dir`, as in version 1."""
    w = G1Floor2(seed, family, episode_s)
    fh = open(log, "w") if log else None
    with Body(body_dir, w.spec()) as c:
        going = True
        while going:
            s = w.observe()
            cmd = c.act(s)
            if fh and w.t % 25 == 0:
                fh.write(json.dumps({"t": s["t"], "goal": s["goal"], "spot": s["spot"], "body": s["body"], "note": c.note}) + "\n")
            going = w.step(cmd)
    out = dict(w.result(), family=family, seed=seed, cage=c.cage)
    if fh:
        fh.write(json.dumps({"result": out}) + "\n")
        fh.close()
    return out


if __name__ == "__main__":
    a = sys.argv
    try:
        print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None)))
    except BodyError as err:
        print(json.dumps({"body_error": str(err)}))
