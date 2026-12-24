"""The body's own model of a ball in flight: gravity, drag, spin, table bounce. Fits noisy sightings, foresees, and aims.

It is written separately from the simulator (point ball, instant bounce), so it is slightly wrong, as any body's is.
"""
import numpy as np
from numba import njit

from rig import AIR, BALLS, TABLE

GRAV = np.array([0, 0, -9.81])


def cross(a, b):                            # np.cross spends most of its time on bookkeeping
    a, b = np.asarray(a), np.asarray(b)
    return np.stack([a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1], a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2],
                     a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]], -1)


@njit(cache=True)
def fly(S, n, dt, drag, mag, r, k, e, mu, hold, blend, top):
    """The flight in plain loops: midpoint steps, and a bounce with grip where the ball meets the table."""
    out = np.empty((n + 1, S.shape[0], 9))
    out[0] = S
    stick = 1 / (1 + 1 / k)
    for j in range(S.shape[0]):
        px, py, pz, vx, vy, vz, wx, wy, wz = S[j]
        for i in range(n):
            s = drag * np.sqrt(vx * vx + vy * vy + vz * vz)
            mx = vx + .5 * dt * (-s * vx + mag * (wy * vz - wz * vy))
            my = vy + .5 * dt * (-s * vy + mag * (wz * vx - wx * vz))
            mz = vz + .5 * dt * (-s * vz + mag * (wx * vy - wy * vx) - 9.81)
            s = drag * np.sqrt(mx * mx + my * my + mz * mz)
            vx += dt * (-s * mx + mag * (wy * mz - wz * my))
            vy += dt * (-s * my + mag * (wz * mx - wx * mz))
            vz += dt * (-s * mz + mag * (wx * my - wy * mx) - 9.81)
            old = pz
            px += dt * mx; py += dt * my; pz += dt * mz
            if pz < top and vz < 0 and old >= top - .03 and -.01 < px < 2.75 and abs(py) < .775:
                f = min(dt, (top - pz) / max(1e-6, -vz))         # time since the surface
                tx, ty = vx - r * wy, vy + r * wx                # sliding speed of the contact point
                slide = max(1e-9, mu * (1 + e) * -vz / max(1e-9, np.sqrt(tx * tx + ty * ty)))
                g = (stick ** -blend + slide ** -blend) ** (-1 / blend)
                ux, uy, uz = vx - g * tx, vy - g * ty, -e * vz
                px += f * (ux - vx); py += f * (uy - vy); pz += f * (uz - vz) - hold * uz
                wx += -g * ty / (k * r); wy += g * tx / (k * r)
                vx, vy, vz = ux, uy, uz
            o = out[i + 1, j]
            o[0], o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8] = px, py, pz, vx, vy, vz, wx, wy, wz
    return out


class Flight:
    def __init__(self, kind="pong", e_table=.907, mu_table=.248, hold=.004, dt=.004, table=True, blend=30.0):
        self.blend = blend
        mass, self.r, self.k, cd, cm = BALLS[kind]
        self.drag, self.mag = .5 * AIR * cd * np.pi * self.r ** 2 / mass, cm * AIR * 4 / 3 * np.pi * self.r ** 3 / mass
        self.e, self.mu, self.hold, self.dt, self.table = e_table, mu_table, hold, dt, table

    def bounce(self, v, w, e, mu, n=np.array([0, 0, 1.])):
        """Impulse of a rough wall with normal n on a spinning ball (rows)."""
        vn = (v * n).sum(-1, keepdims=True)
        vt = v - vn * n + cross(w, -self.r * n)
        s = np.linalg.norm(vt, axis=-1, keepdims=True)
        stick = 1 / (1 + 1 / self.k)
        slide = np.maximum(mu * (1 + e) * np.abs(vn) / np.maximum(s, 1e-9), 1e-9)
        dv = -(stick ** -self.blend + slide ** -self.blend) ** (-1 / self.blend) * vt      # slides or grips, whichever is less
        return v - (1 + e) * vn * n + dv, w + cross(-self.r * n, dv) / (self.k * self.r ** 2)

    def run(self, S, T, dt=None):
        """S: rows of (position, velocity, spin). Returns times and states [step, row, 9] up to T, through table bounces."""
        dt = dt or self.dt
        n = max(1, int(np.ceil(T / dt - 1e-9)))
        return np.arange(n + 1) * dt, fly(np.asarray(S, float), n, dt, self.drag, self.mag, self.r, self.k, self.e, self.mu, self.hold, self.blend,
                                          TABLE["z"] + self.r if self.table else -1e9)

    def landing(self, S, z=None, T=1.6):
        """First crossing of height z going down: (time, x, y) per row, nan if none."""
        z = TABLE["z"] + self.r if z is None else z
        keep, self.table = self.table, False
        t, o = self.run(S, T, .008)
        self.table = keep
        down = (o[:-1, :, 2] >= z) & (o[1:, :, 2] < z)
        i = down.argmax(0); j = np.arange(S.shape[0])
        a, b = o[i, j], o[i + 1, j]
        f = (a[:, 2] - z) / np.maximum(1e-9, a[:, 2] - b[:, 2])
        res = np.c_[t[i] + f * (t[1] - t[0]), a[:, 0] + f * (b[:, 0] - a[:, 0]), a[:, 1] + f * (b[:, 1] - a[:, 1])]
        res[~down.any(0)] = np.nan
        return res, o


