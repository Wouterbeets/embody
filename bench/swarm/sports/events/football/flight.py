"""Where a struck ball goes: air drag in flight, bounces, rolling, and the launch that hits a point on the goal plane."""
import math

import numpy as np

from pitch import BALL_M, BALL_R, DRAG, SPOT

G, C = 9.81, DRAG / BALL_M


MU, BOUNCE, ROLL = 0.6, 0.6, 1.0          # turf: sliding friction, share of vertical speed kept, rolling deceleration (m/s^2); fitted to pitch.py


def cross(p, v, x, h=0.005, until=4.0):
    """(y, z, time) where balls at p with velocity v (both k x 3), struck without spin, reach the plane x: flight with drag, bounces
    that turn speed into spin, sliding, rolling. Balls that never arrive get nan."""
    p, v = np.array(p, float), np.array(v, float)
    out, live, spin = np.full((len(p), 3), np.nan), np.ones(len(p), bool), np.zeros(len(p))
    for n in range(int(until / h)):
        flat = np.hypot(v[:, 0], v[:, 1])
        down = (p[:, 2] <= BALL_R + 1e-3) & (v[:, 2] <= 0.3)
        slip = flat - spin                                             # spin: surface speed of the top spin, m/s
        rub = np.where(down & (slip > 0.05), np.minimum(MU * G * h, 0.4 * slip), 0)
        lose = rub + np.where(down & (slip <= 0.05), ROLL * h, 0)
        spin = np.where(down & (slip <= 0.05), np.minimum(spin, flat), spin + 1.5 * rub)
        drag = 1 - h * C * np.linalg.norm(v, axis=1)
        v[:, :2] *= (drag * np.maximum(0, 1 - lose / np.maximum(flat, 1e-6)))[:, None]
        rise = v[:, 2].copy()
        v[:, 2] = np.where(down, 0, v[:, 2] * drag - h * G)
        q = p + h * v
        q[:, 2] = np.where(down, BALL_R, p[:, 2] + h * (rise + v[:, 2]) / 2)
        hit = live & (q[:, 0] >= x) & (p[:, 0] < x)
        if hit.any():
            f = (x - p[hit, 0]) / (q[hit, 0] - p[hit, 0])
            at = p[hit] + f[:, None] * (q[hit] - p[hit])
            out[hit] = np.c_[at[:, 1], at[:, 2], (n + f) * h]
            live &= ~hit
        land = (q[:, 2] < BALL_R) & (v[:, 2] < 0)
        if land.any():
            flat = np.hypot(v[:, 0], v[:, 1])
            rub = np.where(land, np.minimum(MU * (1 + BOUNCE) * -v[:, 2], 0.4 * np.maximum(flat - spin, 0)), 0)
            v[:, :2] *= (1 - rub / np.maximum(flat, 1e-6))[:, None]
            spin += 1.5 * rub
            q[:, 2] = np.where(land, BALL_R, q[:, 2])
            v[:, 2] = np.where(land, np.where(v[:, 2] < -0.6, -BOUNCE * v[:, 2], 0), v[:, 2])
        p = q
        if not live.any():
            break
    return out


def _height(speed, el, far, h=0.02):
    """Height of the ball's centre after `far` metres of flight (midpoint steps, plain floats: called per reset)."""
    vx, vz, x, z = speed * math.cos(el), speed * math.sin(el), 0.0, BALL_R
    while vx > 0.5:
        s = C * math.hypot(vx, vz)
        mx, mz = vx - 0.5 * h * s * vx, vz - 0.5 * h * (s * vz + G)
        s = C * math.hypot(mx, mz)
        if x + h * mx >= far:
            return z + (far - x) / mx * mz
        x, z, vx, vz = x + h * mx, z + h * mz, vx - h * s * mx, vz - h * (s * mz + G)
        if z < -3:
            break
    return -3.0


def aim(y, z, speed, x=SPOT):
    """Launch velocity from the spot at the given speed that crosses the goal plane at (y, z): along the ground for low targets,
    otherwise the flatter of the two arcs, or the best the speed can do."""
    az, far = math.atan2(y, x), math.hypot(x, y)
    if z <= BALL_R + 0.05:
        el = 0.0
    else:
        top = max(np.linspace(0.1, 0.8, 15), key=lambda e: _height(speed, e, far))
        lo, hi = 0.0, float(top)
        for _ in range(12):
            el = (lo + hi) / 2
            lo, hi = (el, hi) if _height(speed, el, far) < z else (lo, el)
    return np.array([speed * math.cos(el) * math.cos(az), speed * math.cos(el) * math.sin(az), speed * math.sin(el)])


def carry(v, limit=80.0):
    """Metres to the first landing for launches v (k x 3) from the ground."""
    vh, vz = np.hypot(v[:, 0], v[:, 1]), v[:, 2].copy()
    vh, x, z, done, h = vh.copy(), np.zeros(len(v)), np.zeros(len(v)), v[:, 2] <= 0, 0.01
    for _ in range(600):
        s = np.hypot(vh, vz)
        vh, vz = vh - h * C * s * vh, vz - h * (C * s * vz + G)
        z = z + h * vz
        x = np.where(done, x, x + h * vh)
        done |= z <= 0
        if done.all():
            break
    return np.minimum(x, limit)
