"""Hands that feel: a parallel-jaw view of the Dex3-1, touch, sight from the wrist, and a grasp-and-lift skill on top of arms.py.

    h = Hand(arms, "r")
    h.grasp(Thing.of("cube", pos, yaw), worktop=0.92)      # pos may be 2 cm wrong, worktop 1 cm
    each tick:  h.tick(state); cmd = arms.tick(state)      # h.status: "busy", "held", "failed";  h.log tells the story

Senses are used when they are there. Without `senses.tactile` contact is guessed from the finger joints and their torque, without
`senses.wrist_*` the given place is trusted and the jaws open wide. Both paths are the same skill, so each sense can be priced.
"""
from __future__ import annotations

import math
import struct
from collections import deque

import numpy as np

from arms import ARM, DT, HAND, SIGN, Arms, yaw_mat, rot_log

# ------------------------------------------------------------------ the hand as a gripper
# Planar geometry of the right hand in the wrist-yaw link: x along the fingers, y out of the palm.
FINGER, THUMB = np.array((0.1192, -0.0046)), np.array((0.0645, 0.0163))     # first curling joints
L1, PAD, SKIN = 0.0458, 0.033, 0.0095        # first phalanx; pad centre along the last one; pad surface off its axis
TILT = 0.36                                  # pitching the hand down by this puts both fingertips and the thumb tip on one level
REACH = 0.0525                               # last phalanx, joint to tip
WIDEST = 0.112


def jaw(width, tilt=0.0, curl=0.0, side="r"):
    """Seven joint angles that hold the pads `width` apart with the last phalanges upright (hand pitched down by tilt) or
    leaning in by curl. Thumb first, then middle, then index."""
    c, s = math.cos(tilt), math.sin(tilt)
    base_f, base_t = FINGER @ (c, -s), THUMB @ (c, -s)
    rest = base_f - base_t - 2 * SKIN - 2 * PAD * math.sin(curl)
    a = math.asin(min(max((width - rest) / (2 * L1), -0.95), 0.95))         # each first phalanx leans out by a
    f0 = math.pi / 2 - tilt - a
    f1 = a + curl
    t1, t2 = -(tilt - a), -(a + curl)
    f0, f1 = min(max(f0, 0.0), 1.55), min(max(f1, 0.0), 1.72)
    t1, t2 = min(max(t1, -1.02), 0.70), min(max(t2, -1.72), 0.0)
    q = np.array((0.0, t1, t2, f0, f1, f0, f1))
    return q if side == "r" else q * (1, -1, -1, -1, -1, -1, -1)


def drop(wide, narrow, tilt=0.0):
    """How much further down the fingertips reach when the jaws close from one width to another: they swing on an arc."""
    c, s = math.cos(tilt), math.sin(tilt)
    rest = FINGER @ (c, -s) - THUMB @ (c, -s) - 2 * SKIN
    up = lambda w: math.sqrt(max(1 - ((w - rest) / (2 * L1)) ** 2, 0.0))
    return L1 * (up(narrow) - up(wide))


def grip_point(tilt=0.0):
    """Middle between the pads in the wrist-yaw link (right hand) when they are upright and about 4 cm apart."""
    c, s = math.cos(tilt), math.sin(tilt)
    ahead = 0.5 * (FINGER @ (c, -s) + THUMB @ (c, -s))
    down = 0.5 * (FINGER @ (s, c) + THUMB @ (s, c)) + L1 + PAD
    x, y = ahead * c + down * s, -ahead * s + down * c
    return np.array((x, y, 0.0))


def top_down(yaw, side="r", tilt=TILT):
    """Hand rotation for a grip from above: palm down, jaws closing along the heading `yaw`, pitched down by tilt."""
    c, s = math.cos(tilt), math.sin(tilt)
    x, y = np.array((c, 0.0, -s)), np.array((-s, 0.0, -c)) * SIGN[side]
    return yaw_mat(yaw) @ np.stack((x, y, np.cross(x, y)), 1)


