"""Evolve side/prone -> settled supine without evaluating the launch on a surrogate."""
import argparse
import json
from pathlib import Path

import mujoco_warp as mw
import numpy as np
import warp as wp
from batch import Batch, device, measure
from screen import thermal_check

TICKS = 760


@wp.kernel
def turn(clock: wp.array(dtype=float), q: wp.array2d(dtype=float), v: wp.array2d(dtype=float),
         u: wp.array2d(dtype=float), targets: wp.array3d(dtype=float), kp: wp.array(dtype=float),
         kd: wp.array(dtype=float), limits: wp.array(dtype=float), qa: wp.array(dtype=int),
         va: wp.array(dtype=int), act: wp.array(dtype=int), frames: wp.array(dtype=int),
         second: wp.array(dtype=int), strength: wp.array(dtype=float), ready: wp.array(dtype=float)):
    i, j = wp.tid()
    tick = int(clock[i] * 500.0 + .5) + 1
    first = frames[i]
    mid = second[i]
    a = targets[i, 0, j]
    b = targets[i, 1, j]
    t = float(tick)/float(first)
    if tick > first + mid:
        a = targets[i, 2, j]
        b = ready[j]
        t = wp.min(1., float(tick-first-mid)/200.)
    elif tick > first:
        a = targets[i, 1, j]
        b = targets[i, 2, j]
        t = float(tick-first)/float(mid)
    target = a + (b-a)*t*t*(3.-2.*t)
    torque = kp[j]*(target-q[i, qa[j]]) - kd[j]*v[i, va[j]]
    u[i, act[j]] = wp.clamp(torque, -limits[j], limits[j]) * strength[i]


@wp.kernel
def settled(clock: wp.array(dtype=float), q: wp.array2d(dtype=float), v: wp.array2d(dtype=float),
            streak: wp.array(dtype=int)):
    i = wp.tid()
    facing = 2. * (q[i, 4]*q[i, 6] - q[i, 3]*q[i, 5])
    linear = wp.length(wp.vec3(v[i, 0], v[i, 1], v[i, 2]))
    angular = wp.length(wp.vec3(v[i, 3], v[i, 4], v[i, 5]))
    if clock[i] > .95 and facing >= .88 and q[i, 2] < .15 and linear < .25 and angular < 1.5:
        streak[i] += 1
    else:
        streak[i] = 0


class RollBatch(Batch):
    def __init__(self, path, data, n):
        self.ready = device(data['ready'])
        self.streak = wp.zeros(n, dtype=int)
        super().__init__(path, data, n)

    def step(self):
        wp.launch(turn, dim=(self.n, 43), inputs=[*self.inputs, self.ready])
        mw.step(self.model, self.d)
        d = self.d
        wp.launch(measure, dim=(self.n, 50), inputs=[d.time, d.qpos, d.qvel, self.bad, self.samples])
        wp.launch(settled, dim=self.n, inputs=[d.time, d.qpos, d.qvel, self.streak])

    def race(self, data, starts, pop):
        if len(starts)*len(pop) != self.n:
            raise ValueError('all motions must see identical starts')
        genes = np.repeat(pop, len(starts), axis=0)
        ix = np.tile(starts, len(pop))
        targets = data['poses'][ix].copy()
        targets[:, 1:, :] = genes[:, 2:].reshape(self.n, 2, 43)
        self.reset(data, ix, 2*genes[:, 0], targets)
        self.inputs[-2].assign(genes[:, 1].astype(np.int32))
        self.streak.zero_()
        for _ in range(TICKS):
            wp.capture_launch(self.graph)
        wp.synchronize()
        if not np.allclose(self.d.time.numpy(), TICKS/500, atol=.00002):
            raise RuntimeError('clock discontinuity')
        overflow = self.d.overflow.numpy()
        # Nonconvergence or acceleration faults invalidate those lanes. Buffer
        # exhaustion can affect neighbours; refuse that entire batch.
        faults = int(mw.OverflowType.BADQACC | mw.OverflowType.ITERATIONS | mw.OverflowType.LS_ITERATIONS)
        if np.any(overflow & ~faults):
            raise RuntimeError(f'capacity overflow: {np.bitwise_or.reduce(overflow)}')
        if overflow.any():
            print('Rejected solver faults:', int(np.count_nonzero(overflow)), flush=True)
        q = self.d.qpos.numpy()
        streak = self.streak.numpy()
        bad = (self.bad.numpy() != 0) | (overflow != 0)
        success = (streak >= 50) & ~bad
        facing = 2*(q[:, 4]*q[:, 6] - q[:, 3]*q[:, 5])
        quality = success + .15*facing + .001*streak - .3*np.abs(q[:, 2]-.065)
        bad |= ~np.isfinite(quality)
        success &= ~bad
        quality[bad] = -2.
        return np.stack([a.reshape(len(pop), -1).mean(1) for a in (quality, success, bad)], axis=1)


