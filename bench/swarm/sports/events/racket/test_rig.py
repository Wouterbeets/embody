"""python test_rig.py : the bounces are as written in the README, nothing passes through the racket or bat, the body's flight model holds."""
import numpy as np

from flight import Flight
from rig import BOUNCE, DT, Rig
from serve import serve


def shoot(r, name, speed, side=0.0, slip=0.0):
    """Fire the ball square at a solid from 3 cm away, off centre by `side` metres. Returns (speed ratio, came out on the same side)."""
    m, d = r.m, r.d
    r.reset(x=-3); r.air = False
    m.opt.gravity[:] = 0
    g = m.geom(name).id
    R, size = d.geom_xmat[g].reshape(3, 3), m.geom_size[g]
    n, reach, along = {"racket": (R[:, 2], size[1], R[:, 0]), "bat": (R[:, 0], size[0], R[:, 2])}.get(name, (np.array([0, 0, 1.]), size[2] if name == "table" else 0, np.array([1., 0, 0])))
    if name == "table":                     # clear of the net
        side = .6
    rad = m.geom_size[r.ball_g, 0]
    at = d.geom_xpos[g] + side * along if name != "floor" else np.array([5., 0, 0])
    r.throw(at + n * (reach + rad + .03), -n * speed + slip * along)
    seen = set()
    for _ in range(int(.05 / DT / 4 + .1 / speed / DT / 4)):
        seen |= {h[0] for h in r.tick()}
    out = float((r.ball - at) @ n)
    m.opt.gravity[:] = [0, 0, -9.81]
    return float(r.ball_v @ n) / speed, out > 0, seen


def main():
    pong, base = Rig(), Rig("bat", "base")
    want = {"table": (.86, .95), "racket": (.70, .82), "floor": (.4, .8), "bat": (.1, .6)}
    for r, names in ((pong, ("table", "racket", "floor")), (base, ("bat", "floor"))):
        for name in names:
            e = [shoot(r, name, v)[0] for v in (3, 6, 10)]
            print(f"{r.kind} on {name}: gives back {np.round(e, 3)}")
            assert all(want[name][0] < x < want[name][1] for x in e)
    for r, name, reach in ((pong, "racket", .07), (base, "bat", .12)):
        n = 0
        for v in (5, 10, 20, 30):
            for side in np.linspace(-reach, reach, 7):
                _, back, seen = shoot(r, name, v, side)
                assert name in seen and back, (name, v, side)
                n += 1
        print(f"{name}: {n} shots up to 30 m/s, none passed through")
    rng, f, miss = np.random.default_rng(7), Flight(), []
    for _ in range(20):
        p, v, w, _ = serve(rng)
        pong.reset(x=-3); pong.air = True; pong.throw(p, v, w)
        while pong.ball[0] > -.2 and pong.t < 1.5:
            pong.tick()
        t, o = f.run(np.r_[p, v, w][None], pong.t)
        miss.append(np.linalg.norm(o[-1, 0, :3] - pong.ball))
    print(f"body's flight model against the simulator after the bounce, 20 serves: median {np.median(miss) * 1e3:.0f} mm, worst {max(miss) * 1e3:.0f} mm")
    assert np.median(miss) < .02


if __name__ == "__main__":
    main()
