"""Layer 0 fixture frame: run any skill in the coordinates of the thing it works on (500 Hz).

Local axes: +y points INTO the fixture (against its outward normal), x along its front (right when facing it), origin at the anchor.
Joint targets do not depend on the frame, so the same servo and the same waypoints work at any place and heading.
"""
import math

HALF_PI = 0.5 * math.pi
_POINTS = ("l_hand", "r_hand", "l_foot", "r_foot")


def wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class Frame:
    __slots__ = ("x", "y", "z", "yaw", "c", "s")

    def __init__(self, x, y, z, yaw):
        self.x, self.y, self.z, self.yaw = float(x), float(y), float(z), wrap(float(yaw))
        self.c, self.s = math.cos(self.yaw), math.sin(self.yaw)

    @classmethod
    def facing(cls, x, y, z, fx, fy):
        """Frame whose +y is the horizontal direction (fx, fy)."""
        return cls(x, y, z, math.atan2(fy, fx) - HALF_PI)

    def out(self, lx, ly):
        return self.x + self.c * lx - self.s * ly, self.y + self.s * lx + self.c * ly

    def into(self, wx, wy):
        dx, dy = wx - self.x, wy - self.y
        return self.c * dx + self.s * dy, -self.s * dx + self.c * dy

    def turn_in(self, v):
        return (self.c * v[0] + self.s * v[1], -self.s * v[0] + self.c * v[1], v[2])

    def pose_out(self, stance):
        x, y = self.out(stance[0], stance[1])
        return x, y, wrap(self.yaw + HALF_PI + stance[2])

    def gap(self, o):
        return max(math.hypot(self.x - o.x, self.y - o.y), abs(self.z - o.z), 0.3 * abs(wrap(self.yaw - o.yaw)))

    def local(self, state):
        """The same state as seen from this frame (only what the manipulation servo reads)."""
        b, d = state["body"], state["derived"]
        nb = dict(b)
        px, py = self.into(b["pelvis_pos"][0], b["pelvis_pos"][1])
        nb["pelvis_pos"] = (px, py, b["pelvis_pos"][2] - self.z)
        for k in _POINTS:
            p = b[k]
            x, y = self.into(p[0], p[1])
            nb[k] = (x, y, p[2] - self.z)
        nb["pelvis_vel"] = self.turn_in(b["pelvis_vel"])
        ch, sh = math.cos(-0.5 * self.yaw), math.sin(-0.5 * self.yaw)
        w, x, y, z = b["pelvis_quat"]
        nb["pelvis_quat"] = (ch * w - sh * z, ch * x - sh * y, ch * y + sh * x, ch * z + sh * w)
        nd = dict(d)
        nd["axes"] = tuple(self.turn_in(a) for a in d["axes"])
        nd["px"], nd["py"] = px, py
        return {**state, "body": nb, "derived": nd}


_ARM_SIGN = (1.0, -1.0, -1.0, 1.0, -1.0, 1.0, -1.0)
_SWAP = {"left": "right", "right": "left"}


def mirror_strategy(s):
    """The same skill for a fixture that is its mirror image (a right-hinged door): x, yaw and roll change sign, the hands swap."""
    out = dict(s, id=s["id"] + "_m", stance=[-s["stance"][0], s["stance"][1], -s["stance"][2]], wps=[])
    for w in s["wps"]:
        w = dict(w, side=_SWAP[w["side"]])
        for k in ("target", "rel"):
            if k in w:
                w[k] = [-w[k][0], w[k][1], w[k][2]]
        for k in ("wy", "wr", "wr_r_pref", "adapt_door_cx", "adapt_faucet_cx"):
            if k in w:
                w[k] = -w[k]
        if "q_arm" in w:
            w["q_arm"] = [a * b for a, b in zip(_ARM_SIGN, w["q_arm"])]
        if "grip_q" in w:
            w["grip_q"] = {str(int(i) + (7 if int(i) < 36 else -7)): -v for i, v in w["grip_q"].items()}
        out["wps"].append(w)
    if "needs" in s:
        out["needs"] = {{"l": "r", "r": "l"}[k]: v for k, v in s["needs"].items()}
    return out


def shifted(s, dx):
    """The same skill anchored dx further along the front."""
    out = dict(s, id=s["id"] + "_1", stance=[s["stance"][0] + dx, *s["stance"][1:]], wps=[dict(w) for w in s["wps"]])
    for w in out["wps"]:
        if "target" in w:
            w["target"] = [w["target"][0] + dx, *w["target"][1:]]
    return out
