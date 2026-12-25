"""Try the jump in the head first: play the coming seconds in a copy of the body, once per idea, and keep the best idea.

An idea has three parts: a small change of cadence for the rest of the run-up, the place where the jump skill takes over from the
running skill, and an aim: how far beyond the real line the jump skill is told the line is. Together they decide where the last
step falls. The copy does not know today's grip, weight or motor strength, so ideas are first tried on an average robot and the
best of them again on a weak, an average and a strong one. The judged world stands still while the robot thinks.
"""
import mujoco
import numpy as np

import field
from g1 import N

BODIES = ((0.96, 0.85), (1.0, 0.95), (1.04, 1.05))                       # motor strength, grip
LOW, HIGH = np.array([-1.5, -5.0, -0.5]), np.array([1.0, -2.2, 1.6])       # cadence, takeover point (m), aim (m)
SPREAD = np.array([0.2, 0.25, 0.12])


class Imagination:
    def __init__(self, event, run, jump, height=0.0, n=48):
        cls = field.RunLong if event == "running" else field.High
        cls = type("Copy", (cls,), {"MODELS": len(BODIES)})
        self.event, self.run, self.jump, self.height, self.n = event, run, jump, height, n
        self.e = cls(n, 0, train=False, vary=False)
        self.rng = np.random.default_rng(0)

    def play(self, real, ideas, bodies, steps=150):
        """Score of each idea (rows: cadence, takeover, aim) on the body given for it, starting from the real robot's present state."""
        e = self.e
        for i, d in enumerate(e.d):
            strength, grip = bodies[i]                                     # copies i, i + 3, i + 6 ... share one model, so one grip
            e.servo.strength[i] = strength
            e.ms[i].geom_friction[(e.servo.cls == 1) | (e.servo.cls == 2), 0] = grip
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
        e.command()
        hit, jumping, room = np.zeros(self.n, bool), np.zeros(self.n, bool), np.full(self.n, 0.3)
        for _ in range(steps):
            jumping |= e.qpos[:, 0] > ideas[:, 1]
            e.aim[:] = ideas[:, 2]
            o = e.obs()
            act = self.jump(o)
            if not jumping.all():
                a = self.run(o[:, :len(self.run.mean)]).copy()
                a[:, N] += ideas[:, 0]
                act = np.where(jumping[:, None], act, a)
            e.step(act)
            hit |= e.info[:, 5] > 0
            if self.event == "high":                                  # how far the lowest joint passes above the bar
                p = np.stack([d.xpos[1:e.bodies] for d in e.d])
                room = np.minimum(room, np.where(np.abs(p[:, :, 0]) < 0.08, p[:, :, 2] - self.height, 0.3).min(1))
            if (e.since >= 45).all():
                break
        one = e.last_foot.sum(1) == 1
        edge = np.clip((np.nan_to_num(e.takeoff) + 0.06) / 0.06, 0, 1)                # so close to the line that a small error is a foul
        if self.event == "running":
            return np.where(one, e.distance() * (1 - 0.5 * edge), 0), e.takeoff.copy()
        clear = e.landed & one & ~hit
        # clear first, then with room to spare, then on its feet; a near miss is worth more to the search than a bad one
        return clear * (1 + 0.2 * ~e.fallen()) + 0.3 * e.landed * one * np.clip(1 + 5 * (room - 0.1), 0, 1), e.takeoff.copy()

    def best(self, real, ideas):
        """Mean over the three bodies; one row of ideas per third of the copies."""
        k = self.n // 3
        s, t = self.play(real, np.repeat(ideas[:k], 3, 0), BODIES * k)
        s, t = s.reshape(k, 3), t.reshape(k, 3)
        j = int(s.mean(1).argmax())
        return ideas[j], {"expected": round(float(s[j].mean()), 2), "expected_takeoff": round(float(t[j, 1]), 2)}

    def think(self, real):
        """Some way before the line: wide search, then closer around the best, then the best on three bodies."""
        ideas = self.rng.uniform(LOW, HIGH, (self.n, 3))
        average = [BODIES[1]] * self.n
        score = self.play(real, ideas, average)[0]
        top = ideas[np.argsort(-score)[:6]]
        near = np.clip(np.repeat(top, self.n // 6, 0) + self.rng.normal(size=(self.n, 3)) * SPREAD, LOW, HIGH)
        ideas, score = np.r_[ideas, near], np.r_[score, self.play(real, near, average)[0]]
        return self.best(real, ideas[np.argsort(-score)])

    def again(self, real, aim):
        """At the takeover point the run-up is a fact: choose the aim once more from here."""
        aims = aim + np.linspace(-0.35, 0.35, self.n // 3)
        return self.best(real, np.stack([0 * aims, -9 + 0 * aims, aims], 1))
