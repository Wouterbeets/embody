"""The vector rewards must equal the official ones, step for step, on the official environment."""
import sys
import unittest

import referee
import numpy as np

sys.path.insert(0, str(referee.HERE.parent / "events" / "run"))


class Parity(unittest.TestCase):
    def test_run_reward(self):
        import gymnasium as gym
        import humanoid_bench  # noqa: F401
        from event import Body
        for env_id in ("h1-run-v0", "h1hand-run-v0"):
            env = gym.make(env_id, render_mode=None)
            env.reset(seed=3)
            raw = env.unwrapped
            ev = Body(model=raw.model, datas=[raw.data], train=False)
            ev.begin(0); ev.read(0)
            rng = np.random.default_rng(0)
            for _ in range(60):
                target = np.clip(raw.data.ctrl * 0, raw.action_low, raw.action_high)
                target[ev.act_id] = ev.ctrl(rng.normal(size=(1, ev.nact)) * 0.5)[0]
                _, r, dead, _, _ = env.step(2 * (target - raw.action_low) / (raw.action_high - raw.action_low) - 1)
                ev.read(0)
                self.assertAlmostEqual(r, float(ev.official()[0]), places=5)
                if dead:
                    break

    def test_faster_step_is_the_same_step(self):
        from event import Body
        from h1 import skip_mesh_trees
        import mujoco
        m = Body(count=1, train=False).m
        a, b, rng = mujoco.MjData(m), mujoco.MjData(m), np.random.default_rng(0)
        mujoco.mj_resetDataKeyframe(m, a, 0); mujoco.mj_resetDataKeyframe(m, b, 0)
        u = rng.normal(size=(150, m.nu)) * 0.3
        for x in u:
            a.ctrl[:] = x; mujoco.mj_step(m, a, 10)
        skip_mesh_trees(m)
        for x in u:
            b.ctrl[:] = x; mujoco.mj_step(m, b, 10)
        self.assertTrue((a.qpos == b.qpos).all() and a.ncon > 0)


if __name__ == "__main__":
    unittest.main()
