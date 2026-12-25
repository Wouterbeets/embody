"""Where the reflexes come from: hindsight practice in the task's own simulator, before the body is frozen.

  python practice.py egg|block [--touch] --out DIR --steps 2e7

Off-policy actor-critic with hindsight goals (the method the published numbers used), on 4 CPU cores. No demonstrations.
Nothing in this file is used by the body at run time. The body only loads the network it writes.
"""
import argparse
import json
import os
import time
from pathlib import Path

os.environ.setdefault('JAX_PLATFORMS', 'cpu')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')   # its idle threads spin and starve the simulator
import gymnasium_robotics  # noqa: E402
import jax  # noqa: E402
import jax.numpy as jnp  # noqa: E402
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from mujoco import rollout  # noqa: E402

import feel  # noqa: E402

ASSETS = Path(gymnasium_robotics.__file__).parent / 'envs/assets/hand'
FULL = mujoco.mjtState.mjSTATE_FULLPHYSICS
T = 100


def hand_table(path='hand.npz'):
    """Link sizes and joint axes read out of the hand's XML."""
    m = mujoco.MjModel.from_xml_path(str(ASSETS / 'manipulate_block.xml'))
    ids = [b for b in range(1, m.nbody) if m.body(b).name.startswith('robot0:')]
    where = {b: i for i, b in enumerate(ids)}
    joint, axis = np.full((len(ids), 2), -1), np.zeros((len(ids), 2, 3))
    for i, b in enumerate(ids):
        for k in range(m.body_jntnum[b]):
            j = m.body_jntadr[b] + k
            assert np.allclose(m.jnt_pos[j], 0)
            joint[i, k], axis[i, k] = m.jnt_qposadr[j], m.jnt_axis[j]
    spots, off = [], []
    for f in ('ff', 'mf', 'rf', 'lf', 'th'):
        g = m.geom(f'robot0:C_{f}distal')
        spots += [where[int(g.bodyid[0])]] * 2
        off += [g.pos + [0, 0, g.size[1]], [0, 0, 0]]
    np.savez(path, parent=[where.get(int(m.body_parentid[b]), -1) for b in ids], pos=m.body_pos[ids], quat=m.body_quat[ids],
             joint=joint, axis=axis, spots=spots, spot_pos=np.array(off))


