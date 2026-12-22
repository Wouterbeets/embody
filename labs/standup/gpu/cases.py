"""Generate actual K2 branch points once and measure the same PD drill on six CPU workers."""
import argparse
import multiprocessing as mp
import sys
import time
from pathlib import Path

import mujoco as mj
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import floor
import trials


def prepare(seed):
    rig = floor.rig
    kip, _, _, x, _, _ = trials.start(rig, seed)
    d = rig.data
    return (d.qpos[:50].copy(), d.qvel[:49].copy(), rig.strength, rig.model.geom_friction[rig.floor[0], 0],
            kip.q0, kip.kip_poses[1], kip.kip_poses[2], kip.kip_durs[2], x)


def target(seq, frames, k3, t):
    # The first command is one tick into the swing. This benchmark always follows
    # through into K3, with no early switch into the separate balance controller.
    stage = int(t > frames)
    s = min(1., (t - stage*frames) / (k3 if stage else frames))
    return seq[stage] + (seq[stage+1] - seq[stage]) * (s*s*(3-2*s))


def run(i):
    j, a = divmod(i, len(data['actions']))
    frames = int(data['actions'][a]) // 2
    seq = data['poses'][j]
    d = mj.MjData(model)
    d.qpos[:50], d.qvel[:49] = data['pos'][j], data['vel'][j]
    if model.nq > 50:
        d.qpos[50:] = floor.rig.pose[50:]
    model.geom_friction[collision_ids, 0] = data['friction'][j]
    strength = data['strength'][j]
    k3 = int(data['k3'][j])
    kp, kd, limits = data['kp'], data['kd'], data['limits']
    mj.mj_forward(model, d)
    trace = []
    bad = False
    for t in range(1, steps + 1):
        q = target(seq, frames, k3, t)
        mj.mj_step1(model, d)
        d.ctrl[data['act']] = np.clip(kp*(q-d.qpos[qa])-kd*d.qvel[va], -limits, limits) * strength
        mj.mj_step2(model, d)
        if t in (1, 10, 50, 125, 160, steps):
            trace.append(d.qpos[:50].copy())
        if d.warning.number.any() or abs(d.qvel[:3]).max() > 12 or abs(d.qvel[3:6]).max() > 35:
            bad = True
    return np.asarray(trace), bad or not np.isfinite(d.qpos).all()


def main():
    global model, data, collision_ids, qa, va, steps
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path, help='frozen CPU campaign with teacher/ and rig/')
    p.add_argument('out', type=Path)
    p.add_argument('--world', choices=['full', 'hull', 'capsule'], default='full')
    p.add_argument('--count', type=int, default=32)
    p.add_argument('--steps', type=int, default=192)
    p.add_argument('-j', type=int, default=6)
    args = p.parse_args()
    steps = args.steps
    floor.setup(args.root)
    rig = floor.rig
    qa, va = rig.qa, rig.va
    assert np.array_equal(np.sort(rig.act), np.arange(43))
    dest = args.out / 'cases.npz'
    ctx = mp.get_context('fork')
    if not dest.exists():
        with ctx.Pool(args.j) as pool:
            starts = pool.map(prepare, range(9000000, 9000000 + args.count))
        pos, vel, strength, friction, first, second, third, k3, x = map(np.array, zip(*starts, strict=True))
        np.savez(dest, pos=pos, vel=vel, strength=strength, friction=friction, x=x,
                 poses=np.stack([first, second, third], axis=1), k3=np.rint(k3*500).astype(int),
                 actions=[320, 240, 260, 280, 300, 340], qa=qa, va=va, act=rig.act,
                 kp=np.minimum(trials.robot.kp_kf, rig.kp_cap), kd=np.minimum(trials.robot.kd_kf, rig.kd_cap),
                 limits=rig.limit)
    with np.load(dest) as f:
        data = dict(f)
    if args.world == 'full':
        model, collision_ids = rig.model, np.r_[rig.floor, rig.robot]
    else:
        model = mj.MjModel.from_xml_path(str(args.out/'models'/f'{args.world}.xml'))
        collision_ids = np.arange(model.ngeom)
    count = len(data['pos']) * len(data['actions'])
    with ctx.Pool(args.j) as pool:
        pool.map(run, range(args.j))
        t0 = time.perf_counter()
        traces, bad = zip(*pool.map(run, range(count), chunksize=1), strict=True)
        elapsed = time.perf_counter() - t0
    throughput = count*steps / elapsed
    print(args.world, count, 'cases', steps, 'ticks', args.j, 'workers', elapsed, 's', throughput, 'steps/s', sum(bad), 'invalid')
    np.savez(args.out / f'cpu-{args.world}.npz', trace=np.array(traces), bad=np.array(bad), steps=steps,
             workers=args.j, elapsed=elapsed, rate=throughput)


if __name__ == '__main__':
    main()
