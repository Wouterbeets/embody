"""Film Shadow Hand episodes side by side with the goal shown beside the hand:  python handclip.py body.py TASK out.mp4 SEED SEED ..."""
import sys
from types import SimpleNamespace

import imageio
import numpy as np
from embody import Loop
from run import load, plain          # sets MUJOCO_GL, so it has to come before mujoco
from worlds import make
import mujoco  # noqa: E402

path, task, out, *seeds = sys.argv[1:]
columns = []
for seed in map(int, seeds):
    world, body, loop, shots, done, win = make(task), load(path)(), Loop(), [], False, False
    obs = world.reset(seed)
    body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=task))
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = [1.06, .88, .17], .5, 60, -40
    while not done:
        state = plain(body.sense(obs))
        loop.tick(state, body.propose)
        obs, done, win = world.step(body.move(obs, loop.pending.get(state['subject'])))
        if world.t % 2 == 0:
            world.env.unwrapped._render_callback()      # puts the see-through goal 15 cm to the side
            shots.append(world.frame(cam, 320))
    bar = np.full((8, 320, 3), (40, 170, 70) if win else (200, 50, 40), np.uint8)
    columns.append([np.vstack([bar, s]) for s in shots + shots[-1:] * 10])
    print(seed, win)
imageio.mimwrite(out, [np.hstack(c) for c in zip(*columns)], fps=12, quality=6, macro_block_size=8)