def spawn(data, n, rng, elites=None):
    priors = data['seeds'].reshape(-1, 86)
    pop = np.column_stack((rng.integers(145, 261, (n, 2)), priors[rng.integers(len(priors), size=n)]))
    if elites is None:
        pop[:len(priors), 2:] = priors
        keep = len(priors)
    else:
        keep = len(elites)
        a, b = rng.integers(keep, size=(2, n*3//4))
        mix = rng.uniform(0, .35, (len(a), 1))
        pop[:len(a)] = elites[a] * (1-mix) + elites[b]*mix
        pop[:keep] = elites
    size = n-keep
    pop[keep:, :2] += rng.normal(0., 18., (size, 2))
    pop[:, :2] = np.round(pop[:, :2]).clip(120, 250)
    q = pop[keep:, 2:].reshape(size, 2, 43)
    scale = rng.choice([.06, .16, .32, .55], size=(size, 1, 1))
    q[:, :, :29] += scale * rng.normal(size=(size, 2, 29)) * (rng.random((size, 2, 29)) < .55)
    q[:] = np.clip(q, data['lower'], data['upper'])
    return pop


def diverse(pop, scores, count):
    selected = []
    for i in np.argsort(-scores[:, 0]):
        if all(np.linalg.norm(pop[i, 2:]-pop[k, 2:]) > .1 for k in selected):
            selected.append(i)
        if len(selected) == count:
            break
    if len(selected) < count:
        raise ValueError('population collapsed')
    return np.array(selected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--generations', type=int, default=16)
    p.add_argument('--batch', type=int, choices=(1024, 2048, 4096), default=4096)
    args = p.parse_args()
    if not 1 <= args.generations <= 64:
        p.error('1..64 generations')
    root, n = args.root, args.batch
    with np.load(root/'poses.npz') as f:
        data = dict(f)
    rng = np.random.default_rng(3157)
    thermal_check()
    wp.init()
    wp.set_device('cuda:0')
    training = RollBatch(root/'models/capsule.xml', data, n)
    pools = {}
    for i, pose in enumerate(data['families']):
        elites, archive = None, []
        for g in range(args.generations):
            thermal_check()
            pop = spawn(data, n//16, rng, elites)
            scores = training.race(data, 128*i + rng.choice(64, 16, replace=False), pop)
            top = diverse(pop, scores, 16)
            elites = pop[top]
            archive.append((elites, scores[top]))
            np.savez(root/f'{pose}-elite.npz', elite=elites, stats=scores[top])
            print('SEARCH', pose, g+1, scores[top[0]].tolist(), flush=True)
        all_pop, all_scores = (np.vstack(pairs) for pairs in zip(*archive, strict=True))
        selection = diverse(all_pop, all_scores, min(len(all_pop), n//64))
        pools[pose] = np.resize(all_pop[selection], (n//64, 88))
    del training
    validation = RollBatch(root/'models/hull.xml', data, n)
    winners = {}
    for i, pose in enumerate(data['families']):
        thermal_check()
        pop = pools[pose]
        scores = validation.race(data, 128*i + np.arange(64, 128), pop)
        top = diverse(pop, scores, 4)
        winners[str(pose)] = [{'motion': pop[j].tolist(), 'rate': float(scores[j, 1]),
                               'invalid': float(scores[j, 2])} for j in top]
        print('HULL', pose, scores[top].tolist(), flush=True)
    with (root/'rolls.json').open('x') as f:
        json.dump(winners, f, allow_nan=False)


if __name__ == '__main__':
    main()
