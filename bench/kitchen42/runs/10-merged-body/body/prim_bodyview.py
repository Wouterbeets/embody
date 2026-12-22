"""Layer 0 my body in my view: where both arms and hands must appear in a head camera frame, and the bet of that prediction against sight.

The head camera is bolted to the torso, so arm and finger angles alone say where the own hands are in the picture; waist and pelvis only
place the picture in the world. Everything comes from the own joint angles at the moment the frame was taken.
"""
import math

from prim_arm_fk import L_ARM_CHAIN, R_ARM_CHAIN, WAIST_CHAIN, quat_axis_mul, quat_mul, quat_rot
from prim_spec import quat_to_axes

CAM_POS, CAM_QUAT = (0.0576235, 0.01753, 0.42987), (0.65925249, 0.25570717, -0.25570717, -0.65925249)   # head camera in the torso link
FOCAL = 120.0 / math.tan(math.radians(89.24112750655473) / 2.0)
CX, CY = 160.0, 120.0
CAM_AXES = quat_to_axes(CAM_QUAT)
SIDES = ("left", "right")
FINGERS = {"left": 29, "right": 36}       # first of thumb 0-2, middle 0-1, index 0-1
_I = (1.0, 0.0, 0.0, 0.0)
# finger joints: (motor offset, parent slot, position in the parent, axis); slot 0 = palm link. Left hand; the right one is its mirror image in y
_FINGER_CHAIN = ((0, 0, (0.067, 0.003, 0.0), 1), (1, 1, (-0.0025, -0.0193, 0.0), 2), (2, 2, (0.0, -0.0458, 0.0), 2),
                 (3, 0, (0.1192, 0.0046, -0.0285), 2), (4, 4, (0.0458, 0.0, 0.0), 2), (5, 0, (0.1192, 0.0046, 0.0285), 2), (6, 6, (0.0458, 0.0, 0.0), 2))
# flesh as capsules (slot, from, to, radius); arm slots 10 upper arm, 11 elbow, 12 wrist roll, 13 wrist pitch
_ARM_FLESH = ((10, (0.006, -0.003, 0.0), (0.008, -0.003, -0.075), 0.040), (11, (0.0, 0.0, -0.004), (0.085, 0.002, -0.008), 0.034),
              (12, (0.0, 0.0, 0.0), (0.05, 0.0, 0.0), 0.030), (13, (0.0, 0.0, 0.0), (0.055, 0.0, 0.0), 0.028))
_HAND_FLESH = ((0, (0.0, 0.002, 0.0), (0.06, 0.003, 0.0), 0.029), (0, (0.062, 0.003, -0.024), (0.108, 0.003, -0.024), 0.021), (0, (0.062, 0.003, 0.024), (0.108, 0.003, 0.024), 0.021),
               (2, (0.0, 0.0, 0.0), (0.0, -0.045, 0.0), 0.013), (3, (0.0, 0.0, 0.0), (0.0, -0.041, 0.0), 0.011),
               (4, (0.0, 0.0, 0.0), (0.045, 0.0, 0.0), 0.013), (5, (0.0, 0.0, 0.0), (0.041, 0.0, 0.0), 0.011),
               (6, (0.0, 0.0, 0.0), (0.045, 0.0, 0.0), 0.013), (7, (0.0, 0.0, 0.0), (0.041, 0.0, 0.0), 0.011))
_POINTS = (("wrist", 13, (0.0, 0.0, 0.0)), ("palm", 0, (0.085, 0.003, 0.0)), ("thumb", 3, (0.0, -0.045, 0.0)), ("middle", 5, (0.045, 0.0, 0.0)), ("index", 7, (0.045, 0.0, 0.0)))


def camera_pose(q, p_pos, p_quat):
    """Camera place and axes (right, up, back) in the world."""
    p, r = p_pos, p_quat
    for jidx, bpos, bquat, ac in WAIST_CHAIN:
        dp = quat_rot(r, bpos)
        p = (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2])
        r = quat_axis_mul(quat_mul(r, bquat), ac, q[jidx])
    dp = quat_rot(r, CAM_POS)
    return (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2]), quat_to_axes(quat_mul(r, CAM_QUAT))


def _into_camera(p):
    d = (p[0] - CAM_POS[0], p[1] - CAM_POS[1], p[2] - CAM_POS[2])
    return tuple(a[0] * d[0] + a[1] * d[1] + a[2] * d[2] for a in CAM_AXES)


def pixel(c):
    """Camera coordinates -> (u, v, depth); a point behind the lens has depth <= 0."""
    d = -c[2]
    k = FOCAL / max(d, 0.02)
    return CX + k * c[0], CY - k * c[1], d


def in_view(uvd, rim=0.0):
    return uvd[2] > 0.05 and rim <= uvd[0] <= 2 * CX - rim and rim <= uvd[1] <= 2 * CY - rim


