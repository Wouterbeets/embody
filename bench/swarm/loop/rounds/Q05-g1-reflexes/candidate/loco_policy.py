"""Learned 50 Hz whole-body control: one observation schema and one C kernel for getup and locomotion.

Both policies are trained by train_loco.py. Live Python has no numpy; everything here is stdlib + ctypes.
"""
import ctypes
import json
import math
from array import array
from pathlib import Path

from robot_core import mirror

HERE = Path(__file__).resolve().parent
DEC, NOBS, NACT = 10, 105, 29
STANCE_DROP = 0.25          # live crouch limit (trained to 0.30); derived["down"] allows z >= 0.45 on loaded feet
VMAX = (1.2, 0.6, 0.5, 1.3)  # trained forward, backward, lateral m/s and yaw rad/s


def quat_rows(q):
    """Rows of R (world from pelvis) for a wxyz quaternion."""
    w, x, y, z = q
    return ((1 - 2*(y*y + z*z), 2*(x*y - w*z), 2*(x*z + w*y)),
            (2*(x*y + w*z), 1 - 2*(x*x + z*z), 2*(y*z - w*x)),
            (2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)))


def yaw_of(q):
    w, x, y, z = q
    return math.atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z))


def mirror_state(s):
    b, m = s['body'], s['motors']
    q, v, w = b['pelvis_quat'], b['pelvis_vel'], b['pelvis_angvel']
    return {'body': {'pelvis_quat': [q[0], -q[1], q[2], -q[3]], 'pelvis_vel': [v[0], -v[1], v[2]], 'pelvis_pos': b['pelvis_pos'],
                     'pelvis_angvel': [-w[0], w[1], -w[2]], 'foot_fn': b['foot_fn'][::-1]},
            'motors': {'q': mirror(m['q']), 'dq': mirror(m['dq'])}}


class Net:
    """Lazy MLP artifact: <name>.json + <name>.bin. Loads on first use so tools can import without the .so."""
    _lib = None

    def __init__(self, name):
        meta = json.loads((HERE / f'{name}.json').read_text())
        self.q0, self.scale, self.z0 = meta['q0'], meta['scale'], meta['z0']
        self.kp, self.kd = meta['kp'], meta['kd']
        dims = meta['dims']
        if dims[0] != NOBS or dims[-1] != NACT:
            raise ValueError(f'{name}: schema {dims[0]}->{dims[-1]}, expected {NOBS}->{NACT}')
        w = array('f')
        w.frombytes((HERE / f'{name}.bin').read_bytes())
        need = 2*dims[0] + sum((a + 1)*b for a, b in zip(dims, dims[1:]))
        if len(w) != need:
            raise ValueError(f'{name}: {len(w)} weights, expected {need}')
        self.w, self.dims, self.layers = w, (ctypes.c_int * len(dims))(*dims), len(dims) - 1
        self.wp = (ctypes.c_float * len(w)).from_buffer(w)
        self.x, self.y = (ctypes.c_float * NOBS)(), (ctypes.c_float * NACT)()

    def __call__(self, obs):
        if len(obs) != NOBS:
            raise ValueError(f'observation has {len(obs)} values, expected {NOBS}')
        if Net._lib is None:
            Net._lib = ctypes.CDLL(str(HERE / 'libloco_net.so'))
        self.x[:] = obs
        if Net._lib.loco_mlp(self.wp, self.dims, self.layers, self.x, self.y):
            raise RuntimeError('loco_mlp rejected the network shape')
        return list(self.y)


