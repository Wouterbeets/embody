"""Every training reward equals the official one, step for step, and the ground formulas match the real geometry."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "kit"), str(HERE)]
import mujoco
import numpy as np
import referee

import event


class Course(unittest.TestCase):
    def parity(self, env_id, cls, place=None):
        import gymnasium as gym
        import humanoid_bench  # noqa: F401
        env = gym.make(env_id, render_mode=None)
        env.reset(seed=3)
        raw = env.unwrapped
        ev = cls(model=raw.model, datas=[raw.data], train=False)
        if place:
            place(raw, ev)
        ev.begin(0); ev.read(0)
        rng = np.random.default_rng(0)
        for _ in range(80):
            target = np.zeros(len(raw.action_low))
            target[ev.act_id] = ev.ctrl(rng.normal(size=(1, ev.nact)) * 0.5)[0]
            _, r, dead, _, _ = env.step(2 * (np.clip(target, raw.action_low, raw.action_high) - raw.action_low) / (raw.action_high - raw.action_low) - 1)
            ev.read(0); ev.t += 1
            self.assertAlmostEqual(r, float(ev.official()[0]), places=5, msg=env_id)
            if dead:
                break

    def test_rewards(self):
        for robot in ("h1", "h1hand"):
            for task, cls in (("stair", event.Climber), ("slide", event.Slider), ("pole", event.Lane), ("maze", event.Route), ("crawl", event.Tunnel)):
                with self.subTest(robot=robot, task=task):
                    self.parity(f"{robot}-{task}-v0", cls)

    def test_ground(self):
        for cls in (event.Climber, event.Slider):
            ev = cls(1, train=False)
            d = mujoco.MjData(ev.m)
            mujoco.mj_kinematics(ev.m, d)
            geom = np.zeros(1, np.int32)
            for x in np.arange(-1.0, 27, 0.37):
                drop = mujoco.mj_ray(ev.m, d, np.array([x, 2.0, 5.0]), np.array([0, 0, -1.0]), None, 1, -1, geom)
                hit = 5 - drop if drop >= 0 else 0.0         # a ray misses the drawn edge of the floor; feet do not
                self.assertAlmostEqual(hit, float(ev.ground(np.array([x]))[0]), places=3)


if __name__ == "__main__":
    unittest.main()
