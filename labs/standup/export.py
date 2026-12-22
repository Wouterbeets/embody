"""Cache a headless kitchen for isolated MuJoCo trials. Run once, outside the robot."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('world', type=Path, help='RoboCasa benchmark directory containing world.py')
    p.add_argument('kit', type=Path, help='directory containing sim_env.py')
    p.add_argument('out', type=Path)
    p.add_argument('--task', default='OpenDrawer')
    p.add_argument('--seed', type=int, default=42)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path[:0] = [str(args.world.resolve()), str(args.kit.resolve())]
    import mujoco as mj
    from sim_env import make_sim_world
    w = make_sim_world(task=args.task, seed=args.seed)
    m, d = w.env.sim.model._model, w.env.sim.data._data
    assert m.opt.timestep == 0.002 and not w.ctrl.settling
    mj.mj_saveModel(m, str(args.out / 'kitchen.mjb'))
    mm = w.mmap
    keys = ['qpos_adr', 'qvel_adr', 'actuator_ids', 'q_min', 'q_max', 'effort_limit',
            'base_qpos_adr', 'base_qvel_adr', 'pelvis_body_id', 'l_foot_body', 'r_foot_body']
    np.savez(args.out / 'rig.npz', pose=d.qpos, **{k: mm[k] for k in keys})
    (args.out / 'spec.json').write_bytes(Path(w.spec_path).read_bytes())
    digests = {x.name: hashlib.sha256(x.read_bytes()).hexdigest() for x in
               (args.world / 'world.py', args.kit / 'sim_env.py', args.out / 'kitchen.mjb')}
    print('MuJoCo', mj.__version__, 'lite', w.env.lite_physics, 'qpos', m.nq, 'vel', m.nv,
          'joints', mm['joint_names'][:6], 'pose', d.qpos[int(mm['base_qpos_adr']):][:7])
    # Check the stripped stepper against the complete world before trusting a trial.
    from physics import Rig
    rig = Rig(args.out)
    rig.reset()
    d.qpos[:] = rig.data.qpos
    d.qvel[:] = 0
    d.qacc_warmstart[:] = 0
    mj.mj_forward(m, d)
    q = np.clip(np.zeros(43), mm['q_min'], mm['q_max'])
    kp, kd = np.full(43, 32.), np.full(43, 1.)
    for i in range(100):
        q[3] = 0.001 * i
        w.apply_command({'q': q.tolist(), 'kp': kp.tolist(), 'kd': kd.tolist()})
        w.step()
        rig.step(q, kp, kd)
        np.testing.assert_allclose(rig.data.qpos, d.qpos, atol=1e-8, rtol=0)
    geoms = [[m.geom(g).name, m.body(m.geom_bodyid[g]).name] for g in range(m.ngeom)]
    (args.out / 'geometry.json').write_text(json.dumps(geoms))
    digests.update(task=args.task, seed=args.seed)
    (args.out / 'sources.json').write_text(json.dumps(digests, indent=2))
    print('Verified 100 steps against the full world')
    w.close()


if __name__ == '__main__':
    main()
