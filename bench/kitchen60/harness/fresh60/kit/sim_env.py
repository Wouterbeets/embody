"""Fast headless or EGL-rendered 500 Hz RoboCasa Unitree G1 simulator helper.

Run via `sim_run your_script.py` (executes inside isolated networkless bwrap with RoboCasa .venv).
Matches live 500 Hz physics (SIM_HZ=500, CTRL_HZ=500, DT=0.002).
  - render=False (default): zero GL overhead (~930 Hz/worker).
  - render=True: real EGL offscreen rendering to RETA v1 960x240 RGB24 `w.retina_path`
    so `libcortex_eye.so` / `prim_eye.py` can run against live camera frames in any kitchen layout.
"""
from __future__ import annotations

import os
import tempfile

import numpy as np
import world
import track
import floor
import spawn

_ORIG_MAKE = world.robosuite.make
_ORIG_RENDER_RETINA = world.RoboCasaG1World._render_retina
_ORIG_RENDERER = world.mujoco.Renderer


def make_sim_world(
    task: str = "OpenDrawer",
    seed: int = 42,
    layout_id: int = 1,
    style_id: int = 1,
    duration_s: float = 60.0,
    settle_ticks: int = 500,
    render: bool = False,
    render_every: int = 50,
    retina_path: str | None = None,
):
    """Create a fresh 500 Hz RoboCasaG1World starting supine on the floor."""
    world.SIM_HZ = 500
    world.CTRL_HZ = 500
    world.DT = 1.0 / 500.0

    td = tempfile.mkdtemp(prefix="sim-world-")
    rpath = str(retina_path) if retina_path is not None else os.path.join(td, "retina.bin")

    def patched_make(*args, **kwargs):
        kwargs["has_offscreen_renderer"] = bool(render)
        kwargs["has_renderer"] = False
        kwargs["use_camera_obs"] = False
        return _ORIG_MAKE(*args, **kwargs)

    world.robosuite.make = patched_make
    if render:
        world.RoboCasaG1World._render_retina = _ORIG_RENDER_RETINA
        world.mujoco.Renderer = _ORIG_RENDERER
        eff_render_every = max(1, int(render_every))
    else:
        world.RoboCasaG1World._render_retina = lambda self: None
        world.mujoco.Renderer = lambda *args, **kwargs: None
        eff_render_every = 10**9

    try:
        w = world.RoboCasaG1World(
            tasks=[task],
            seed=seed,
            layout_id=layout_id,
            style_id=style_id,
            duration_s=duration_s,
            retina_path=rpath,
            retina_state_path=rpath,
            spec_path=os.path.join(td, "spec.json"),
            render_every=eff_render_every,
            rt_scale=0.0,
        )
    finally:
        world.robosuite.make = _ORIG_MAKE
        world.RoboCasaG1World._render_retina = _ORIG_RENDER_RETINA
        world.mujoco.Renderer = _ORIG_RENDERER

    if not render:
        w._render_retina = lambda: None
    w.retina_path = rpath

    w.env._get_observations = lambda force_update=False: {}
    w.env._update_observables = lambda force=False: None
    w.env.post_action_freq = 10
    extra_settle = max(0, int(settle_ticks) - 50)
    for _ in range(extra_settle):
        w.env.step(w._zero_act)
    w._floor_spawn_qpos = w.env.sim.data._data.qpos.copy()
    if render:
        w._render_retina()

    def reset_floor():
        """Fast in-place reset back to the settled supine floor spawn pose (no XML rebuild)."""
        model, data = w.env.sim.model._model, w.env.sim.data._data
        data.qpos[:] = w._floor_spawn_qpos
        data.qvel[:] = 0.0
        w.ctrl.set_motor_cmd(
            q=np.zeros(world.N_MOTORS, dtype=float),
            dq=np.zeros(world.N_MOTORS, dtype=float),
            kp=np.zeros(world.N_MOTORS, dtype=float),
            kd=np.zeros(world.N_MOTORS, dtype=float),
            tau=np.zeros(world.N_MOTORS, dtype=float),
        )
        world.mujoco.mj_forward(model, data)
        w.ep_ticks = 0
        w._upright_streak_ticks = 0
        w._nan_streak = 0
        w._recovery_cooldown = 0
        if render:
            w._render_retina()

    w.reset_floor = reset_floor
    return w
