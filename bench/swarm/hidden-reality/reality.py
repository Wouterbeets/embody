"""The hidden reality. It runs as its own process and answers three requests over a pipe: try this body, how many tries are left, stop.

The learner gets back only what a robot would sense: joint angles and speeds, attitude, turn rate, body speed and height, foot load,
and its own commands. It never gets the numbers in World, the real score, or an unlimited number of tries.

    Reality(kind, seed, budget)     from the learner's side
    draw(kind, seed)                 what is hidden; only this process and the examiner call it
"""
import pickle
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

QUIRKS = ("lag", "heat", "soft", "backlash", "droop", "slope", "encoder", "late_senses")
# Development only ever sees the first four. The others first appear in the final test.
DEV_QUIRKS = QUIRKS[:4]


def draw(kind, seed):
    """Numbers for World, as a dict: things the learner's simulator has a knob for, plus two that it has none for."""
    r = np.random.default_rng([{"dev": 1, "final": 2}[kind], seed])
    s = np.full(29, r.uniform(.65, .95))
    for j in r.choice(12, 2, replace=False):                    # two leg motors are worse than the rest
        s[j] *= r.uniform(.45, .8)
    w = dict(strength=s.tolist(), delay=r.uniform(2, 10), payload=r.uniform(0, 8), pay_x=r.uniform(-.1, .1), pay_y=r.uniform(-.08, .08),
             grip=r.uniform(.35, 1), stick=r.uniform(0, 4), damping=r.uniform(0, 2))
    if kind == "final":                                         # one quirk from development, one it has never met
        quirks = [str(r.choice(DEV_QUIRKS)), str(r.choice(QUIRKS[4:]))]
    else:
        quirks = [str(q) for q in r.choice(DEV_QUIRKS, 2, replace=False)]
    for q in quirks:
        if q == "slope":
            a, g = r.uniform(0, 2 * np.pi), r.uniform(.03, .06)
            w.update(slope_x=g * np.cos(a), slope_y=g * np.sin(a))
        elif q == "encoder":
            w["encoder"] = (r.uniform(.02, .05, 29) * r.choice((-1, 1), 29)).tolist()
        else:
            w[q] = r.uniform(*dict(lag=(.005, .012), heat=(.5, 2), soft=(.02, .05), backlash=(.01, .03), droop=(1.5, 4), late_senses=(2, 6))[q])
    return dict(w, quirks=quirks)


def world(kind, seed):
    from sim import World
    w = draw(kind, seed)
    w.pop("quirks")
    return World(**w)


def _send(f, x):
    b = pickle.dumps(x, 5)
    f.write(struct.pack("<Q", len(b)) + b)
    f.flush()


def _recv(f):
    h = f.read(8)
    if len(h) < 8:
        raise EOFError("reality has stopped")
    return pickle.loads(f.read(struct.unpack("<Q", h)[0]))


class Reality:
    def __init__(self, kind, seed, budget):
        self.p = subprocess.Popen([sys.executable, __file__, kind, str(seed), str(budget)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.used, self.falls = 0, []            # falls: which tries ended on the floor

    def tries(self, nets):
        """Spend one real try per body. Returns [(log, fell)]."""
        _send(self.p.stdin, [(n.w, n.meta) for n in nets])
        out = _recv(self.p.stdout)
        if out == "spent":
            raise RuntimeError("no real tries left")
        self.falls += [self.used + i + 1 for i, (_, fell) in enumerate(out) if fell]
        self.used += len(nets)
        return out

    def close(self):
        self.p.stdin.close()
        self.p.wait()


def serve(kind, seed, budget):
    from sim import Net, Pool, make_trial
    w, pool, used, base = world(kind, seed), Pool(1), 0, Net()
    out = sys.stdout.buffer
    while True:
        try:
            asked = _recv(sys.stdin.buffer)
        except EOFError:
            return
        if used + len(asked) > budget:
            _send(out, "spent")
            continue
        reply = []
        for weights, meta in asked:
            n = base.changed(np.zeros(29), np.ones(29), np.ones(29), np.ones(29))
            n.w, n.meta = weights, meta
            r, log = pool.trial(n.struct(), w, make_trial(f"real:{kind}:{seed}:{used}"), log=True)
            used += 1
            reply.append((log, bool(r.fell)))
        _send(out, reply)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    serve(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
