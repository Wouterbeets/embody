"""The feeds, drawn before any tuning. Table tennis: from 2.9 m away over the net, one bounce on the robot's half."""
import numpy as np

from flight import Flight
from rig import TABLE


def serve(rng, flight=Flight()):
    """Ball state at launch and the target for the return. The ball passes the robot's end (x = -0.2) within 0.55 m of
    the middle and between 0.88 and 1.25 m high; spin is random (15 rad/s sd per axis) and never told to the robot."""
    while True:
        p = np.array([rng.uniform(2.75, 3.0), rng.uniform(-.4, .4), rng.uniform(.95, 1.2)])
        b = np.array([rng.uniform(.35, .95), 0, TABLE["z"] + .02])
        T, ye = rng.uniform(.45, .65), rng.uniform(-.55, .55)
        b[1] = p[1] + (ye - p[1]) * (p[0] - b[0]) / (p[0] + .2)
        if abs(b[1]) > .72:
            continue
        w = rng.normal(0, 15, 3)
        v = (b - p) / T + [0, 0, 4.905 * T]
        for _ in range(4):
            res, _ = flight.landing(np.r_[p, v, w][None], T=1.2)
            v = v + np.array([(b[0] - res[0, 1]) / T, (b[1] - res[0, 2]) / T, 4.905 * (T - res[0, 0])])
        t, o = flight.run(np.r_[p, v, w][None], 1.6); o = o[:, 0]
        k = np.argmax(o[:, 0] < TABLE["net_x"])
        if o[k, 2] < TABLE["z"] + TABLE["net_z"] + .05:
            continue
        k = np.argmax(o[:, 0] < -.2)
        bounces = ((o[1:k + 1, 5] > 0) & (o[:k, 5] < 0)).sum()
        if k and bounces == 1 and .88 < o[k, 2] < 1.25 and abs(o[k, 1]) < .55:
            return p, v, w, np.array([rng.uniform(1.8, 2.5), rng.uniform(-.5, .5)])
