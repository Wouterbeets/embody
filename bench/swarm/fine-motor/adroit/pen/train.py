"""Teach the pen reflex: a small network that sees the pen, moves the fingers, and is paid for keeping the pen in the wanted direction.

PPO from scratch, no demonstrations and no benchmark seed. Differences from the practised moves of practice.py: the network looks at
the pen on every beat, half of the pupils see it through the late, blurred camera, starts are shifted, motors are noisy, and
letting go ends the pay. So holding on to the end is what it learns, not passing through.

  python train.py SECONDS [--fresh]      from scratch, or from reflex-state.pkl. Writes reflex.npz (the body's copy)
  python train.py SECONDS --settle       the last part: random moves are no longer rewarded for their own sake
  python train.py --test                 how the current reflex does on made-up directions
"""
import os
import pickle
import sys
import time
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')
for v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ.setdefault(v, '1')
import numpy as np

from reflex import BEAT, SMOOTH, features, forward

HERE = Path(__file__).resolve().parent
GAMMA, LAM = .98, .95
PUPILS, STEPS, EPOCHS, BATCH = 384, 48, 5, 3072
CURIOUS = 0. if '--settle' in sys.argv else .002


def turned(v, twist):
    """v after a small rotation."""
    v = v + np.cross(twist, v)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