class Practice:
    """Many hands at once, same XML as the benchmark, minus the ghost that shows the goal."""

    def __init__(self, kind, touch, n, h, seed, threads=4):
        self.kind, self.touch, self.n = kind, touch, n
        s = mujoco.MjSpec.from_file(str(ASSETS / f'manipulate_{kind}{"_touch_sensors" if touch else ""}.xml'))
        s.delete(s.body('target'))
        s.option.timestep = h
        self.m = m = s.compile()
        self.sub = round(.04 / h)
        self.obj = int(m.jnt_qposadr[m.joint('object:joint').id])
        self.objv = int(m.jnt_dofadr[m.joint('object:joint').id])
        assert self.obj == 24
        self.lo, self.hi = m.actuator_ctrlrange.T
        self.feelers = np.array([m.sensor_adr[i] for i in range(m.nsensor) if m.sensor(i).name.startswith('robot0:TS_')], int)
        assert len(self.feelers) == (92 if touch else 0)
        self.ds = [mujoco.MjData(m) for _ in range(threads)]
        self.pool = rollout.Rollout(nthread=threads)
        self.hand = feel.Hand(np.load(Path(__file__).parent / 'hand.npz'))
        self.rng = np.random.default_rng(seed)
        self.state, self.sens = np.zeros((n, mujoco.mj_stateSize(m, FULL))), np.zeros((n, m.nsensordata))
        self.goal, self.t = np.zeros((n, 7)), np.zeros(n, int)

    def spin(self, k):
        axis, ang = self.rng.uniform(-1, 1, (k, 3)), self.rng.uniform(-np.pi, np.pi, (k, 1))
        axis /= np.linalg.norm(axis, axis=1, keepdims=True)
        return np.concatenate([np.cos(ang / 2), np.sin(ang / 2) * axis], 1)

    def advance(self, state, a, steps=1):
        c = (self.hi + self.lo) / 2 + np.clip(a, -1, 1) * (self.hi - self.lo) / 2
        c = np.broadcast_to(c[:, None], (len(a), self.sub * steps, 20))
        s, y = self.pool.rollout(self.m, self.ds, state, c)
        return s[:, -1].copy(), y[:, -1].copy()

    def openings(self, k):
        """Same recipe as the benchmark's reset: random turn, small shift, ten steps to settle, still on the palm."""
        s = np.zeros((k, self.state.shape[1]))
        s[:, 1:1 + self.m.nq] = self.m.qpos0
        s[:, 1 + self.obj:4 + self.obj] += self.rng.normal(size=(k, 3), scale=.005)
        s[:, 4 + self.obj:8 + self.obj] = self.spin(k)
        s, y = self.advance(s, np.zeros((k, 20)), 10)
        ok = s[:, 3 + self.obj] > .04
        self.start, self.start_sens = s[ok], y[ok]

    def new_goals(self, pose):
        k = len(pose)
        return np.concatenate([pose[:, :3] + self.rng.uniform([-.04, -.06, 0], [.04, .02, .06], (k, 3)), self.spin(k)], 1)

    def reset(self, who):
        k = self.rng.integers(len(self.start), size=len(who))
        self.state[who], self.sens[who], self.t[who] = self.start[k], self.start_sens[k], 0
        self.goal[who] = self.new_goals(self.pose()[who])

    def bank(self, size=20000):
        """Remember moments when an object sat on its goal, so that keeping it there can be practised from there."""
        on = np.flatnonzero(won(self.pose(), self.goal) & (self.rng.random(self.n) < .1))
        self.kept = getattr(self, 'kept', [])
        self.kept += [(self.state[i].copy(), self.sens[i].copy(), self.goal[i].copy()) for i in on]
        self.kept = self.kept[-size:]

    def reset_to_kept(self, who):
        for i in who:
            self.state[i], self.sens[i], self.goal[i] = self.kept[self.rng.integers(len(self.kept))]

    def pose(self):
        return self.state[:, 1 + self.obj:8 + self.obj].copy()

    def view(self, who=slice(None)):
        s = self.state[who]
        q, v = s[:, 1:1 + self.m.nq], s[:, 1 + self.m.nq:1 + self.m.nq + self.m.nv]
        return feel.state_view(self.kind, self.hand, q[:, :24], v[:, :24], v[:, self.objv:self.objv + 6], q[:, self.obj:self.obj + 7],
                               self.sens[who][:, self.feelers] if self.touch else None)

    def step(self, a):
        self.state, self.sens = self.advance(self.state, a)
        self.t += 1
        bad = ~np.isfinite(self.state).all(1)
        self.state[bad] = self.start[0]
        return bad | (self.state[:, 3 + self.obj] < .1)     # off the hand: nothing brings it back


def won(pose, goal, tight=1.):
    d, w = feel.gaps(pose, goal)
    return (d < .01 * tight) & (w < .1 * tight)


def left(pose, goal):
    """How far from done, in one number: radians of turn plus a radian for every 2.5 cm."""
    d, w = feel.gaps(pose, goal)
    return w + 40 * d


def exam(world, net, episodes_seed=0):
    """Noise-free episodes in the benchmark's own time step; success read at the last step."""
    world.rng = np.random.default_rng([episodes_seed, 99])
    world.reset(np.arange(world.n))
    lost, ever = np.zeros(world.n, bool), np.zeros(world.n, bool)
    for _ in range(T):
        a = feel.act(net, np.concatenate([world.view(), feel.goal_view(world.pose(), world.goal)], 1))
        lost |= world.step(a)
        ever |= won(world.pose(), world.goal)
    d, w = feel.gaps(world.pose(), world.goal)
    return {'success': float((won(world.pose(), world.goal) & ~lost).mean()), 'ever': float(ever.mean()), 'dropped': float(lost.mean()),
            'pos_ok': float((d < .01).mean()), 'rot_ok': float((w < .1).mean()), 'median_turn_left': float(np.median(w)), 'median_cm_left': float(np.median(d) * 100)}