def arm_in_view(q, side):
    """Prediction for one arm: ({point: (u, v, depth)}, capsules [(is_hand, u0, v0, r0, d0, u1, v1, r1, d1)]) in pixels."""
    m = 1.0 if side == "left" else -1.0
    p, r, slot = (0.0, 0.0, 0.0), _I, {}

    def at(s, o):
        sp, sr = slot[s]
        w = quat_rot(sr, (o[0], m * o[1], o[2]))
        return (sp[0] + w[0], sp[1] + w[1], sp[2] + w[2])

    for k, (j, bpos, bquat, ac) in enumerate(L_ARM_CHAIN if side == "left" else R_ARM_CHAIN):
        w = quat_rot(r, bpos)
        p = (p[0] + w[0], p[1] + w[1], p[2] + w[2])
        r = quat_axis_mul(quat_mul(r, bquat), ac, q[j])
        slot[8 + k if k < 6 else 0] = (p, r)
    f = FINGERS[side]
    for k, (o, parent, pos, ac) in enumerate(_FINGER_CHAIN):
        slot[k + 1] = (at(parent, pos), quat_axis_mul(slot[parent][1], ac, q[f + o]))
    pts = {n: pixel(_into_camera(at(s, o))) for n, s, o in _POINTS}
    caps = []
    for hand, flesh in ((False, _ARM_FLESH), (True, _HAND_FLESH)):
        for s, a, b, rad in flesh:
            a, b = _into_camera(at(s, a)), _into_camera(at(s, b))
            if -a[2] > 0.05 and -b[2] > 0.05:
                (u0, v0, d0), (u1, v1, d1) = pixel(a), pixel(b)
                caps.append((hand, u0, v0, FOCAL * rad / d0, d0, u1, v1, FOCAL * rad / d1, d1))
    return pts, caps


def cover(caps, u, v):
    """How far pixel (u, v) lies inside (> 0) or outside (< 0) the predicted outline, in pixels, and the depth of the body there."""
    best, dep = -1e9, 9.0
    for _, u0, v0, r0, d0, u1, v1, r1, d1 in caps:
        du, dv = u1 - u0, v1 - v0
        n = du * du + dv * dv
        t = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((u - u0) * du + (v - v0) * dv) / n))
        s = r0 + t * (r1 - r0) - math.hypot(u - u0 - t * du, v - v0 - t * dv)
        if s > best:
            best, dep = s, d0 + t * (d1 - d0)
    return best, dep


class BodyView:
    """The bet on every frame: the palms and outlines I predict against the palms and the cover the cortex sees.

    A steady error of the hands is learned slowly (`steady`, pixels). The cortex itself marks a palm up to OWN px beside its middle; only what
    goes beyond that is the camera or the torso estimate, and that part (`shift`) corrects every sighting.
    A sudden one is about the hand itself: `hands[side]["state"]` = "seen", "hidden" (something is in front of it), "off" (seen elsewhere than
    the joints say: pushed, or the prediction is wrong) or "out" (not in view). `mine()` tells a thing from my own hand.
    """
    GATE, SMALL, RATE, LIMIT = 24.0, 8.0, 0.04, 10.0      # px: same palm, steady error, learning rate per frame, largest correction believed
    OWN = 2.0                                            # px, the cortex's own error on a palm (1.8 px median against the truth)
    COVERED = 0.35                                       # share of the predicted outline that must be seen as own body

    def __init__(self):
        self.steady, self.shift, self.hands, self.caps, self.pts = [0.0, 0.0], [0.0, 0.0], {}, [], {}

    def predict(self, q):
        """q: the joint angles when the frame was taken."""
        self.caps, self.pts, self.own = [], {}, {}
        for side in SIDES:
            self.pts[side], c = arm_in_view(q, side)
            self.own[side] = c
            self.caps += c
        return self.pts

    def _covered(self, caps, cover_map):
        """Share of the predicted hand flesh lying in view where the cortex sees own body."""
        n = s = 0
        for hand, u0, v0, _, _, u1, v1, _, _ in caps:
            if hand:
                for t in (0.15, 0.5, 0.85):
                    x, y = int((u0 + t * (u1 - u0) + self.shift[0]) * 0.25), int((v0 + t * (v1 - v0) + self.shift[1]) * 0.25)
                    if 0 <= x < 80 and 0 <= y < 60:
                        n += 1
                        s += cover_map[80 * y + x]
        return s / (255.0 * n) if n > 6 else None

    def compare(self, palms, cover_map):
        """palms: {side: (u, v, depth, score)} as seen; cover_map: 60x80 bytes."""
        for side in SIDES:
            u, v, dep = self.pts[side]["palm"]
            c = self._covered(self.own[side], cover_map)
            e, state, seen = None, "out", palms.get(side)
            if in_view((u, v, dep), 4.0) or c is not None:
                state = "seen" if c is not None and c >= self.COVERED else "hidden"
            if seen is not None:
                e = (seen[0] - u - self.steady[0], seen[1] - v - self.steady[1])
                gap = math.hypot(*e)
                if gap > self.GATE:
                    state = "off" if state != "seen" and seen[3] > 0.5 else state
                    e = e if state == "off" else None
                elif gap < self.SMALL and seen[3] > 0.5:
                    for k in (0, 1):
                        s = self.steady[k] = max(-self.LIMIT, min(self.LIMIT, self.steady[k] + self.RATE * e[k]))
                        self.shift[k] = math.copysign(max(0.0, abs(s) - self.OWN), s)
            old = self.hands.get(side)
            self.hands[side] = {"state": state, "err": e, "cover": c, "frames": old["frames"] + 1 if old and old["state"] == state else 1}
        return self.hands

    def mine(self, u, v, seen_own):
        """Is the thing reported at pixel (u, v) my own hand or arm? The joints say where I can be, the cortex how much it looks like me."""
        inside, _ = cover(self.caps, u - self.shift[0], v - self.shift[1])
        return inside > -3.0 and seen_own > 0.5 or inside > 2.0 and seen_own > 0.2

    def hides(self, u, v):
        """Would my own body cover pixel (u, v)? What is not seen there is not gone."""
        return cover(self.caps, u - self.shift[0], v - self.shift[1])[0] > -4.0