class Class:
    """Many hands at once, on the benchmark's own model."""

    def __init__(self, n, seed, test=None):
        import gymnasium
        import gymnasium_robotics
        import mujoco
        from mujoco import rollout
        gymnasium.register_envs(gymnasium_robotics)
        self.env = gymnasium.make('AdroitHandPenSparse-v2').unwrapped
        self.env.reset(seed=0)
        self.m, self.n, self.test, self.rng = self.env.model, n, test, np.random.default_rng(seed)
        full = mujoco.mjtState.mjSTATE_FULLPHYSICS
        self.home = np.zeros(mujoco.mj_stateSize(self.m, full))
        mujoco.mj_getState(self.m, self.env.data, self.home, full)
        self.datas = [mujoco.MjData(self.m) for _ in range(4)]
        self.roll = rollout.Rollout(nthread=4)
        self.base = self.env.data.xpos[self.env.obj_body_id] - self.env.init_qpos[-6:-3]
        w, x, y, z = self.m.body_quat[self.env.obj_body_id]
        self.frame = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                               [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                               [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        self.rest = (-self.env.act_mean / self.env.act_rng)
        self.x = np.tile(self.home, (n, 1))
        self.goal, self.t = np.zeros((n, 3)), np.zeros(n, int)
        for k in ('camera', 'blur', 'motor'):
            setattr(self, k, np.zeros(n))
        self.offset, self.twist, self.goaltwist = np.zeros((n, 3)), np.zeros((n, 3)), np.zeros((n, 3))
        self.last = np.tile(self.rest, (n, 1))
        self.q, self.pen = [np.zeros((n, 24))] * 5, [np.zeros((n, 6))] * 5
        self.shown, self.coming = np.zeros((n, 9)), np.zeros((n, 9))
        self.fresh(np.arange(n))
        if test is None:
            self.t = self.rng.integers(0, 100, n) * BEAT        # so they do not all end together

    def pose(self, x):
        """Pen centre and direction from the joint values: three slides, then hinges about x, y, z."""
        s, h = x[:, 25:28], x[:, 28:31]
        ca, sa, cb, sb = np.cos(h[:, 0]), np.sin(h[:, 0]), np.cos(h[:, 1]), np.sin(h[:, 1])
        return np.concatenate([self.base + s @ self.frame.T, np.stack([sb, -sa * cb, ca * cb], 1) @ self.frame.T], 1)

    def goals(self, n):
        from gymnasium_robotics.utils.rotations import euler2quat
        a = self.rng.uniform(-1, 1, (n, 2))
        w, x, y, z = euler2quat(np.c_[a, np.zeros(n)]).T
        return np.stack([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)], 1)

    def picture(self, who):
        r, k, b = self.rng, len(who), self.blur[who][:, None]
        p = self.pose(self.x[who])
        def jitter():
            return b * r.normal(0, np.radians(.5) / 3 ** .5, (k, 3))
        return np.concatenate([p[:, :3] + self.offset[who] + b * r.normal(0, .001, (k, 3)),
                               turned(p[:, 3:], self.twist[who] + jitter()), turned(self.goal[who], self.goaltwist[who] + jitter())], 1)

    def fresh(self, who, spare=()):
        """New episodes. In class, some go on from where another hand is right now, with a new direction."""
        k, r = len(who), self.rng
        if not k:
            return
        x = np.tile(self.home, (k, 1))
        last = np.tile(self.rest, (k, 1))
        shift = np.full(k, self.test['shift']) if self.test else np.where(r.random(k) < .3, 0, r.uniform(0, 1.5, k))
        x[:, 25:28] += r.normal(0, .002, (k, 3)) * shift[:, None]
        x[:, 28:31] += r.normal(0, np.radians(2), (k, 3)) * shift[:, None]
        if len(spare):
            go_on = np.flatnonzero(r.random(k) < .35)
            other = r.choice(spare, len(go_on))
            x[go_on], last[go_on] = self.x[other], self.last[other]
        self.x[who], self.last[who], self.t[who], self.goal[who] = x, last, 0, self.goals(k)
        self.camera[who] = self.test['camera'] if self.test else r.random(k) < .5
        self.blur[who] = 1 if self.test else r.uniform(.5, 1.4, k)
        self.motor[who] = self.test['motor'] if self.test else np.where(r.random(k) < .3, 0, r.uniform(0, .06, k))
        b = self.blur[who][:, None]
        self.offset[who] = b * r.normal(0, .003, (k, 3))
        self.twist[who], self.goaltwist[who] = (b * r.normal(0, np.radians(2) / 3 ** .5, (k, 3)) for _ in range(2))
        self.shown[who] = self.picture(who)
        self.coming[who] = self.shown[who]
        seen = self.seen()
        for i in range(5):
            self.q[i], self.pen[i] = self.q[i].copy(), self.pen[i].copy()
            self.q[i][who], self.pen[i][who] = x[:, 1:25], seen[who, :6]

    def seen(self):
        real = np.concatenate([self.pose(self.x), self.goal], 1)
        return np.where(self.camera[:, None] > 0, self.shown, real)

    def look(self):
        """What the pupils may see, and what only their teacher sees."""
        s = self.seen()
        age = np.where(self.camera > 0, self.t - 7 * np.maximum(0, self.t // 7 - 1), 0)
        obs = features(self.q[::2], self.pen[::2], self.last, s[:, 6:], age)
        p = self.pose(self.x)
        true = np.concatenate([(p[:, :3] - [0, -.2, .25]) * 20, p[:, 3:], self.goal, (p[:, 3:] * self.goal).sum(1, keepdims=True),
                               self.x[:, 28:31], self.x[:, 31:55] * .1, self.x[:, 55:58], self.x[:, 58:61] * .1, self.motor[:, None] * 20], 1)
        return obs, np.concatenate([obs, true.astype(np.float32)], 1)

    def step(self, ask):
        self.last = self.last + SMOOTH * (np.clip(ask, -1, 1) - self.last)
        right = np.zeros((BEAT, self.n), bool)
        for i in range(BEAT):
            a = np.clip(self.last + self.rng.normal(0, 1, self.last.shape) * self.motor[:, None], -1, 1)
            ctrl = np.repeat((self.env.act_mean + a * self.env.act_rng)[:, None], self.env.frame_skip, 1)
            self.x = self.roll.rollout(self.m, self.datas, self.x, ctrl)[0][:, -1]
            self.t += 1
            snap = np.flatnonzero((self.camera > 0) & (self.t % 7 == 0))
            if len(snap):
                self.shown[snap], self.coming[snap] = self.coming[snap], self.picture(snap)
            p = self.pose(self.x)
            far, dot = np.linalg.norm(p[:, :3] - [0, -.2, .25], axis=1), (p[:, 3:] * self.goal).sum(1)
            right[i] = (far < .075) & (dot > .95)
        fell = p[:, 2] < .16
        pay = .1 * (dot + right[-1] + .5 * (dot > .975) * right[-1] - 6 * np.maximum(far - .03, 0)
                    - .003 * ((np.clip(ask, -1, 1) - self.last) ** 2).sum(1)) - 1. * fell
        self.q, self.pen = [self.x[:, 1:25], *self.q[:4]], [self.seen()[:, :6], *self.pen[:4]]
        return pay, fell, right


def layers(rng, sizes, last):
    out = []
    for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
        w = np.linalg.qr(rng.normal(size=(max(a, b), min(a, b))))[0]
        w = w if a >= b else w.T
        out += [(w * (last if i == len(sizes) - 2 else 1.4)).astype(np.float32), np.zeros(b, np.float32)]
    return out


def exam(net, mean, std, n=256, seed=1, **test):
    """Every hand plays one whole episode with the reflex as the body will use it."""
    c = Class(n, seed, {'shift': 0., 'camera': 0, 'motor': 0., **test})
    rights, fell = [], np.zeros(n, bool)
    for _ in range(200 // BEAT):
        ask = forward(net, np.clip((c.look()[0] - mean) / std, -6, 6))
        _, f, r = c.step(ask)
        rights += [*r]
        fell |= f
    r = np.array(rights)
    return {'any': r.any(0).mean(), 'held': (r.sum(0) > 20).mean(), 'end': r[-1].mean(), 'fell': fell.mean()}


def show(net, mean, std, n=128):
    for name, test in {'exact': {}, 'exact shifted': {'shift': 1.}, 'camera': {'camera': 1}, 'camera shifted, motor .05': {'camera': 1, 'shift': 1., 'motor': .05}}.items():
        print(f'   {name:26s}', '  '.join(f'{k} {100 * v:5.1f}' for k, v in exam(net, mean, std, n, **test).items()), flush=True)


def main():
    if '--test' in sys.argv:
        z = np.load(HERE / 'reflex.npz')
        return show([z[f'w{i}'] for i in range(len(z.files) - 3)], z['mean'], z['std'], 512)
    import jax
    import jax.numpy as jnp
    began, limit, file = time.time(), float(sys.argv[1]), HERE / 'reflex-state.pkl'
    c, rng = Class(PUPILS, int(began)), np.random.default_rng(int(began))
    obs, full = c.look()
    if file.exists() and '--fresh' not in sys.argv:
        s = pickle.loads(file.read_bytes())
    else:
        pol = {'net': layers(rng, [obs.shape[1], 256, 256, 24], .01), 'log': np.full(24, -.7, np.float32),
               'value': layers(rng, [full.shape[1], 256, 256, 1], 1.)}
        s = {'p': pol, 'm': jax.tree.map(np.zeros_like, pol), 'v': jax.tree.map(np.zeros_like, pol), 'k': 0, 'lr': 3e-4,
             'mean': np.zeros(full.shape[1], np.float32), 'var': np.ones(full.shape[1], np.float32), 'count': 1e-3, 'ticks': 0, 'round': 0}
    d = obs.shape[1]

    def loss(p, o, f, a, old, adv, ret, mu0, log0):
        mu, log = forward(p['net'], o, jnp), p['log']
        lp = (-.5 * ((a - mu) / jnp.exp(log)) ** 2 - log).sum(1)
        ratio = jnp.exp(lp - old)
        v = forward(p['value'], f, jnp)[:, 0]
        kl = (log - log0 + (jnp.exp(2 * log0) + (mu0 - mu) ** 2) / (2 * jnp.exp(2 * log)) - .5).sum(1).mean()
        edge = (jnp.maximum(jnp.abs(mu) - 1.2, 0) ** 2).sum(1).mean()
        return -jnp.minimum(ratio * adv, jnp.clip(ratio, .8, 1.2) * adv).mean() + ((v - ret) ** 2).mean() - CURIOUS * log.sum() + .1 * edge, kl

    @jax.jit
    def learn(p, m, v, k, lr, *batch):
        (_, kl), g = jax.value_and_grad(loss, has_aux=True)(p, *batch)
        size = jnp.sqrt(sum((x ** 2).sum() for x in jax.tree.leaves(g)))
        g = jax.tree.map(lambda x: x * jnp.minimum(1, 1 / (size + 1e-8)), g)
        m = jax.tree.map(lambda a, b: .9 * a + .1 * b, m, g)
        v = jax.tree.map(lambda a, b: .999 * a + .001 * b * b, v, g)
        p = jax.tree.map(lambda x, a, b: x - lr * (a / (1 - .9 ** k)) / (jnp.sqrt(b / (1 - .999 ** k)) + 1e-8), p, m, v)
        return p, m, v, kl

    def save():
        t = str(file) + '.tmp'
        Path(t).write_bytes(pickle.dumps(jax.tree.map(np.asarray, s)))
        os.replace(t, file)
        net = {f'w{i}': np.asarray(w) for i, w in enumerate(s['p']['net'])}
        np.savez_compressed(HERE / 'reflex.npz', mean=s['mean'][:d], std=np.sqrt(s['var'][:d]) + 1e-4, rest=c.rest, **net)

    pays, ends, shown = np.zeros(PUPILS), [], time.time()
    while time.time() - began < limit:
        std = lambda: np.sqrt(s['var']) + 1e-4
        p = jax.tree.map(np.asarray, s['p'])
        rows, sig = [], np.exp(p['log'])
        if s['count'] < 1:
            s['mean'], s['var'] = full.mean(0), full.var(0) + 1e-2
        mean, dev, raws = s['mean'], std(), []
        for _ in range(STEPS):
            raws.append(full)
            f = np.clip((full - mean) / dev, -6, 6)
            mu, v = forward(p['net'], f[:, :d]), forward(p['value'], f)[:, 0]
            a = mu + sig * rng.normal(size=mu.shape).astype(np.float32)
            pay, fell, right = c.step(a)
            pays += right[-1]
            over = c.t >= 200
            full = c.look()[1]
            after = forward(p['value'], np.clip((full - mean) / dev, -6, 6))[:, 0]
            rows.append((f, a, (-.5 * ((a - mu) / sig) ** 2 - p['log']).sum(1), mu, v, pay + GAMMA * after * ~fell, after, fell | over))
            stop = np.flatnonzero(fell | over)
            ends += [(pays[i], fell[i]) for i in stop]
            pays[stop] = 0
            alive = np.flatnonzero(~fell & (c.pose(c.x)[:, 2] > .2))
            c.fresh(stop, alive)
            full = c.look()[1]
        f, a, old, mu, v, target, after, stop = (np.stack(z) for z in zip(*rows))
        adv, run = np.zeros_like(v), 0
        for i in reversed(range(STEPS)):
            run = target[i] - v[i] + GAMMA * LAM * run * ~stop[i]
            adv[i] = run
        ret = (adv + v).reshape(-1).astype(np.float32)
        adv = ((adv - adv.mean()) / (adv.std() + 1e-8)).reshape(-1).astype(np.float32)
        f, a, old, mu = f.reshape(len(ret), -1), a.reshape(len(ret), -1).astype(np.float32), old.reshape(-1).astype(np.float32), mu.reshape(len(ret), -1)
        log0 = s['p']['log']
        for _ in range(EPOCHS):
            kls, order = [], rng.permutation(len(ret))
            for b in order.reshape(-1, BATCH):
                s['k'] += 1
                s['p'], s['m'], s['v'], kl = learn(s['p'], s['m'], s['v'], s['k'], s['lr'], f[b][:, :d], f[b], a[b], old[b], adv[b], ret[b], mu[b], log0)
                kls.append(float(kl))
            kl = np.mean(kls)
            s['lr'] = float(np.clip(s['lr'] / 1.3 if kl > .02 else s['lr'] * 1.15 if kl < .008 else s['lr'], 2e-5, 1.5e-3))
            if kl > .04:
                break
        raw = np.concatenate(raws)
        n0, n1 = s['count'], len(raw)
        gap, w = raw.mean(0) - s['mean'], n1 / (n0 + n1)
        s['var'] = (s['var'] * (1 - w) + raw.var(0) * w + gap ** 2 * w * (1 - w)).astype(np.float32)
        s['mean'], s['count'] = (s['mean'] + gap * w).astype(np.float32), min(n0 + n1, 5e6)
        s['ticks'] += STEPS * PUPILS * BEAT
        s['round'] += 1
        if s['round'] % 10 == 0:
            e = np.array(ends[-800:])
            print(f"round {s['round']} {s['ticks'] / 1e6:.1f}M ticks {time.time() - began:.0f}s  beats right {e[:, 0].mean():.1f}  fell {100 * e[:, 1].mean():.0f}%  "
                  f"noise {np.exp(np.asarray(s['p']['log'])).mean():.2f} lr {s['lr']:.1e} kl {kl:.3f} pay {np.stack([r[5] for r in rows]).mean():.2f}", flush=True)
        if time.time() - shown > 420:
            save()
            show([np.asarray(w) for w in s['p']['net']], s['mean'][:d], (np.sqrt(s['var']) + 1e-4)[:d])
            shown = time.time()
    save()
    show([np.asarray(w) for w in s['p']['net']], s['mean'][:d], (np.sqrt(s['var']) + 1e-4)[:d])


if __name__ == '__main__':
    main()
