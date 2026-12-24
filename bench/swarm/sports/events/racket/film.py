"""Films a rig at 50 frames a second, played at half speed so that a ball can be followed. The poses are copied into a second
model with the robot's real shell, so the world that is scored stays exactly the same with or without a camera."""
import imageio
import mujoco
import numpy as np


class Film:
    def __init__(self, rig, path, meshes=None, size=(960, 540), every=.02, fps=25, look=(.75, 0, .85), distance=3.9, azimuth=-62, elevation=-14):
        self.r, self.every, self.next = rig, every, 0.0
        from rig import build
        self.m = build(rig.tool_kind, rig.kind, meshes) if meshes else rig.m
        self.d = mujoco.MjData(self.m)
        self.gl = mujoco.Renderer(self.m, size[1], size[0])
        self.cam, self.opt = mujoco.MjvCamera(), mujoco.MjvOption()
        self.cam.lookat[:], self.cam.distance, self.cam.azimuth, self.cam.elevation = look, distance, azimuth, elevation
        self.opt.geomgroup[3] = 0
        self.out = imageio.get_writer(path, fps=fps, macro_block_size=1, quality=8)

    def tick(self):
        if self.r.t >= self.next:
            self.next += self.every
            self.d.qpos[:], self.d.mocap_pos[:] = self.r.d.qpos, self.r.d.mocap_pos
            mujoco.mj_forward(self.m, self.d)
            self.gl.update_scene(self.d, self.cam, self.opt)
            self.out.append_data(self.gl.render())

    def close(self):
        self.out.close()