class PolicyRunner:
    """Holds the recurrent bits (previous applied action, gait clock) and the 50 Hz target between decisions."""

    def __init__(self, name, q_min, q_max):
        self.net, self.lo, self.hi = Net(name), q_min, q_max
        self.reset()

    def reset(self):
        self.k, self.prev, self.tgt, self.phase, self.dh = 0, None, None, 0.0, 0.0

    def step(self, state, cmd=(0.0, 0.0, 0.0), dh=0.0, upper=None, rate=1.0):
        """Return 29 joint targets. `upper` (17 values, waist + arms) replaces the policy's own arm targets."""
        net = self.net
        if self.k % DEC == 0:
            b, m = state['body'], state['motors']
            q, dq = m['q'], m['dq']
            if self.prev is None:
                self.prev = [max(-8., min(8., (q[i] - net.q0[i]) / net.scale[i])) for i in range(NACT)]
            moving = abs(cmd[0]) + abs(cmd[1]) + abs(cmd[2]) > .03
            self.dh += max(-.006, min(.006, max(-STANCE_DROP, min(0., dh)) - self.dh))
            if moving:
                self.phase = (self.phase + .02*rate*(1.45 + .35*math.hypot(cmd[0], cmd[1]))) % 1.
            R, v = quat_rows(b['pelvis_quat']), b['pelvis_vel']
            a = 2*math.pi*self.phase
            obs = [*R[2], *(.25*w for w in b['pelvis_angvel']),
                   *(R[0][i]*v[0] + R[1][i]*v[1] + R[2][i]*v[2] for i in range(3)), b['pelvis_pos'][2],
                   *(cmd if moving else (0., 0., 0.)), 4*self.dh,
                   math.sin(a) if moving else 0., math.cos(a) if moving else 0.,
                   *(1. if f > 5. else 0. for f in b['foot_fn']),
                   *(q[i] - net.q0[i] for i in range(NACT)), *(.05*dq[i] for i in range(NACT)), *(.25*p for p in self.prev)]
            y = net([max(-20., min(20., o)) for o in obs])
            self.tgt = [net.q0[i] + net.scale[i]*max(-10., min(10., y[i])) for i in range(NACT)]
        self.k += 1
        out = self.tgt if upper is None else self.tgt[:12] + list(upper)
        out = [max(self.lo[i] - .1, min(self.hi[i] + .1, out[i])) for i in range(NACT)]
        if self.k % DEC == 0:   # what was actually applied is what the next decision sees
            self.prev = [(out[i] - net.q0[i]) / net.scale[i] for i in range(NACT)]
        return out


class GetUp:
    """Owns the body from the fall predicate until a stable stand. One rung, no height gap."""
    STABLE = 100   # consecutive good ticks before handing over
    SPELL = 1250   # ticks to get off the floor before trying it the other way round
    OFF = .45      # pelvis height that counts as off the floor

    def __init__(self, ctx):
        self.ctx, self.robot = ctx, ctx.robot
        self.run = PolicyRunner('getup_policy', self.robot.q_min, self.robot.q_max)
        self.reset()

    def reset(self, *_):
        self.active, self.good, self.low, self.mirrored = False, 0, 0, False
        self.run.reset()

    def observe(self, state):
        d, b = state['derived'], state['body']
        if not b.get('valid', True):
            self.run.reset()
        if d['down']:
            if not self.active:
                self.run.reset()
                self.low, self.mirrored = 0, False
            self.active, self.good = True, 0
            # A deterministic policy wedged against furniture repeats itself; its mirror image pushes elsewhere.
            self.low = self.low + 1 if d['z'] < self.OFF else 0
            if self.low >= self.SPELL:
                self.low, self.mirrored = 0, not self.mirrored
                self.run.reset()
        elif self.active:
            v, w = b['pelvis_vel'], b['pelvis_angvel']
            calm = d['z'] > .66 and d['upright'] > .92 and math.hypot(v[0], v[1]) < .5 and math.hypot(w[0], w[1]) < 1. and d['min_fn'] > 5.
            self.good = self.good + 1 if calm else 0
            if self.good >= self.STABLE:
                self.active = False
        state['on_feet'] = not self.active

    def propose(self, state):
        if not self.active or not state['body'].get('valid', True):
            return None
        m, net = state['motors'], self.run.net
        q = self.run.step(mirror_state(state) if self.mirrored else state) + [0.] * 14
        if self.mirrored:
            q = mirror(q)
        return {'get_up': {'act': self.robot.act(q, net.kp, net.kd, m['q'], m['dq']), 'expect': {'on_feet': True},
                           'within': 4000, 'want': 1.0, 'role': 'recovery', 'tier': 3}}
