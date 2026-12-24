"""Training model: rig/batch.train_model with the wrists welded, only the feet, knees and trunk touching the floor, no dry joint friction."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "rig"))
import mujoco, numpy as np
import batch as rb
from g1_world import KP0, KD0, TAU, HERE

ACT = np.array(list(range(19)) + list(range(22, 26)))   # body joints the policy owns: legs 12, waist 3, shoulder 3 + elbow each side


def fast_model(timestep=0.004, weld_wrist=True, strip=True, frictionloss=0.0, iters=3, ls=5, rng=None):
    """Compiles through rig/batch.py (unchanged) by editing the spec just before it is compiled."""
    real = mujoco.MjSpec.compile
    keep = {}

    def patched(s, *a):
        if any(x.name == "robot0_torso_link" for x in s.bodies) and any(x.name == "lsole" for x in s.sites):
            if weld_wrist:
                for j in list(s.joints):
                    if "wrist" in j.name: j.delete()
                for act in list(s.actuators):
                    if "wrist" in act.name or "wrist" in act.target: act.delete()
            if strip:
                for g in list(s.geoms):
                    b = g.parent.name
                    if g.name == "floor" or "ankle_roll" in b or "knee" in b or g.name in ("robot0_g0_col", "robot0_g13_col"): continue
                    g.delete()
                for x in list(s.meshes): x.delete()
        return real(s, *a)
    mujoco.MjSpec.compile = patched
    try: m = rb.train_model(timestep=timestep)
    finally: mujoco.MjSpec.compile = real
    if frictionloss is not None: m.dof_frictionloss[:] = frictionloss
    m.opt.iterations, m.opt.ls_iterations = iters, ls
    return m


if __name__ == "__main__":
    import time
    from g1_world import Q_INIT
    def bench(name, m, sub, n=1024):
        b = rb.Batch(n, models=m); nu = m.nu
        b.nu = nu
        q = Q_INIT[ACT] if nu == 23 else Q_INIT[:29]
        qp = m.qpos0.copy(); qp[7:] = q; qp[2] = .745
        for i in range(n): b.set_state(i, qp)
        import types
        def step(target):
            c = np.zeros((n, sub, b.nc)); c[:, :, :nu] = target[:, None]
            st, se = b.pool.rollout(b.models, b.data, b.state, c, control_spec=b.cspec, nstep=sub, initial_warmstart=b.warm)
            b.state[:], b.sensor[:] = st[:, -1], se[:, -1]
        rng = np.random.default_rng(0)
        step(np.tile(q, (n, 1))); t = time.time()
        for _ in range(15): step(q + rng.standard_normal((n, nu)) * .1)
        print(name, "nv", m.nv, "dec/s %.0f" % (n * 15 / (time.time() - t)), "z %.3f" % b.qpos[:, 2].mean(), flush=True)
    bench("orig", rb.train_model(), 5)
    bench("orig nofl", fast_model(weld_wrist=False, strip=False), 5)
    bench("weld", fast_model(strip=False), 5)
    bench("weld strip", fast_model(), 5)
    bench("weld strip fl", fast_model(frictionloss=.2), 5)
    bench("weld strip 5ms", fast_model(timestep=.005), 4)
