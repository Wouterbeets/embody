"""Film a few episodes with the goal shown as a ghost above the hand.  python clip.py body.py TASK out.mp4 seed [seed ...]"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('MUJOCO_GL', 'egl')
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / 'kit')]
import imageio  # noqa: E402
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from embody import Loop  # noqa: E402
from run import load, plain  # noqa: E402
from worlds import make  # noqa: E402

BESIDE = np.array([0, 0, .11])      # the ghost floats this far from where the goal really is, so both can be seen


def main(path, task, out, *seeds):
    world, frames = make(task), []
    m, d = world.sim()
    ghost, show = m.jnt_qposadr[m.joint('target:joint').id], mujoco.MjData(m)
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = [1, .9, .22], .42, 10, -25
    pen = mujoco.Renderer(m, 400, 480)
    for seed in seeds:
        obs, body, loop, done = world.reset(int(seed)), load(path)(), Loop(), False
        body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=task))
        while not done:
            tick = loop.tick(plain(body.sense(obs)), body.propose)
            obs, done, win = world.step(body.move(obs, loop.pending.get(tick['state']['subject'])))
            show.qpos[:] = d.qpos
            goal = obs['raw']['desired_goal']
            show.qpos[ghost:ghost + 7] = np.r_[goal[:3] + BESIDE, goal[3:]]
            mujoco.mj_forward(m, show)
            pen.update_scene(show, cam)
            frames.append(pen.render().copy())
        print(seed, 'won' if win else 'lost')
    imageio.mimwrite(out, frames, fps=25, quality=7)
    return frames


if __name__ == '__main__':
    main(*sys.argv[1:])