class Memory:
    def __init__(self, episodes, dim):
        self.x = np.zeros((episodes, T + 1, dim), np.float32)
        self.a = np.zeros((episodes, T, 20), np.float32)
        self.p, self.g = np.zeros((episodes, T + 1, 7)), np.zeros((episodes, 7))
        self.len, self.fell = np.zeros(episodes, int), np.zeros(episodes, bool)
        self.i = self.n = 0

    def add(self, x, a, p, g, length, fell):
        for k in range(len(length)):
            i = self.i
            self.x[i], self.a[i], self.p[i], self.g[i], self.len[i], self.fell[i] = x[k], a[k], p[k], g[k], length[k], fell[k]
            self.i, self.n = (i + 1) % len(self.len), min(self.n + 1, len(self.len))

    def batch(self, rng, b, hindsight, progress, gamma, plain=False, tight=1.):
        # by default progress is paid as a discounted potential, which cannot change which policy is best; --plain pays the bare drop
        e = rng.integers(self.n, size=b)
        L = self.len[e]
        t = (rng.random(b) * L).astype(int)
        # a goal the object really reached later in the same episode; not the fall itself
        last = L - self.fell[e]
        f = t + 1 + (rng.random(b) * np.maximum(last - t, 0)).astype(int)
        her = (rng.random(b) < hindsight) & (f <= last)
        goal = np.where(her[:, None], self.p[e, np.minimum(f, L)], self.g[e])
        p0, p1 = self.p[e, t], self.p[e, t + 1]
        end = self.fell[e] & (t + 1 == L)
        r = np.where(won(p1, goal, tight) & ~end, 0., -1.) + progress * np.where(end & plain, 0, left(p0, goal) - (1 if plain else gamma) * np.where(end, 0, left(p1, goal)))
        return (np.concatenate([self.x[e, t], feel.goal_view(p0, goal)], 1), self.a[e, t], r.astype(np.float32),
                np.concatenate([self.x[e, t + 1], feel.goal_view(p1, goal)], 1), end.astype(np.float32),
                np.clip(rng.normal(size=(b, 20), scale=.1), -.25, .25).astype(np.float32))


def read_plans(folder, seen, memory, world):
    """Planner episodes are (seed, observations, actions, goal quaternion, angles), observations in the benchmark's order."""
    import pickle
    for f in sorted(Path(folder).glob('*.pkl')):
        if f.name in seen:
            continue
        try:
            episodes = pickle.loads(f.read_bytes())
        except (EOFError, pickle.UnpicklingError):
            continue
        seen.add(f.name)
        for _, o, a, g, _ in episodes:
            n, pose = len(a), np.zeros((T + 1, 7))
            pose[:n + 1] = o[:, 54:61]
            x, act = np.zeros((T + 1, memory.x.shape[2]), np.float32), np.zeros((T, 20), np.float32)
            x[:n + 1] = feel.state_view(world.kind, world.hand, o[:, :24], o[:, 24:48], o[:, 48:54], o[:, 54:61])
            act[:n] = a
            memory.add([x], [act], [pose], [np.r_[pose[n, :3], g]], [n], [n < T])
        print('planner episodes', memory.n, flush=True)


def init(key, sizes, small_last=1.0):
    out = []
    for i, (a, b) in enumerate(zip(sizes[:-1], sizes[1:])):
        w = jax.random.normal(jax.random.fold_in(key, i), (a, b)) * (2 / a) ** .5
        out.append((w * (small_last if i == len(sizes) - 2 else 1), jnp.zeros(b)))
    return out


def actor(p, x):
    for w, b in p[:-1]:
        x = jax.nn.relu(x @ w + b)
    return x @ p[-1][0] + p[-1][1]


def critic(p, x):
    for w, b in p[:-1]:
        x = x @ w + b
        x = jax.nn.relu((x - x.mean(-1, keepdims=True)) / (x.std(-1, keepdims=True) + 1e-5))
    return (x @ p[-1][0] + p[-1][1])[..., 0]


def adam(p, g, s, lr):
    m, v, k = s
    k = k + 1
    m = jax.tree.map(lambda m, g: .9 * m + .1 * g, m, g)
    v = jax.tree.map(lambda v, g: .999 * v + .001 * g * g, v, g)
    p = jax.tree.map(lambda p, m, v: p - lr * (m / (1 - .9 ** k)) / (jnp.sqrt(v / (1 - .999 ** k)) + 1e-8), p, m, v)
    return p, (m, v, k)


def fresh(p):
    z = jax.tree.map(jnp.zeros_like, p)
    return z, z, jnp.zeros(())


