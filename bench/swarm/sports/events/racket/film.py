"""Films a rig at 50 frames a second, played at half speed so that a ball can be followed."""
import imageio
import mujoco
import numpy as np


class Film:
    def __init__(self, rig, path, size=(1280, 720), every=.01, fps=50, look=(.75, 0, .85), distance=3.9, azimuth=-62, elevation=-14):
        self.r, self.every, self.next = rig, every, 0.0
        self.gl = mujoco.Renderer(rig.m, size[1], size[0])
        self.cam, self.opt = mujoco.MjvCamera(), mujoco.MjvOption()
        self.cam.lookat[:], self.cam.distance, self.cam.azimuth, self.cam.elevation = look, distance, azimuth, elevation
        self.opt.geomgroup[3] = 0
        self.out = imageio.get_writer(path, fps=fps, macro_block_size=1, quality=8)

    def tick(self):
        if self.r.t >= self.next:
            self.next += self.every
            self.gl.update_scene(self.r.d, self.cam, self.opt)
            self.out.append_data(self.gl.render())

    def close(self):
        self.out.close()
