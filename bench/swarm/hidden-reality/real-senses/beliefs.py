"""What the learner believes about reality: 20 numbers it can set in its own simulator, and how sure it is of each.

The first belief is the same one that domain randomisation practises on, and it is generous: it is drawn from the very
distribution that the hidden realities take these 20 numbers from. The quirks are in neither.
"""
import numpy as np

from sim import World

LEGS = 12
NAMES = [f"leg motor {i}" for i in range(LEGS)] + ["other motors", "delay", "payload", "moment x", "moment y", "grip", "stick", "damping"]
LOW = np.array([.12] * LEGS + [.25, 0, -1, -1, -1, .2, 0, 0])
HIGH = np.array([1.15] * LEGS + [1.1, 16, 12, 1, 1, 1.3, 8, 5])


def guess(r):
    """One world of the kind reality might be."""
    s = np.full(LEGS + 1, r.uniform(.65, .95))
    for j in r.choice(LEGS, 2, replace=False):
        s[j] *= r.uniform(.45, .8)
    load = r.uniform(0, 8)
    return np.r_[s, r.uniform(2, 10), load, load * r.uniform(-.1, .1), load * r.uniform(-.08, .08), r.uniform(.35, 1), r.uniform(0, 4), r.uniform(0, 2)]


_many = np.array([guess(np.random.default_rng(i)) for i in range(4000)])
MEAN, SD = _many.mean(0), _many.std(0)


def world(k):
    k = np.clip(k, LOW, HIGH)
    load = k[14]
    arm = max(abs(load), .5)
    return World(strength=[*k[:12], *[k[12]] * 17], delay=k[13], payload=load, pay_x=k[15] / arm, pay_y=k[16] / arm, grip=k[17], stick=k[18],
                 damping=k[19])