def make_update(gamma, l2, tau):
    floor = -1 / (1 - gamma)

    def update(s, batch, mean, std, lr):
        x, a, r, y, end, blur = batch
        x, y = (jnp.clip((z - mean) / std, -5, 5) for z in (x, y))
        ya = jnp.concatenate([y, jnp.clip(jnp.tanh(actor(s['ta'], y)) + blur, -1, 1)], 1)
        nxt = jnp.stack([critic(c, ya) for c in s['tq']]).min(0)
        target = jnp.clip(r + gamma * jnp.where(end > 0, floor, nxt), floor * 1.5, -floor * .5)

        def q_loss(q):
            xa = jnp.concatenate([x, a], 1)
            return sum(((critic(c, xa) - target) ** 2).mean() for c in q)

        def a_loss(p):
            raw = actor(p, x)
            act = jnp.tanh(raw)
            xa = jnp.concatenate([x, act], 1)
            return -sum(critic(c, xa).mean() for c in s['q']) / len(s['q']) + l2 * (act ** 2).mean() + 1e-3 * (raw ** 2).mean()
        ql, qg = jax.value_and_grad(q_loss)(s['q'])
        al, ag = jax.value_and_grad(a_loss)(s['a'])
        q, qs = adam(s['q'], qg, s['qs'], lr)
        p, ps = adam(s['a'], ag, s['as'], lr)
        blend = lambda t, n: jax.tree.map(lambda t, n: t + tau * (n - t), t, n)
        return {'q': q, 'qs': qs, 'a': p, 'as': ps, 'tq': blend(s['tq'], q), 'ta': blend(s['ta'], p)}, ql, al, target.mean()

    @jax.jit
    def several(s, batches, mean, std, lr):
        s, out = jax.lax.scan(lambda s, b: (lambda r: (r[0], jnp.stack(r[1:])))(update(s, b, mean, std, lr)), s, batches)
        return s, *out.mean(0)
    return several


