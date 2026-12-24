"""Try the jump in the head first: play the coming seconds in a plain copy of the body, once per idea, and keep the best idea.

The copy is the light training model of an average robot. It does not know today's grip, weight or motor strength, so each idea
is tried on a weak, an average and a strong robot and judged by the mean. An idea is an aim: how far beyond the real line the
jump skill is told the line is. Its strides then fall differently, and one of them puts the last step close to the real line.
"""
import mujoco
import numpy as np

import field


class Imagination:
    BODIES = ((0.96, 0.85), (1.0, 0.95), (1.04, 1.05))            # motor strength, grip

    def __init__(self, event, policy, height=0.0, aims=np.arange(-0.4, 2.01, 0.15), full=False):
        cls = field.RunLong if event == "running" else field.High
        self.event, self.policy, self.aims, self.n = event, policy, aims, len(aims) * len(self.BODIES)
        cls = type("Copy", (cls,), {"MODELS": len(self.BODIES)})
        self.e = e = cls(self.n, 0, train=not full, vary=False)
        e.train = False
        self.aim = np.repeat(aims, len(self.BODIES))
        for i in range(self.n):
            s, grip = self.BODIES[i % len(self.BODIES)]
            e.servo.strength[i] = s
            for g in np.flatnonzero((e.servo.cls == 1) | (e.servo.cls == 2)):
                e.ms[i].geom_friction[g, 0] = grip
        self.height = height

    def think(self, real, steps=100):
        """real: the judged G1. Returns the best aim and what the average body did with it."""
        e = self.e
        for i, d in enumerate(e.d):
            mujoco.mj_resetData(e.ms[i], d)
            d.qpos[:7], d.qvel[:6] = real.qpos[0, :7], real.qvel[0, :6]
            d.qpos[e.qa], d.qvel[e.va] = real.qpos[0, real.qa], real.qvel[0, real.va]
            e.begin(i)
            for k in ("last", "prev", "phase", "rate", "t"):
                getattr(e, k)[i] = getattr(real, k)[0]
            if self.event == "high":
                e.h[i] = self.height
                d.mocap_pos[0] = 0, 0, self.height - 0.025
            mujoco.mj_forward(e.ms[i], d)
            e.read(i)
        e.aim[:] = self.aim
        e.command()
        hit = np.zeros(self.n, bool)
        for _ in range(steps):
            e.step(self.policy(e.obs()))
            hit |= e.info[:, 5] > 0
        if self.event == "running":
            score = np.where(e.last_foot.sum(1) == 1, e.distance(), 0)
        else:
            score = (e.landed & ~hit & (e.last_foot.sum(1) == 1)) * 1.0 + 0.2 * (e.landed & ~hit & ~e.fallen())
        by_aim = score.reshape(len(self.aims), -1)
        smooth = by_aim.mean(1)
        smooth = smooth + 0.25 * (np.r_[smooth[1:], 0] + np.r_[0, smooth[:-1]])          # prefer an aim whose neighbours also work
        j = int(smooth.argmax())
        return float(self.aims[j]), float(by_aim[j].mean()), float(e.takeoff.reshape(len(self.aims), -1)[j, 1])
