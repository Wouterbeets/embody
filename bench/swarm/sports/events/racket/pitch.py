"""The pitches, drawn before any tuning. A throw from 9 m away over a point the batter may stand beside."""
import numpy as np

from flight import Flight

PLATE = np.array([0.0, 0.0, .90])           # the middle of the zone, on the line x = 0
FAIR = np.radians(45)


def pitch(rng, flight=Flight("base", table=False)):
    """State at release. The ball crosses x = 0 within 12 cm of the middle of the zone, sideways and in height."""
    p = np.array([9.0, rng.uniform(-.3, .3), rng.uniform(1.4, 1.8)])
    to = PLATE + [0, rng.uniform(-.12, .12), rng.uniform(-.12, .12)]
    speed, w = rng.uniform(10, 13), rng.normal(0, 20, 3)
    v = (to - p) / np.linalg.norm(to - p) * speed
    for _ in range(8):
        t, o = flight.run(np.r_[p, v, w][None], 1.5, .002); o = o[:, 0]
        k = np.argmax(o[:, 0] < 0); at = o[k - 1, :3] + (o[k, :3] - o[k - 1, :3]) * o[k - 1, 0] / (o[k - 1, 0] - o[k, 0])
        v = v + np.array([0, *(to - at)[1:]]) / t[k]
    return p, v, w
