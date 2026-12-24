#!/usr/bin/env python3
"""A low dishwasher rack for the 43-motor G1: reach down, hold, stand up again.

Same robot, motors, torque limits and 500 Hz step as ../../../../kit/g1floor. The PD wire runs inside MuJoCo's
actuators here (identical law: kp (q* - q) - kd dq, clipped to the motor's limit), which makes an episode cost
about a third of a second. The body gives joint targets at 100 Hz and never sees friction, payload or the score.

The rack is a target, not an obstacle: it is drawn, but nothing collides with it.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "kit" / "g1floor"))
from world import DT, KD, KP, N_BODY, load_model  # noqa: E402

EVERY = 5                       # control period in ticks: 100 Hz
EPISODE_S = 8.0
NEAR, HOLD_S = .04, 1.0         # success: within 4 cm for one unbroken second
PALM = np.array([.10, 0., 0.])  # the point that must arrive, in the wrist's frame
LEG_KP, LEG_KD = 200., 8.       # inside the wire's caps (250, 40)
SETTLE_S = .3

_CACHE = None


def _base():
    global _CACHE
    if _CACHE is None:
        m = load_model()
        act = {m.actuator(i).name: i for i in range(m.nu)}
        joints = [m.joint(i).name for i in range(1, m.njnt)]
        body = [n for n in joints if "hand" not in n]
        order = body + [n for n in joints if "left_hand" in n] + [n for n in joints if "right_hand" in n]
        kp, kd = np.array(KP), np.array(KD)
        kp[:12], kd[:12] = LEG_KP, LEG_KD
        kp[12:15], kd[12:15] = LEG_KP, LEG_KD
        kp[15:N_BODY], kd[15:N_BODY] = 60., 3.
        aa = np.array([act[n] for n in order])
        m.actuator_gainprm[aa, 0] = kp
        m.actuator_biastype[:] = mujoco.mjtBias.mjBIAS_AFFINE
        m.actuator_biasprm[aa, 1], m.actuator_biasprm[aa, 2] = -kp, -kd
        m.actuator_ctrllimited[:] = 0
        m.actuator_forcelimited[:] = 1
        _CACHE = m, order, aa, m.geom_friction.copy(), m.body_mass.copy(), m.body_inertia.copy()
    return _CACHE


def draw(seed):
    """What a seed means. Practice seeds are below 1,000,000."""
    r = random.Random(f"lowrack:{seed}")
    return {"height": r.uniform(.25, .45), "distance": r.uniform(.40, .60), "side": r.choice((0, 1)),
            "payload": r.uniform(0., 2.), "friction": r.uniform(.5, 1.1)}


class LowRack:
    def __init__(self, seed):
        self.m, self.names, self.aa, fr, mass, inertia = _base()
        m, self.seed, self.trial = self.m, seed, draw(seed)
        self.d = d = mujoco.MjData(m)
        self.qa = np.array([m.joint(n).qposadr[0] for n in self.names])
        self.va = np.array([m.joint(n).dofadr[0] for n in self.names])
        self.lo, self.hi = m.jnt_range[[m.joint(n).id for n in self.names]].T
        t, s = self.trial, ("left", "right")[self.trial["side"]]
        self.hand = m.body(f"{s}_wrist_yaw_link").id
        self.elbow, self.shoulder = m.body(f"{s}_elbow_link").id, m.body(f"{s}_shoulder_roll_link").id
        self.pelvis, self.torso = m.body("pelvis").id, m.body("torso_link").id
        self.feet = [m.body(f"{x}_ankle_roll_link").id for x in ("left", "right")]
        self.foot_bodies = set(self.feet) | {m.body(f"{x}_ankle_pitch_link").id for x in ("left", "right")}
        m.geom_friction[:] = fr
        m.geom_friction[:, 0] = t["friction"]
        m.body_mass[:], m.body_inertia[:] = mass, inertia
        m.body_mass[self.hand] += t["payload"]
        m.body_inertia[self.hand] += t["payload"] * .04 ** 2 * .4
        d.qpos[:] = 0
        d.qpos[2], d.qpos[3] = .79, 1.
        mujoco.mj_forward(m, d)
        ankles = d.xpos[self.feet].mean(0)
        self.x0 = float(ankles[0])
        self.target = np.array([self.x0 + t["distance"], (.15, -.15)[t["side"]], t["height"]])
        self.cmd = np.zeros(len(self.names))
        self.ticks, self.t = int(round(EPISODE_S / DT)), 0
        self.fell, self.held, self.run, self.best = False, False, 0, 9.
        self.start_gap = float(np.linalg.norm(self.palm() - self.target))
        self.up_ticks = 0
        self.trace = []

    def palm(self):
        return self.d.xpos[self.hand] + self.d.xmat[self.hand].reshape(3, 3) @ PALM

    def observe(self):
        """What the body may know: its own state and where the rack is relative to its ankles."""
        d = self.d
        w, x, y, z = d.qpos[3:7]
        return {"t": self.t * DT, "side": self.trial["side"], "target": self.target, "palm": self.palm(),
                "elbow": d.xpos[self.elbow].copy(), "shoulder": d.xpos[self.shoulder].copy(),
                "pitch": math.asin(max(-1., min(1., 2 * (w * y - z * x)))), "pitch_rate": float(d.qvel[4]),
                "weight": float(d.subtree_com[0][0] - d.xpos[self.feet].mean(0)[0]),   # centre of mass ahead of the ankles
                "q": d.qpos[self.qa].copy()}

    def step(self, q):
        """Hold joint targets `q` for one 10 ms period."""
        d, m = self.d, self.m
        self.cmd = np.clip(q, self.lo, self.hi)
        d.ctrl[self.aa] = self.cmd
        mujoco.mj_step(m, d, EVERY)
        self.t += EVERY
        self._judge()
        return self.t < self.ticks and not self.fell

    def _judge(self):
        d, m = self.d, self.m
        for i in range(d.ncon):             # anything but a foot on the floor is a fall
            c = d.contact[i]
            a, b = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            if (a == 0 and b not in self.foot_bodies) or (b == 0 and a not in self.foot_bodies):
                self.fell = True
        z, up = float(d.qpos[2]), 1 - 2 * (d.qpos[4] ** 2 + d.qpos[5] ** 2)
        if z < .25 or up < .2:
            self.fell = True
        gap = float(np.linalg.norm(self.palm() - self.target))
        self.best = min(self.best, gap)
        self.run = self.run + 1 if gap <= NEAR else 0
        if self.run * EVERY * DT >= HOLD_S:
            self.held = True
        self.up_ticks = self.up_ticks + 1 if z > .72 and up > .95 else 0
        if self.t % 25 == 0:
            self.trace.append(self._features(gap))

    def _features(self, gap):
        """20 Hz log of posture, for reward terms and for looking at failures. Not given to the body."""
        d = self.d
        w, x, y, z = d.qpos[3:7]
        f = lambda v: round(float(v), 4)
        tr = d.xmat[self.torso].reshape(3, 3)
        q = d.qpos[self.qa]
        return {"t": f(self.t * DT), "gap": f(gap), "pelvis_z": f(d.qpos[2]), "pelvis_x": f(d.qpos[0] - self.x0),
                "trunk_lean": f(math.degrees(math.atan2(tr[0, 2], tr[2, 2]))),
                "com_x": f(d.subtree_com[0][0] - self.x0), "knee": f(math.degrees((q[3] + q[9]) / 2)),
                "palm": [f(v) for v in self.palm()]}

    def result(self):
        """score = 0.5 r + 0.5 r (standing at the end), r = 1 for a full hold, else up to 0.7 for coming close. A fall is 0.

        Standing only counts in proportion to the reach. Paying for it alone would hand half marks to doing nothing."""
        r = 1. if self.held else .7 * max(0., 1 - self.best / self.start_gap)
        stood = self.up_ticks * EVERY * DT >= .5
        score = 0. if self.fell else .5 * r + .5 * r * stood
        return {"seed": self.seed, "score": round(score, 5), "success": bool(self.held and stood and not self.fell),
                "held": self.held, "stood": bool(stood), "fell": self.fell, "gap": round(self.best, 4)}