# ------------------------------------------------------------------ what is known of a thing
SHAPES = {   # rough geometry from the thing's name: [(kind, half sizes, place)], half height
    "cube": ([("box", (0.025, 0.025, 0.025), (0, 0, 0))], 0.025),
    "can": ([("cyl", (0.033, 0.058), (0, 0, 0))], 0.058),
    "bar": ([("box", (0.0075, 0.08, 0.0075), (0, 0, 0))], 0.0075),
    "sponge": ([("box", (0.035, 0.050, 0.016), (0, 0, 0))], 0.016),
    "mug": ([("cyl", (0.040, 0.0475), (0, 0, 0)), ("box", (0.006, 0.006, 0.035), (0, -0.071, 0)),
             ("box", (0.006, 0.015, 0.006), (0, -0.052, 0.029)), ("box", (0.006, 0.015, 0.006), (0, -0.052, -0.029))], 0.0475),
}


class Thing:
    """A thing on a worktop. Its x axis is the one the jaws close along; pos is the middle of its foot print."""

    def __init__(self, kind, parts, half, pos, yaw=0.0):
        self.kind, self.parts, self.half, self.xy, self.yaw = kind, parts, half, np.array(pos[:2], float), float(yaw)
        self.width = 2 * parts[-1 if kind == "mug" else 0][1][0]
        self.grip = {"can": "side", "mug": "handle"}.get(kind, "top")
        self.round = kind == "can"

    @classmethod
    def of(cls, kind, pos, yaw=0.0):
        return cls(kind, *SHAPES[kind], pos, yaw)

    def distance(self, P, x, y, yaw, base):
        """Signed distance of world points to the thing's surface, were it standing at (x, y, yaw) on a worktop of height base."""
        c, s = math.cos(yaw), math.sin(yaw)
        dx, dy = P[:, 0] - x, P[:, 1] - y
        q = np.stack((c * dx + s * dy, -s * dx + c * dy, P[:, 2] - base - self.half), 1)
        best = None
        for kind, size, at in self.parts:
            r = q - at
            if kind == "box":
                e = np.abs(r) - size
            else:
                e = np.stack((np.hypot(r[:, 0], r[:, 1]) - size[0], np.abs(r[:, 2]) - size[1]), 1)
            d = np.sqrt((np.maximum(e, 0) ** 2).sum(1)) + np.minimum(e.max(1), 0)
            best = d if best is None else np.minimum(best, d)
        return best


def stance(thing, front, side="r"):
    """Where the pelvis should stand, (x, y), facing +x, to grasp a thing whose worktop begins at x = front. Nearer than 40 cm the upper
    arm ends up on the worktop's edge, closer than 25 cm to the edge there is no room for the arms, and the hand works
    best 4 to 20 cm out from the middle."""
    s = SIGN[side]
    grip = thing.xy + (yaw_mat(thing.yaw)[:2, :2] @ np.array((0.0, -0.071)) if thing.grip == "handle" else 0.0)
    out = -s * grip[1]                       # how far out the grip is from the middle of a robot standing at y = 0
    return np.array((min(thing.xy[0] - 0.43, front - 0.25), -s * (out - min(max(out, 0.04), 0.20))))


# ------------------------------------------------------------------ the wrist camera
class WristEye:
    """Depth pictures of one wrist camera, paired with where the hand was when each was taken."""
    HEAD, BUSY, FOVY = "<IIQQIII", 1 << 63, 58.0

    def __init__(self, side):
        s = SIGN[side]
        p, aim = np.array((0.02, 0.02 * s, 0.075)), np.array((0.165, 0.03 * s, 0.0))
        z = (p - aim) / np.linalg.norm(p - aim)
        x = np.cross((0.0, 0.0, 1.0), z)
        x /= np.linalg.norm(x)
        self.R, self.p, self.key, self.seq, self.rays, self.s = np.stack((x, np.cross(z, x), z), 1), p, "wrist_" + side, 0, None, s

    def cloud(self, senses, past):
        """World points (and the same points in the hand) of a new picture, or None."""
        note = senses.get(self.key)
        if not note or note["seq"] == self.seq or note["tick"] not in past:
            return None
        with open(note["path"], "rb") as f:
            raw = f.read()
        _, _, seq, tick, h, w, n = struct.unpack_from(self.HEAD, raw)
        if seq & self.BUSY or tick != note["tick"]:
            return None
        self.seq = note["seq"]
        depth = np.frombuffer(raw, np.uint16, h * w, 64 + 3 * h * w).reshape(h, w)[::2, ::2]
        if self.rays is None:
            f = 0.5 * h / math.tan(math.radians(self.FOVY) / 2)
            v, u = np.mgrid[0:h:2, 0:w:2]
            self.rays = np.stack(((u + 0.5 - w / 2) / f, (h / 2 - v - 0.5) / f, -np.ones(u.shape)), 2) @ self.R.T
        ok = depth > 0
        in_hand = self.p + self.rays[ok] * (depth[ok] * 1e-4)[:, None]
        O, R = past[tick]
        return O + in_hand @ R.T, in_hand


