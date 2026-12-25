"""One dict of derived features per tick: balance, heading, fall, range ring.

Contract
  Inputs   The raw state: body (pelvis pose and velocities, foot forces), motors.q, spatial.clearance_8.
  Outputs  derive(state): state["derived"] = z, yaw, upright, pitch, roll, com, com_vel, capture, margin (m the capture point
           lies inside the feet), out, com_fwd, com_left, v_fwd, v_left, fn_l, fn_r, min_fn, sum_fn (N), down, rays ... ; and self.kin, the Kin of this tick in world.
  When     First thing in every tick, from `motor.py`; reset at a new scene and after a telemetry fault.
  Failure  down (is_down): too low, too tilted, or crouching without load on the feet. rays is [] when the ring is missing.
  Used by  every rung reads derived.
  Numbers  FALL_Z, CROUCH_Z (m), UPRIGHT_COS (cosine), 200 N in is_down; ALPHA (share per tick) smooths the centre of mass velocity.
"""
from __future__ import annotations

import math

from core_kin import Kin
from core_math import clamp, mat_vec
from core_tables import DT, POINTS, SOLE

FALL_Z, CROUCH_Z, UPRIGHT_COS = 0.45, 0.55, 0.72


def is_down(z, upright, sum_fn):
    """The one fall predicate every module shares. A crouch carried by the feet is not a fall."""
    return upright < UPRIGHT_COS or z < FALL_Z or (z < CROUCH_Z and sum_fn < 200.0)


def hull_margin(pts, x, y):
    """(signed distance inside, outward nx, outward ny) of a point against a convex hull.

    Works for any number of points: one point or a line has no inside, so the margin is <= 0.
    """
    ps = sorted(set((round(a, 6), round(b, 6)) for a, b in pts))
    if not ps:
        return -1.0, 0.0, 0.0

    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    ring = half(ps) + half(ps[::-1]) if len(ps) > 1 else ps
    inside, best = len(ring) > 2, None
    for a, b in zip(ring, ring[1:] + ring[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        L2 = ex * ex + ey * ey
        if L2 and ex * (y - a[1]) - ey * (x - a[0]) < 0:
            inside = False
        t = clamp(((x - a[0]) * ex + (y - a[1]) * ey) / L2, 0.0, 1.0) if L2 else 0.0
        dx, dy = x - (a[0] + t * ex), y - (a[1] + t * ey)
        d = math.hypot(dx, dy)
        if best is None or d < best[0]:
            L = math.sqrt(L2) or 1.0
            best = (d, dx, dy, ey / L, -ex / L)
    d, dx, dy, nx, ny = best
    if inside:
        return d, nx, ny
    return -d, (dx / d if d > 1e-9 else nx), (dy / d if d > 1e-9 else ny)


def heading(R):
    """Yaw the robot faces, or would face once stood up from where it lies."""
    fx, fy, fz = R[0][0], R[1][0], R[2][0]
    if math.hypot(fx, fy) < 0.5:      # lying: feet point the way it faced (supine), or the head does
        s = -1.0 if fz > 0 else 1.0
        fx, fy = s * R[0][2], s * R[1][2]
    return math.atan2(fy, fx)


class Senses:
    """Folds each raw tick into state['derived']: plain JSON, computed once, shared by every module.

    The `Kin` for the tick stays on `self.kin`, outside the state, so the state remains loggable.
    """
    ALPHA = 0.12

    def __init__(self):
        self.kin = None
        self.reset()

    def reset(self, reason="episode"):
        self._off = None
        self._voff = (0.0, 0.0)

    def derive(self, state):
        b, q = state["body"], state["motors"]["q"]
        pos, v = b["pelvis_pos"], b["pelvis_vel"]
        k = self.kin = Kin(q, b["pelvis_quat"], pos)
        R = k.R[0]
        com = k.com()
        w = mat_vec(R, b["pelvis_angvel"])
        off = (com[0] - pos[0], com[1] - pos[1])
        if self._off is not None:
            a = self.ALPHA
            self._voff = tuple((1 - a) * o + a * (n - p) / DT
                               for o, n, p in zip(self._voff, off, self._off))
        self._off = off
        cv = (v[0] + self._voff[0], v[1] + self._voff[1])
        fn = b.get("foot_fn") or (0.0, 0.0)
        pts, mid = [], [0.0, 0.0]
        for side, f in (("l_foot", fn[0]), ("r_foot", fn[1])):
            _, p = k.link(POINTS[side][0])
            c = k.point(side, (0.035, 0.0, -0.035))
            mid[0] += 0.5 * c[0]
            mid[1] += 0.5 * c[1]
            if f > 15.0 or p[2] < 0.05:
                pts += [k.point(side, (sx, sy, -0.035))[:2] for sx, sy in SOLE]
        omega = math.sqrt(9.81 / clamp(com[2], 0.35, 1.2))
        xi = (com[0] + cv[0] / omega, com[1] + cv[1] / omega)
        margin, nx, ny = hull_margin(pts, *xi)
        yaw = heading(R)
        c, s = math.cos(yaw), math.sin(yaw)
        fwd = lambda x, y: (c * x + s * y, c * y - s * x)
        rel, vel = fwd(com[0] - mid[0], com[1] - mid[1]), fwd(*cv)
        up = R[2][2]
        sp = state.get("spatial") or {}
        rays = sp.get("clearance_8") or []
        state["derived"] = d = {
            "z": pos[2], "yaw": yaw, "upright": up,
            "pitch": math.asin(clamp(-R[2][0], -1.0, 1.0)), "roll": math.asin(clamp(R[2][1], -1.0, 1.0)),
            "w_world": w, "com": com, "com_vel": cv, "capture": xi, "margin": margin, "out": (nx, ny),
            "feet_mid": tuple(mid), "com_fwd": rel[0], "com_left": rel[1], "v_fwd": vel[0], "v_left": vel[1],
            "fn_l": fn[0], "fn_r": fn[1], "min_fn": min(fn), "sum_fn": fn[0] + fn[1],
            "down": is_down(pos[2], up, fn[0] + fn[1]),
            "rays": list(rays) if len(rays) == 8 else [], "spatial_valid": len(rays) == 8,
        }
        return d


def ring_clear(rays, ux, uy, cap=3.0):
    """Clear distance along a world direction from the 8-ray ring; None when the ring is missing."""
    if len(rays) != 8:
        return None
    best = cap
    for i, r in enumerate(rays):
        dot = math.cos(i * math.pi / 4) * ux + math.sin(i * math.pi / 4) * uy
        if dot > 0.70:
            best = min(best, r / dot)
    return best
