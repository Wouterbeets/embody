"""GPU-resident 43-actuator K2 screen. No CPU readback or reset inside a trajectory."""
import argparse
import gc
import json
import time
from pathlib import Path

import mujoco as mj
import mujoco_warp as mw
import numpy as np
import warp as wp


@wp.kernel
def servo(clock: wp.array(dtype=float), q: wp.array2d(dtype=float), v: wp.array2d(dtype=float),
          u: wp.array2d(dtype=float), targets: wp.array3d(dtype=float), kp: wp.array(dtype=float),
          kd: wp.array(dtype=float), limits: wp.array(dtype=float), qa: wp.array(dtype=int),
          va: wp.array(dtype=int), act: wp.array(dtype=int), frames: wp.array(dtype=int),
          k3: wp.array(dtype=int), strength: wp.array(dtype=float)):
    i, j = wp.tid()
    tick = int(clock[i] * 500.0 + 0.5) + 1
    stage = wp.int32(0)
    t = float(tick) / float(frames[i])
    if tick > frames[i]:
        stage = 1
        t = wp.min(1.0, float(tick-frames[i]) / float(k3[i]))
    a = targets[i, stage, j]
    b = targets[i, stage+1, j]
    target = a + (b-a)*t*t*(3.0-2.0*t)
    torque = kp[j]*(target-q[i, qa[j]]) - kd[j]*v[i, va[j]]
    u[i, act[j]] = wp.clamp(torque, -limits[j], limits[j]) * strength[i]


@wp.kernel
def measure(clock: wp.array(dtype=float), q: wp.array2d(dtype=float), v: wp.array2d(dtype=float),
            bad: wp.array(dtype=int), samples: wp.array3d(dtype=float)):
    i, j = wp.tid()
    t = int(clock[i] * 500.0 + 0.5)
    if not wp.isfinite(q[i, j]):
        wp.atomic_max(bad, i, 1)
    if j < 49:
        speed = wp.abs(v[i, j])
        if not wp.isfinite(speed) or (j < 3 and speed > 12.0) or (j >= 3 and j < 6 and speed > 35.0):
            wp.atomic_max(bad, i, 1)
    ix = wp.int32(-1)
    if t == 1:
        ix = 0
    elif t == 10:
        ix = 1
    elif t == 50:
        ix = 2
    elif t == 125:
        ix = 3
    elif t == 160:
        ix = 4
    elif t == 192:
        ix = 5
    if ix >= 0:
        samples[i, ix, j] = q[i, j]


def device(x, dtype=float):
    return wp.array(np.ascontiguousarray(x), dtype=dtype)