def settle_on(thing, cloud, base):
    """Where the thing stands, from one picture: -> (x, y, yaw, height of the worktop, points used, rms) or None."""
    P, H = cloud
    near = np.hypot(P[:, 0] - thing.xy[0], P[:, 1] - thing.xy[1])
    P = P[near < 0.17]
    near = near[near < 0.17]
    flat = P[np.abs(P[:, 2] - base) < 0.02, 2]
    if len(flat) > 60:
        n, edge = np.histogram(flat, 20, (base - 0.02, base + 0.02))
        k = int(n.argmax())
        if n[k] > 25:
            base = float(np.median(flat[np.abs(flat - 0.5 * (edge[k] + edge[k + 1])) < 0.003]))
    size = max(np.hypot(*(np.abs(p[2][:2]) + p[1][0])) for p in thing.parts) if thing.kind == "mug" else np.hypot(*thing.parts[0][1][:2])
    on = P[(P[:, 2] > base + 0.006) & (P[:, 2] < base + 2 * thing.half + 0.02) & (near < size + 0.035)]
    if len(on) < 12:
        return None
    on = on[:: max(1, len(on) // 200)]
    best = None
    for turn in ((0.0,) if thing.kind != "cube" else (0.0,)):
        x = np.array((*thing.xy, thing.yaw + turn))
        prior, stiff = x.copy(), np.array((0.02, 0.02, 0.15 if not thing.round else 1e-4))
        for it in range(8):
            r = thing.distance(on, *x, base)
            J = np.stack([(thing.distance(on, *(x + d), base) - r) / 1e-4 for d in 1e-4 * np.eye(3)], 1)
            w = 1.0 / (1.0 + (r / 0.004) ** 2)
            A = (J.T * w) @ J + np.diag((0.03 / stiff) ** 2)
            step = np.linalg.solve(A, -(J.T * w) @ r - (0.03 / stiff) ** 2 * (x - prior))
            x += np.clip(step, -0.015, 0.015)
        rms = float(np.sqrt(np.mean(np.minimum(np.abs(thing.distance(on, *x, base)), 0.02) ** 2)))
        if best is None or rms < best[-1]:
            best = (*x, base, len(on), rms)
    return best if np.hypot(best[0] - thing.xy[0], best[1] - thing.xy[1]) < 0.05 else None


# ------------------------------------------------------------------ touch
class Touch:
    """The 33 cells of one hand, summed to what a grip needs: newtons on the thumb, middle, index and palm."""

    def __init__(self, side):
        self.side, self.tick, self.fresh, self.on = side, -1, False, False
        self.thumb = self.middle = self.index = self.palm = 0.0
        self.cells = np.zeros(33)

    def read(self, senses):
        note = senses.get("tactile")
        self.on = note is not None
        self.fresh = self.on and note["tick"] != self.tick
        if self.fresh:
            self.tick = note["tick"]
            self.cells = c = np.asarray(note[self.side])
            self.thumb, self.middle, self.index, self.palm = c[:7].sum(), c[7:14].sum(), c[14:21].sum(), c[21:].sum()

    fingers = property(lambda self: self.middle + self.index)
    # Cells read low when a contact falls between them, so the side that reads more is nearer the truth. Nothing on one side: no grip.
    grip = property(lambda self: max(self.thumb, self.fingers) if min(self.thumb, self.fingers) > 0.2 else 0.0)


# ------------------------------------------------------------------ the skill
class Hand:
    KP = np.array((25, 25, 25, 8, 20, 8, 20.0))
    KD = np.array((0.6, 0.6, 0.5, 0.25, 0.4, 0.25, 0.4))
    FEEL = 0.4                               # N on a finger that counts as contact
    # What a grip aims for: (N by feel, Nm on each finger joint when nothing tells how hard it presses). Slips raise the first.
    # A mug hangs 7 cm beside its handle: that moment is only held by the friction of two fingers 57 mm apart, which takes all there is.
    EFFORT = {"top": (6.0, 0.45), "flat": (10.0, 0.45), "side": (8.0, 0.6), "handle": (12.0, 0.65)}
    MOST = 0.70                              # Nm: beyond this two fingers push the thumb away (its joints stop at 1.4 Nm)
    TRIES = 4

    def __init__(self, arms: Arms, side="r"):
        self.a, self.side, self.s = arms, side, SIGN[side]
        self.eye, self.touch = WristEye(side), Touch(side)
        self.past, self.order = {}, deque()
        self.ids = HAND[side]
        self.slot = slice(0, 7) if side == "l" else slice(7, 14)
        self.want = jaw(0.05, side=side)
        self.now = self.want.copy()
        self.rate = 3.0
        self.squeeze = None                  # Nm per finger joint while gripping, None: the fingers follow positions
        self.status, self.plan, self.log, self.t = "idle", None, [], 0
        self.slips, self.looking, self.curl = 0, False, 0.0
        self.gauge()

    def gauge(self):
        a = self.a
        a.finger_kp[self.slot], a.finger_kd[self.slot] = self.KP, self.KD

    def wants_eye(self):
        """Whether the skill is looking right now; a bench may skip rendering when it is not."""
        return self.looking

    def say(self, what, **more):
        self.log.append({"t": round(self.t * DT, 2), "what": what, **{k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in more.items()}})

    def grasp(self, thing, worktop, lift=0.14):
        self.thing, self.base, self.lift = thing, worktop, lift
        self.given = (thing.xy.copy(), thing.yaw)
        self.status, self.plan = "busy", self._grasp()

    def tick(self, state):
        """Once per tick, before arms.tick. Sets the arm's goal and the fingers."""
        self.t = state["tick"]
        senses = state.get("senses") or {}
        a = self.a
        if a.meas is None:
            return
        if self.t % 1 == 0:                  # the pose belonging to this tick is what the last solve measured, one or two ticks old
            k = ARM[self.side][-1]
            self.past[self.t] = (a.meas.O[k], a.meas.R[k])
            self.order.append(self.t)
            if len(self.order) > 80:
                self.past.pop(self.order.popleft(), None)
        self.touch.read(senses)
        self.senses = senses
        self.q = np.asarray(state["motors"]["q"], float)[self.ids]
        self.dq = np.asarray(state["motors"]["dq"], float)[self.ids]
        self.tau = np.asarray(state["motors"]["tau"], float)[self.ids]
        if self.plan is not None:
            try:
                next(self.plan)
            except StopIteration:
                self.plan = None
        self._fingers()

    # ---- fingers
    def _fingers(self):
        """Fingers follow their shape, on a leash: the command stays so close to the joint that the torque is bounded."""
        self.now += np.clip(self.want - self.now, -self.rate * DT, self.rate * DT)
        if self.squeeze is None:
            leash = 1.0 / self.KP
            self.now = np.clip(self.now, self.q - leash, self.q + leash)
            tau = np.zeros(7)
        else:                                # gripping: the thumb is a wall, the fingers press with a set torque
            # Torque on the first joint only. The second keeps its angle: under two free torques the pair folds up slowly and the
            # tips walk off whatever they hold.
            self.now[[3, 5]] = np.clip(self.now[[3, 5]], self.q[[3, 5]] - 0.02, self.q[[3, 5]] + 0.02)
            tau = np.zeros(7)
            tau[3:] = self.squeeze * self.s * np.array((1.0, 0.42, 1.0, 0.42))
            tau[1:3] = -self.squeeze * self.s * np.array((1.65, 0.95))
        self.a.fingers[self.slot] = self.now
        self.a.finger_tau[self.slot] = tau

    def shape(self, q, rate=3.0):
        self.want, self.rate, self.squeeze = np.array(q, float), rate, None

    def width(self):
        """How far apart the pads are, from the joints."""
        q = self.q * (1 if self.s > 0 else np.array((1, -1, -1, -1, -1, -1, -1)))
        def pad(base, a1, a2, inner):        # planar chain in the hand
            d1, d2 = np.array((math.cos(a1), math.sin(a1))), np.array((math.cos(a2), math.sin(a2)))
            return base + L1 * d1 + PAD * d2 + SKIN * inner * np.array((-d2[1], d2[0]))
        f = 0.5 * (pad(FINGER, q[3], q[3] + q[4], 1) + pad(FINGER, q[5], q[5] + q[6], 1))
        t = pad(THUMB, math.pi / 2 + q[1], math.pi / 2 + q[1] + q[2], -1)
        return float(np.linalg.norm(f - t)) * (1 if f[0] > t[0] else -1)

    # ---- small waits, all generators
    def _wait(self, seconds):
        for _ in range(int(seconds / DT)):
            yield

    def _arrive(self, seconds=6.0, within=0.004):
        for _ in range(int(seconds / DT)):
            if not self.a.moving(self.side) and np.linalg.norm(self.a.lag(self.side)) < within:
                return True
            yield
        return False

    def _guarded(self, stop, seconds=6.0, ticks=12):
        """Let a move run until stop() has said so for some ticks on end. -> True if it was stopped."""
        n = -60                                              # the start of a move feels like a push
        while self.a.moving(self.side) and seconds > 0:
            n = n + 1 if n < 0 or stop() else 0
            if n >= ticks:
                self.a.halt(self.side)
                return True
            seconds -= DT
            yield
        return False

    def _go(self, pos, R=None, **kw):
        self.a.reach(self.side, pos, R, tool=self.point, **kw)

    # ---- the grasp
    def _frames(self, thing, base):
        """Hand rotation, wanted height of the grip point, jaw settings for a thing."""
        if thing.grip == "top":
            yaw = math.remainder(thing.yaw, math.pi if thing.kind != "cube" else math.pi / 2)
            return top_down(yaw, self.side), TILT
        # turned in far, the forearm comes in low over the worktop and lies on it; the closing jaws turn a light mug the rest of the way
        yaw = 0.35 * self.s if thing.round else self.s * min(self.s * thing.yaw, 0.12)
        return yaw_mat(yaw), 0.0

    def _look(self, base, seconds=0.5, frames=4):
        """Refine place, angle and worktop from a few pictures, if there is a camera."""
        got, self.looking, self.last_cloud = [], True, None
        for _ in range(int(seconds / DT)):
            if self.eye.key not in self.senses:
                return base
            c = self.eye.cloud(self.senses, self.past)
            if c is not None:
                self.last_cloud = c
                fit = settle_on(self.thing, c, base)
                if fit:
                    got.append(fit)
                if len(got) >= frames:
                    break
            yield
        self.looking = False
        if not got:
            c = self.last_cloud
            self.say("saw nothing", points=0 if c is None else len(c[0]), near=0 if c is None else int((np.hypot(*(c[0][:, :2] - self.thing.xy).T) < 0.1).sum()))
            return base
        m = np.median(np.array(got), 0)
        self.say("saw", dx=m[0] - self.thing.xy[0], dy=m[1] - self.thing.xy[1], dyaw=m[2] - self.thing.yaw, base=m[3], n=int(m[4]), rms=m[5])
        self.thing.xy, self.thing.yaw, self.seen = m[:2].copy(), float(m[2]), True
        return float(m[3])

    def _grasp(self):
        a, th = self.a, self.thing
        base, had, self.harder = self.base, False, 1.0
        for n in range(self.TRIES):
            self.seen, self.slips = False, 0
            if n:
                th.xy, th.yaw = self.given[0] + (0.0 if had else self._search(n)), self.given[1]
            self.say("try", n=n)
            ok = yield from (self._from_above(base) if th.grip == "top" else self._from_beside(base))
            if ok:
                ok = yield from self._lift()
            if ok:
                self.status, had = "held", True
                self.say("held", width=self.width(), slips=self.slips)
                yield from self._keep()
                self.harder *= 1.33          # the place was right, the grip was too loose
            # let go, back off upwards, start over
            self.status = "busy"
            self.shape(jaw(WIDEST, self.tilt, side=self.side))
            yield from self._wait(0.4)
            p, R = a.where(self.side, self.point)
            self._go((p[0], p[1], self.base + 0.24), R)
            yield from self._arrive(3.0, 0.02)
        self.status = "failed"
        self.say("gave up")

    def _search(self, n):
        """Where to look next when a grasp closed on nothing and nobody saw why: the edge of the error circle, all round."""
        ang = 2.1 * n
        return 0.018 * np.array((math.cos(ang), math.sin(ang)))

    def _from_above(self, base):
        a, th = self.a, self.thing
        R, self.tilt = self._frames(th, base)
        g = grip_point(self.tilt)
        self.point = tuple(g)
        self.shape(jaw(0.05, self.tilt, side=self.side))
        # look from behind and above, where the camera has the thing in front of the fingers
        back = R[:, 0] * (1, 1, 0)
        back /= np.linalg.norm(back)
        high = 2 * th.half + 0.085
        self._go((*(th.xy - 0.05 * back[:2]), base + max(high, 0.13)), R, speed=0.45, firm=True)
        yield from self._arrive(2.6, 0.012)
        base = yield from self._look(base)
        R, _ = self._frames(th, base)
        free = th.width + (0.022 if self.seen else 0.05)
        self.shape(jaw(min(free, WIDEST), self.tilt, side=self.side))
        self._go((*th.xy, base + high), R, speed=0.35)
        yield from self._arrive(3.0, 0.004)
        # down until the fingertips stand on the worktop; the arm's own torque tells
        tip = REACH - PAD
        zero = a.force[self.side][2]
        start = a.where(self.side, self.point)[0][2]
        self._go((*th.xy, base + tip - 0.025), R, speed=0.16)
        hit = yield from self._guarded(lambda: a.where(self.side, self.point)[0][2] < base + tip + 0.016 and a.force[self.side][2] - zero > 5.0 and a.lag(self.side)[2] < -0.008)
        z = a.where(self.side, self.point)[0][2]
        self.say("down", hit=hit, z=z - base, force=a.force[self.side][2] - zero)
        # a flat thing is taken with the very tips, leaning in under its edges; a high one with the pads
        flat = 2 * th.half < 0.025
        self.curl = 0.35 if flat else 0.08
        room = max(drop(min(free, WIDEST), th.width, self.tilt), 0.0)
        self._go((*th.xy, z + room + (0.0 if flat else 0.004)), R, seconds=0.25)
        yield from self._arrive(0.4, 0.003)
        return (yield from self._close())

    def _from_beside(self, base):
        a, th = self.a, self.thing
        R, self.tilt = self._frames(th, base)
        self.curl = 0.25 if th.round else 0.0
        out = -R[:, 1] * self.s                                  # away from the thing, back of the hand first
        handle = th.grip == "handle"
        self.point = tuple(grip_point(0.0)) if handle else (0.108, 0.066, 0.0)
        spot = lambda: th.xy + (yaw_mat(th.yaw)[:2, :2] @ np.array((0.0, -0.071)) if handle else 0.0)
        z = 0.048 if handle else 0.055
        self.shape(jaw(0.05, side=self.side))
        # look from beside and above
        ahead = (th.xy - a.meas.p[:2]) @ a.Yaw[:2, 0]            # the nearer it stands, the more from the side: there is no room behind it
        heading = math.atan2(a.Yaw[1, 0], a.Yaw[0, 0])
        peek = yaw_mat(heading + self.s * min(max(0.35 + 5 * (0.46 - ahead), 0.35), 1.0))
        spy = th.xy - 0.09 * peek[:2, 0] - 0.13 * self.s * peek[:2, 1]
        self._go((*(spy - 0.05 * self.s * a.Yaw[:2, 1]), base + 0.30), peek, speed=0.6)       # over it, not through it
        for _ in range(int(2.0 / DT)):
            if a.where(self.side, self.point)[0][2] > base + 0.27 or not a.moving(self.side):
                break
            yield
        self._go((*spy, base + 0.18), peek, speed=0.45, firm=True)      # past the fingers
        yield from self._arrive(2.6, 0.012)
        self.say("looking", lag=np.linalg.norm(a.lag(self.side)), at=(a.where(self.side)[0]-a.meas.p).round(3).tolist(), turn=np.linalg.norm(rot_log(peek @ a.where(self.side)[1].T)))
        base = yield from self._look(base)
        R, _ = self._frames(th, base)
        out = -R[:, 1] * self.s
        free = th.width + (0.030 if self.seen else 0.05)
        self.shape(jaw(min(free, WIDEST), side=self.side))
        # come down beside it
        gap = 0.085 if handle else 0.115
        at = lambda d, h: (*(spot() + d * out[:2]), h)
        self._go(at(gap, base + z + 0.05), R, speed=0.35)
        yield from self._arrive(3.0, 0.006)
        zero = a.force[self.side].copy()     # down until the edge of the hand lies on the worktop, then a little up: no height is trusted
        self._go(at(gap, base + z - 0.025), R, speed=0.14)
        low = base + z + 0.016
        hit = yield from self._guarded(lambda: a.where(self.side, self.point)[0][2] < low and a.force[self.side][2] - zero[2] > 5.0
                                       and a.lag(self.side)[2] < -0.010)
        h = a.where(self.side, self.point)[0][2]
        self.say("down", hit=hit, z=h - base)
        h += 0.004 if hit else z - (h - base)
        self._go(at(gap, h), R, seconds=0.25)
        yield from self._wait(0.25)
        # in, until something stands against the palm or the fingertips
        zero = a.force[self.side].copy()
        t = self.touch
        deep = -0.022 if handle else -0.03
        self._go(at(deep, h), R, speed=0.14)
        def met():
            push = (a.force[self.side] - zero) @ out
            if not handle and t.on:
                return t.palm > 1.0
            return push > 6.0
        hit = yield from self._guarded(met)
        p = a.where(self.side, self.point)[0]
        self.say("in", hit=hit, d=(p[:2] - spot()) @ out[:2], palm=t.palm)
        if handle:
            p = p + 0.004 * out
        self._go(p, R, seconds=0.2)
        yield from self._wait(0.2)
        for n in range(3):
            ok = yield from self._close()
            off = int(t.index > 0.3) - int(t.middle > 0.3)
            if not (handle and t.on and off and self.width() < 2 * th.width) or n == 2:
                return ok
            # one finger went over or under the handle: open, move towards the finger that feels it, close again
            self.say("one finger", middle=t.middle, index=t.index)
            self.shape(jaw(free, side=self.side))
            yield from self._wait(0.35)
            q = a.where(self.side, self.point, "cmd")[0]
            self._go(q + np.array((0.0, 0.0, 0.013 * off)), R, seconds=0.3)
            yield from self._arrive(0.6, 0.004)

    def _close(self):
        """Close until both sides press; then judge what is between them."""
        a, t, s = self.a, self.touch, self.s
        shut = jaw(-0.01 if self.thing.width < 0.03 else self.thing.width - 0.03, self.tilt, self.curl, self.side)
        self.shape(shut, rate=1.6)
        first = None
        p0, R = a.where(self.side, self.point, "cmd")
        ahead = R[:, 0] * (1, 1, 0) if self.tilt else R[:, 0]
        moved = 0.0
        still = 0
        for i in range(int(2.2 / DT)):
            late = np.abs(self.now - self.q) * self.KP       # joints that stop short of where they are sent
            jf, jb = min(late[3:5].max(), late[5:7].max()) > 0.3, late[1:3].max() > 0.3
            still = still + 1 if jf and jb and np.abs(self.dq[1:]).max() < 0.4 else 0
            f, b = t.fingers > self.FEEL, t.thumb > self.FEEL
            if still > 25:                                   # not at the first touch: a thing still turning between the jaws touches both
                break
            if f != b and not (jf and jb) and abs(moved) < 0.025:   # one side is there: carry the hand towards it, do not shove the thing
                if first is None:
                    first = "fingers" if f else "thumb"
                moved += (0.05 if f else -0.05) * DT
                if i % 10 == 0:
                    self._go(p0 + moved * ahead, R, seconds=0.03)
            yield
        self.say("closed", first=first, moved=moved, thumb=t.thumb, fingers=t.fingers, width=self.width(), s=i * DT)
        # grip: the thumb stays where it is, the fingers press
        self.now[:3] = self.q[:3]
        self.want = self.now.copy()
        self.want[3:] = self.q[3:]
        (self.need, self.blind), self.quick, self.slow, self.weak = self.EFFORT["flat" if self.curl > 0.3 else self.thing.grip], t.grip, t.grip, 0
        self.need, self.blind = self.need * self.harder, min(self.blind * self.harder, self.MOST)
        self.squeeze = 0.15
        yield from self._press(0.45)
        ok, why = self._full()
        self.say("grip", ok=ok, why=why, thumb=t.thumb, middle=t.middle, index=t.index, width=self.width(), squeeze=self.squeeze)
        return ok

    def _full(self):
        """Is there anything in the hand?"""
        t, w = self.touch, self.width()
        apart = w > 0.5 * self.thing.width
        if t.on:                             # pressure on both sides is proof; on one side only if the fingers are held apart too
            return bool((t.thumb > 1.0 and t.fingers > 1.0) or (apart and t.thumb + t.fingers > 0.5)), "touch"
        return bool(apart), "width"

    def _press(self, seconds, slip=False):
        """Hold the grip force for a while: by feel if there is feel, else by a fixed torque."""
        t = self.touch
        for _ in range(int(seconds / DT)):
            self._regulate(slip)
            yield

    def _regulate(self, slip):
        t = self.touch
        self.want[[3, 5]] = self.q[[3, 5]]
        self._level()
        if not t.on:
            self.squeeze += min(max(self.blind - self.squeeze, -2 * DT), 2 * DT)
            return
        if self.squeeze < self.blind:        # feeling only ever adds: the cells miss half of what lands between them
            self.squeeze = min(self.squeeze + 2 * DT, self.blind)
        if t.fresh:
            self.quick += 0.4 * (t.grip - self.quick)
            g = self.quick
            self.weak = self.weak + 1 if g < 0.7 * self.slow and self.slow > 1.0 else 0
            if slip and self.weak >= 3:      # pressure that goes without being told to: it is sliding out
                self.weak = 0
                self.need = min(self.need * 1.35, 20.0)
                self.slips += 1
                self.say("slip", grip=g, was=self.slow, need=self.need)
                self.slow = g
            self.slow += 0.08 * (g - self.slow)
            if self.squeeze >= self.blind:
                self.squeeze = min(max(self.squeeze + 0.010 * min(max(self.need - g, -4.0), 4.0), self.blind), self.MOST)

    def _level(self):
        """Keep the last phalanges upright, or leaning in under the thing, whatever the first joints have to do. A thumb left leaning
        out by 0.1 rad pushes a sponge down with more than its weight."""
        s, step = self.s, 1.2 * DT
        up = math.pi / 2 - self.tilt + self.curl
        for a, b in ((3, 4), (5, 6)):
            goal = min(max(up - s * self.q[a], 0.0), 1.70) * s
            self.want[b] += min(max(goal - self.want[b], -step), step)
            self.now[b] = self.want[b]
        goal = -min(max(self.tilt + self.curl + s * self.q[1], 0.0), 1.70) * s
        d = min(max(goal - self.want[2], -step), step)
        self.want[2] += d
        self.want[1] -= 0.47 * d             # turn about the contact, not about the joint
        self.now[1:3] = self.want[1:3]

    def _lift(self):
        a = self.a
        self.slow = self.quick
        p, R = a.where(self.side, self.point, "cmd")
        self._go((p[0], p[1], p[2] + self.lift), R, speed=0.18)
        turned = self.curl < 0.3             # what hangs from two fingertips by friction alone creeps out: roll it on top of the fingers
        while a.moving(self.side) or not turned:
            if not turned and a.where(self.side, self.point, "cmd")[0][2] > p[2] + 0.04:
                turned = True
                yaw = math.atan2(-R[0, 2], R[1, 2]) if self.s > 0 else math.atan2(R[0, 2], -R[1, 2])
                self._go((p[0], p[1], p[2] + self.lift), top_down(yaw, self.side, 1.75))
            self._regulate(True)
            if not self._full()[0]:
                self._gone = getattr(self, "_gone", 0) + 1
                if self._gone > 60:
                    self._gone = 0
                    self.say("lost it", thumb=self.touch.thumb, fingers=self.touch.fingers, width=self.width())
                    return False
            else:
                self._gone = 0
            yield
        return True

    def _keep(self):
        """Hold for good, tightening when it slips; ends when the hand is empty."""
        gone = 0
        while gone < 100:
            self._regulate(True)
            gone = 0 if self._full()[0] else gone + 1
            yield
        self.say("dropped", width=self.width())