def export(p, mean, std):
    net = {'mean': np.asarray(mean), 'std': np.asarray(std)}
    for i, (w, b) in enumerate(p):
        net[f'w{i}'], net[f'b{i}'] = np.asarray(w), np.asarray(b)
    return net


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['egg', 'block'])
    ap.add_argument('--touch', action='store_true')
    ap.add_argument('--out', required=True)
    ap.add_argument('--steps', type=float, default=2e7)
    ap.add_argument('--hands', type=int, default=128)
    ap.add_argument('--batch', type=int, default=512)
    ap.add_argument('--updates', type=int, default=4, help='updates per step of all hands')
    ap.add_argument('--critics', type=int, default=2)
    ap.add_argument('--width', type=int, default=256)
    ap.add_argument('--h', type=float, default=.004, help='practice time step; exams always use the benchmark .002')
    ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--gamma', type=float, default=.98)
    ap.add_argument('--l2', type=float, default=.5)
    ap.add_argument('--hindsight', type=float, default=.8)
    ap.add_argument('--progress', type=float, default=5., help='extra reward per radian of progress')
    ap.add_argument('--plain', action='store_true', help='pay the undiscounted drop. Same as the discounted potential plus a small '
                    'running cost on distance. With gamma .93 the block needs it: median turn left went 1.5 -> 1.9 without')
    ap.add_argument('--tight', type=float, default=1., help='share of the tolerances that pays in practice; exams keep the real ones')
    ap.add_argument('--keep', type=float, default=0., help='share of episodes that start with the object already on its goal')
    ap.add_argument('--tau', type=float, default=.005)
    ap.add_argument('--memory', type=int, default=15000, help='episodes kept')
    ap.add_argument('--threads', type=int, default=4)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--resume')
    ap.add_argument('--turn-only', action='store_true', help='the Rotate benches: position does not count')
    ap.add_argument('--plans', help='folder of planner episodes (plan.py) mixed into every batch; new files are picked up as they land')
    ap.add_argument('--plan-share', type=float, default=.25)
    a = ap.parse_args()
    feel.PLACE = not a.turn_only
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'args.json').write_text(json.dumps(vars(a)))
    table = Path(__file__).parent / 'hand.npz'
    if not table.exists():
        hand_table(table)
    N, rng = a.hands, np.random.default_rng(a.seed)
    w = Practice(a.kind, a.touch, N, a.h, a.seed, a.threads)
    w.openings(20000)
    test = Practice(a.kind, a.touch, 300, .002, 12345, a.threads)
    test.openings(2000)
    w.reset(np.arange(N))
    w.t[:] = 0
    x = w.view()
    dim, full = x.shape[1], x.shape[1] + feel.goal_view(w.pose(), w.goal).shape[1]
    key = jax.random.PRNGKey(a.seed)
    k = jax.random.split(key, a.critics + 1)
    sizes = [a.width] * 3
    q = [init(k[i], [full + 20] + sizes + [1], .1) for i in range(a.critics)]
    p = init(k[-1], [full] + sizes + [20], .01)
    s = {'q': q, 'qs': fresh(q), 'a': p, 'as': fresh(p), 'tq': q, 'ta': p}
    mean, std, count, m2 = np.zeros(full), np.ones(full), 0, np.zeros(full)
    done_steps = 0
    if a.resume:
        with open(a.resume, 'rb') as f:
            import pickle
            s, mean, m2, count, done_steps = pickle.load(f)
        s = jax.tree.map(jnp.asarray, s)
        std = np.sqrt(m2 / count + 1e-4)
    mem = Memory(a.memory, dim)
    shown, seen = Memory(20000, dim) if a.plans else None, set()
    update = make_update(a.gamma, a.l2, a.tau)
    X, A, P = np.zeros((N, T + 1, dim), np.float32), np.zeros((N, T, 20), np.float32), np.zeros((N, T + 1, 7))
    # every hand has its own temperament, from careful to wild
    sigma, wild = np.linspace(0, .3, N)[:, None], np.linspace(0, .3, N)
    rows = np.arange(N)
    reflex = jax.jit(lambda p, x, mean, std: jnp.tanh(actor(p, jnp.clip((x - mean) / std, -5, 5))))
    began, step, ups, recent, tally = time.time(), done_steps, 0, [], []
    next_exam = step + 250_000
    # stagger the hands so episodes do not all end together
    first = rng.integers(1, T + 1, N)
    while step < a.steps:
        pose = w.pose()
        X[rows, w.t], P[rows, w.t] = x, pose
        both = np.concatenate([x, feel.goal_view(pose, w.goal)], 1)
        if step - done_steps < 20000 and not a.resume:
            act = rng.uniform(-1, 1, (N, 20))
        else:
            act = np.asarray(reflex(s['a'], both, mean.astype(np.float32), std.astype(np.float32))) + rng.normal(size=(N, 20)) * sigma
            act = np.where(rng.random((N, 1)) < wild[:, None], rng.uniform(-1, 1, (N, 20)), np.clip(act, -1, 1))
        A[rows, w.t] = act
        n = len(both)
        if step - done_steps < 3e6 and not a.resume:
            delta = both - mean
            count += n
            mean = mean + delta.sum(0) / count
            m2 = m2 + (delta * (both - mean)).sum(0)
            std = np.sqrt(m2 / count + 1e-4)
        fell = w.step(act)
        if a.keep:
            w.bank()
        step += N
        x = w.view()
        over = fell | (w.t >= T) | ((step - done_steps) // N >= first) & (first > 0)
        if over.any():
            e = np.flatnonzero(over)
            first[e] = 0
            X[e, w.t[e]], P[e, w.t[e]] = x[e], w.pose()[e]
            mem.add(X[e], A[e], P[e], w.goal[e], w.t[e], fell[e])
            for i in e:
                if i < N // 10 and w.t[i] >= 1:
                    recent.append(bool(won(P[i, w.t[i]], w.goal[i]) and not fell[i]))
            w.reset(e)
            if a.keep and len(w.kept) > 200:
                w.reset_to_kept(e[rng.random(len(e)) < a.keep])
            x[e] = w.view(e)
        if a.plans and (step // N) % 400 == 1:
            read_plans(a.plans, seen, shown, w)
        if mem.n * T > 20000:
            b = a.batch * a.updates
            b2 = int(b * a.plan_share) if shown and shown.n else 0
            z = mem.batch(rng, b - b2, a.hindsight, a.progress, a.gamma, a.plain, a.tight)
            if b2:
                mix = rng.permutation(b)
                z = [np.concatenate(u)[mix] for u in zip(z, shown.batch(rng, b2, a.hindsight, a.progress, a.gamma, a.plain, a.tight))]
            s, ql, al, tm = update(s, [u.reshape((a.updates, a.batch) + u.shape[1:]) for u in z], mean.astype(np.float32), std.astype(np.float32),
                                   a.lr if step < .7 * a.steps else a.lr * .3)
            ups += 1
            if ups % 50 == 0:
                tally.append([float(ql), float(al), float(tm)])
        if step >= next_exam or step >= a.steps:     # the last step is always examined and saved
            next_exam += 250_000
            net = export(s['a'], mean, std)
            r = exam(test, {k: v.astype(np.float32) for k, v in net.items()})
            row = {'steps': step, 'min': round((time.time() - began) / 60, 1), **{k: round(v, 3) for k, v in r.items()},
                   'practice': round(float(np.mean(recent[-400:] or [0])), 3), 'q_loss': round(float(np.mean([t[0] for t in tally[-50:]])), 2),
                   'target': round(float(np.mean([t[2] for t in tally[-50:]])), 1)}
            print(json.dumps(row), flush=True)
            with open(out / 'log.jsonl', 'a') as f:
                f.write(json.dumps(row) + '\n')
            np.savez(out / 'reflex.npz', **{k: v.astype(np.float32) for k, v in net.items()})
            import pickle
            with open(out / 'state.tmp', 'wb') as f:
                pickle.dump((jax.tree.map(np.asarray, s), mean, m2, count, step), f)
            os.replace(out / 'state.tmp', out / 'state.pkl')


if __name__ == '__main__':
    main()