class Batch:
    def __init__(self, path, data, n, iterations=None):
        self.n = n
        m = mj.MjModel.from_xml_path(str(path))
        if (m.nq, m.nv, m.nu, m.opt.timestep) != (50, 49, 43, .002):
            raise ValueError('expected 500 Hz G1 dojo')
        if iterations:
            m.opt.iterations = iterations
        self.model = mw.put_model(m, batch_sizes={'geom_friction': n})
        self.model.opt.warn_overflow = False
        self.d = mw.make_data(m, nworld=n, nconmax=48, njmax=384)
        d = self.d
        self.bad = wp.zeros(n, dtype=int)
        self.samples = wp.empty((n, 6, 50), dtype=float)
        self.inputs = [d.time, d.qpos, d.qvel, d.ctrl, wp.empty((n, 3, 43), dtype=float),
                       *(device(data[k]) for k in ('kp', 'kd', 'limits')),
                       *(device(data[k], int) for k in ('qa', 'va', 'act')),
                       wp.empty(n, dtype=int), wp.empty(n, dtype=int), wp.empty(n, dtype=float)]
        self.frictions = np.broadcast_to(m.geom_friction, (n, m.ngeom, 3)).astype(np.float32).copy()
        self.reset(data, np.arange(n) % len(data['pos']), np.full(n, 320))
        self.step()
        wp.synchronize()
        with wp.ScopedCapture() as c:
            self.step()
        self.graph = c.graph

    def reset(self, data, ix, ms, targets=None):
        if len(ix) != self.n or len(ms) != self.n:
            raise ValueError('one independent start and action required per world')
        mw.reset_data(self.model, self.d)
        self.bad.zero_()
        self.samples.zero_()
        self.frictions[:, :, 0] = data['friction'][ix, None]
        self.model.geom_friction.assign(self.frictions)
        self.d.qpos.assign(data['pos'][ix].astype(np.float32))
        self.d.qvel.assign(data['vel'][ix].astype(np.float32))
        self.inputs[4].assign((data['poses'][ix] if targets is None else targets).astype(np.float32))
        self.inputs[-3].assign((ms // 2).astype(np.int32))
        self.inputs[-2].assign(data['k3'][ix].astype(np.int32))
        self.inputs[-1].assign(data['strength'][ix].astype(np.float32))

    def step(self):
        wp.launch(servo, dim=(self.n, 43), inputs=self.inputs)
        mw.step(self.model, self.d)
        wp.launch(measure, dim=(self.n, 50), inputs=[self.d.time, self.d.qpos, self.d.qvel, self.bad, self.samples])

    def run(self):
        for _ in range(192):
            wp.capture_launch(self.graph)
        wp.synchronize()
        if not np.allclose(self.d.time.numpy(), .384, atol=1e-6):
            raise RuntimeError('clock advanced incorrectly')
        over = self.d.overflow.numpy()
        return self.samples.numpy(), self.bad.numpy().astype(bool) | (over != 0), over


def compare(trace, reference, good):
    if not good.any():
        return None
    ref, sample = reference[good], trace[good]
    delta = np.linalg.norm(sample[:, :, :3] - ref[:, :, :3], axis=2)
    joint = np.sqrt(np.mean((sample[:, :, 7:] - ref[:, :, 7:])**2, axis=2))
    return {'pelvis_mm': np.round(np.median(delta, axis=0)*1000, 3).tolist(),
            'joint_rmse_rad': np.round(np.median(joint, axis=0), 5).tolist()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--world', choices=['hull', 'capsule'], default='hull')
    p.add_argument('--sizes', nargs='+', type=int, default=[1, 16, 64, 256, 512, 1024])
    p.add_argument('--iterations', type=int)
    p.add_argument('--repeat', type=int, default=3)
    args = p.parse_args()
    if min(args.sizes) < 1 or max(args.sizes) > 8192 or not 1 <= args.repeat <= 20:
        p.error('invalid batch or repeat count')
    wp.init()
    wp.set_device('cuda:0')
    root = args.root
    with np.load(root / 'cases.npz') as src:
        data = dict(src)
    with np.load(root / 'cpu-full.npz') as src:
        base = dict(src)
    with np.load(root / f'cpu-{args.world}.npz') as src:
        local = dict(src)
    assert int(base['steps']) == int(local['steps']) == 192
    count = len(data['actions'])
    for n in args.sizes:
        if wp.get_device().free_memory < 6 * 2**30:
            raise MemoryError('leave VRAM for desktop')
        before = wp.get_device().free_memory
        batch = Batch(root / 'models' / (args.world + '.xml'), data, n, args.iterations)
        ids = np.arange(n) % len(base['trace'])
        start, act = np.divmod(ids, count)
        timings = []
        for i in range(args.repeat + 1):
            wp.synchronize()
            t = time.perf_counter()
            batch.reset(data, start, data['actions'][act])
            trace, bad, over = batch.run()
            elapsed = time.perf_counter() - t
            if i:
                timings.append(elapsed)
        rate = n*192 / float(np.median(timings))
        ok = ~bad & ~base['bad'][ids] & ~local['bad'][ids]
        stats = {'world': args.world, 'n': n, 'rate': round(rate), 'valid_rate': round(rate*(~bad).mean()),
                 'ratio_to_six_full': round(rate/base['rate'], 2), 'ratio_to_six_reduced': round(rate/local['rate'], 2),
                 'memory_mb': round((before - wp.get_device().free_memory) / 2**20),
                 'invalid': int(bad.sum()), 'overflow': int(np.bitwise_or.reduce(over)),
                 'vs_kitchen': compare(trace, base['trace'][ids], ok), 'vs_dojo': compare(trace, local['trace'][ids], ok)}
        print('RESULT', json.dumps(stats), flush=True)
        if n >= len(base['trace']):
            np.savez(root / f'{args.world}-{n}-{args.iterations or 100}.npz', trace=trace, bad=bad, over=over, ids=ids)
        del batch
        gc.collect()


if __name__ == '__main__':
    main()
