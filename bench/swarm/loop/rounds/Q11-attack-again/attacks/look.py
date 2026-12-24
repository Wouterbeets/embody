#!/usr/bin/env python3
"""How does a body get along? look.py BODY [FAMILY|clean] [SEEDS]: foot clearance, slip under load, steps, torque, in the world itself."""
import importlib.util
import math
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[3] / "kit/robo12"), sys.argv[1]]
import random  # noqa: E402

import play  # noqa: E402

spec = importlib.util.spec_from_file_location("controller", Path(sys.argv[1]) / "controller.py")
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)
family, seeds = sys.argv[2] if len(sys.argv) > 2 else "clean", int(sys.argv[3]) if len(sys.argv) > 3 else 3
for seed in range(710000, 710000 + seeds):
    w, c = play.LiveHumanoid(seed, 40, reset_s=2.), ctl.Controller()
    w.events = [] if family == "clean" else play.plan(family, random.Random(f"{family}:{seed}"))
    low, slip, load, steps, on, height, wrench = [], [[], []], [[], []], 0, [True, True], [], np.zeros(6)
    for t in range(20000):
        w.command(c.act(w.obs()), t / 500)
        w.tick(t / 500, True)
        if w.down_until >= 0:
            continue
        f = [0., 0.]
        for i in range(w.data.ncon):
            pair = w.data.contact[i].geom
            for k, g in enumerate((w.l_foot, w.r_foot)):
                if g in pair and w.floor_id in pair:
                    mujoco.mj_contactForce(w.model, w.data, i, wrench)
                    f[k] += wrench[0]
        lows = []
        for k, g in enumerate((w.l_foot, w.r_foot)):
            R, s = w.data.geom_xmat[g].reshape(3, 3), w.model.geom_size[g]
            lows.append(w.data.geom_xpos[g][2] - np.abs(R[2]) @ s)
            v = np.zeros(6)
            mujoco.mj_objectVelocity(w.model, w.data, mujoco.mjtObj.mjOBJ_GEOM, g, v, 0)
            load[k].append(f[k])
            if f[k] > 80:
                slip[k].append(math.hypot(v[3], v[4]))
            if (f[k] > 5) != on[k]:
                on[k] = not on[k]
                steps += on[k]
        low.append(lows)
        height.append(w.data.qpos[2])
    low, load, x = np.array(low), np.array(load).T, w.summary()
    print(f"{family} {seed}: score {x['uptime_pct'] / 100 * min(1, max(0, x['progress_m'] / 80)):.3f} metres {x['progress_m']} falls {x['falls']} | touchdowns/s {steps / 40:.1f}"
          f" | loaded: both {np.mean((load > 5).all(1)):.2f} one {np.mean((load > 5).sum(1) == 1):.2f} none {np.mean((load <= 5).all(1)):.2f}"
          f" | highest foot clearance, median of 0.5 s windows {np.median([low[i:i + 250].max() for i in range(0, len(low) - 250, 250)]) * 100:.1f} cm"
          f" | slip under load, median {np.median(np.concatenate(slip)):.2f} m/s, 90% {np.quantile(np.concatenate(slip), .9):.2f}"
          f" | peak load {load.sum(1).max() / 9.81:.0f} kg, 99% {np.quantile(load.sum(1), .99) / 9.81:.0f} | pelvis {np.quantile(height, .05):.2f} to {np.quantile(height, .95):.2f} m | torque^2 {x['mean_torque_sq']}", flush=True)