class Tracker:
    """Least squares over every sighting of this ball: start position, start velocity and spin, through the bounce."""

    def __init__(self, flight, spin_sd=15.0, noise=.003):
        self.f, self.spin_sd, self.noise = flight, spin_sd, noise
        self.reset()

    def reset(self):
        self.T, self.P, self.S = [], [], None

    def add(self, seen):
        if seen is None or (self.T and seen[0] <= self.T[-1]):
            return False
        self.T.append(seen[0]); self.P.append(seen[1])
        return True

    def fit(self, iters=2):
        if len(self.T) < 6:
            return None
        t, P = np.array(self.T) - self.T[0], np.array(self.P)
        if self.S is None:
            A = np.c_[np.ones(len(t)), t]
            c = np.linalg.lstsq(A, P - .5 * GRAV * t[:, None] ** 2, rcond=None)[0]
            self.S = np.r_[c[0], c[1], 0, 0, 0]
            iters = 4
        eps = np.r_[[1e-3] * 3, [1e-2] * 3, [1.] * 3]
        for _ in range(iters):
            S = np.vstack([self.S, self.S + np.diag(eps)])
            ts, o = self.f.run(S, t[-1] + 1e-6)
            i = np.minimum((t / self.f.dt).astype(int), len(ts) - 2); u = ((t - ts[i]) / self.f.dt)[:, None, None]
            X = o[i, :, :3] * (1 - u) + o[i + 1, :, :3] * u              # sightings x 10 x 3
            r = ((P - X[:, 0]) / self.noise).ravel()
            J = ((X[:, 1:] - X[:, :1]) / eps[None, :, None] / self.noise).transpose(0, 2, 1).reshape(-1, 9)
            w = 1 / np.maximum(1, np.abs(r) / 4)                         # a sighting mid-bounce counts less
            H = J.T @ (w[:, None] * J) + np.diag(np.r_[[1e-4] * 6, [1 / self.spin_sd ** 2] * 3])
            g = J.T @ (w * r) - np.r_[[0] * 6, self.S[6:] / self.spin_sd ** 2]
            self.S = self.S + np.linalg.solve(H, g)
        return self.S

    def ahead(self, T):
        """Predicted states every dt from the first sighting on: absolute times, [step, 9]."""
        t, o = self.f.run(self.S[None], T - self.T[0])
        return self.T[0] + t, o[:, 0]


def shot(flight, p, v_in, w_in, target, clear=.10, t_range=(.35, .75)):
    """The slowest-racket velocity that carries the ball from p to the target over the net."""
    best = None
    x, y = target
    z = TABLE["z"] + flight.r
    for T in np.arange(t_range[0], t_range[1] + 1e-6, .05):
        v = np.array([(x - p[0]) / T, (y - p[1]) / T, (z - p[2]) / T + 4.905 * T])
        for _ in range(4):                                               # correct for drag
            res, o = flight.landing(np.r_[p, v, 0, 0, 0][None], T=T + .3)
            if np.isnan(res[0, 0]): v[2] += .3; continue
            v = v + np.array([(x - res[0, 1]) / T, (y - res[0, 2]) / T, 4.905 * (T - res[0, 0])])
        tr = o[:, 0]; k = np.argmax(tr[:, 0] > TABLE["net_x"])
        over = tr[k, 2] - TABLE["z"] - TABLE["net_z"] - flight.r
        if over < clear:
            continue
        cost = np.linalg.norm(v - v_in)
        if best is None or cost < best[0]:
            best = (cost, v, T, over)
    return best


def racket_for(flight, v_in, w_in, v_out, e=.77, mu=.9):
    """Blade normal (towards the outgoing ball) and speed along it that turn v_in, w_in into v_out."""
    d = v_out - v_in
    n = d / np.linalg.norm(d)
    s = (v_out @ n + e * (v_in @ n)) / (1 + e)
    x = np.r_[n * 1.0, s]
    def out(x):
        n = x[:3] / np.linalg.norm(x[:3]); vr = x[3] * n
        v, w = flight.bounce((v_in - vr)[None], w_in[None], e, mu, n)
        return v[0] + vr
    for _ in range(6):
        r = np.r_[v_out - out(x), 1 - np.linalg.norm(x[:3])]
        if np.linalg.norm(r) < 1e-4: break
        J = np.array([np.r_[(out(x + h) - out(x)) / 1e-4, (np.linalg.norm(x[:3] + h[:3]) - np.linalg.norm(x[:3])) / 1e-4] for h in np.eye(4) * 1e-4]).T
        x = x + np.linalg.solve(J, r)
    n = x[:3] / np.linalg.norm(x[:3])
    return n, x[3]
