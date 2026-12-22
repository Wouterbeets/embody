"""L1: get up from anywhere. One library of get-up sequences, one selector (the nearest point of any of them), one learned player."""
from l0_net import DEC, Library, Policy
from l0_spec import N_MOTORS, clamp

SWITCH = 1.5                      # leave a sequence only for one that is clearly closer
DOWN = {"z": 0.55, "up": 0.72}    # below either of these the walker has lost it
UP = {"z": 0.66, "up": 0.92, "w": 1.0, "v": 0.6}      # the walker can take it from here

# A limb the floor holds: a sole or a hand pressed through it wedges there (the shin or wrist on top, the sole or fingers below) and no steady pull
# frees it. Whip that limb between two poses, inside the joint speed limits, until it is out. Poses are for side 0 or 1 as found; "flip" is the other side.
HELD = {
    "foot": {"z": 0.008, "fn": 600.0, "ticks": 40, "stay": 20, "base": (0, 6), "found": 1, "flip": (1, -1, -1, 1, 1, -1), "kp": 7.39, "kd": 1.67,
             "whip": (((-3.57, 0.49, 0.77, 4.48, -0.31, 0.53), 54), ((1.42, -1.95, -0.65, 2.05, -0.91, -0.57), 289))},
    "hand": {"z": 0.095, "fn": -1.0, "ticks": 500, "stay": 100, "base": (15, 22), "found": 0, "flip": (1, -1, -1, 1, -1, 1, -1), "kp": 1.59, "kd": 0.51,
             "whip": (((0.34, 2.03, 1.89, -0.39, -0.02, -0.51, 0.02), 39), ((-2.11, 1.05, -1.2, 2.81, 1.99, 1.11, -1.8), 78)), "grip": (0.0, 0.43)},
}


class Held:
    """One limb: notices that the floor holds it and whips it free."""

    def __init__(self, robot, net, kind, side):
        self.p = p = HELD[kind]
        self.key, self.side, base = ("l_", "r_")[side] + kind, side, p["base"][side]
        self.kp, self.kd, self.poses = list(net.kp), list(net.kd), []
        for j in range(base, base + len(p["flip"])):
            self.kp[j] *= p["kp"]
            self.kd[j] *= p["kd"]
        for k, (pose, n) in enumerate(p["whip"]):
            q = {base + i: v * (1 if side == p["found"] else f) for i, (v, f) in enumerate(zip(pose, p["flip"]))}
            if "grip" in p:
                q.update({j: robot.q_min[j] + p["grip"][k] * (robot.q_max[j] - robot.q_min[j]) for j in range(29 + 7 * side, 36 + 7 * side)})
            self.poses.append((robot.pose(q), n))
        self.reset()

    def reset(self):
        self.n = self.t = self.stay = 0

    def pose(self, body):
        """The whip's present pose, or None while the limb is free."""
        low = body[self.key][2] < self.p["z"] and (self.p["fn"] < 0.0 or body["foot_fn"][self.side] > self.p["fn"])
        self.n = self.n + 1 if low else 0
        if self.n > self.p["ticks"]:
            self.stay = self.p["stay"]
        if self.stay <= 0:
            self.t = 0
            return None
        self.stay, self.t = self.stay - 1, self.t + 1
        (a, na), (b, nb) = self.poses
        return a if self.t % (na + nb) < na else b


class GetUpRung:
    ID = "get_up"

    def __init__(self, robot):
        self.net, self.lib, self.robot = Policy("getup"), Library("getup"), robot
        self.active, self.events = False, []
        self.limbs = [Held(robot, self.net, kind, side) for kind in HELD for side in (0, 1)]
        self.reset()

    def reset(self):
        self.k, self.row, self.act, self.q = 0, None, None, None

    def _think(self, body, motors, axes):
        (xf, yl, zu), v, w, net = axes, body["pelvis_vel"], body["pelvis_angvel"], self.net
        q, dq, z = motors["q"], motors["dq"], body["pelvis_pos"][2]
        g = (-xf[2], -yl[2], -zu[2])
        row, cost = self.lib.nearest((*g, *w, z, v[2], *q[:29]))
        if self.row is None or self.lib.cost(self.row) > cost + SWITCH:
            if self.row is None or self.lib.begin(row) != self.lib.begin(self.row):
                self.events.append({"name": "getup.join", "payload": {"seq": self.lib.name(row), "at": row - self.lib.begin(row), "gap": round(cost, 2), "z": round(z, 3), "up": round(zu[2], 3)}})
            self.row = row
        if self.act is None:
            self.act = [(q[i] - net.q0[i]) / net.scale[i] for i in range(29)]
        f = self.lib.frame(self.row)
        y = net((*(0.25 * a for a in w), *(2.0 * a for a in g), *(a[0] * v[0] + a[1] * v[1] + a[2] * v[2] for a in axes), 4.0 * (z - 0.4), 0.0, 0.0, 0.0,
                 *(q[i] - net.q0[i] for i in range(29)), *(0.1 * dq[i] for i in range(29)), *(0.5 * a for a in self.act),
                 *(2.0 * a for a in f[:3]), 4.0 * (f[6] - 0.4), *(f[8 + i] - net.q0[i] for i in range(29)), 1.0))
        self.row += self.row not in self.lib.last
        self.act = list(y[:29])
        self.q = [clamp(net.q0[i] + net.scale[i] * self.act[i], self.robot.q_min[i], self.robot.q_max[i]) for i in range(29)] + [0.0] * (N_MOTORS - 29)

    def on_handoff(self, active_id, q_cmd, state):
        self.active = active_id == self.ID
        if not self.active:
            self.reset()
            for limb in self.limbs:
                limb.reset()

    def propose(self, state, q_cmd):
        d, w = state["derived"], state["body"]["pelvis_angvel"]
        v = state["body"]["pelvis_vel"]
        d["on_feet"] = d["z"] > UP["z"] and d["upright"] > UP["up"] and abs(w[0]) + abs(w[1]) < UP["w"] and abs(v[0]) + abs(v[1]) < UP["v"]
        if d["on_feet"] if self.active else d["z"] > DOWN["z"] and d["upright"] > DOWN["up"]:
            return {}
        body, motors = state["body"], state["motors"]
        for limb in self.limbs:
            q = limb.pose(body)
            if q:
                self.reset()
                return self._bet(self.robot.motor_curve(q, limb.kp, limb.kd, motors), limb.kp, limb.kd)
        if self.k % DEC == 0:
            self._think(body, motors, d["axes"])
        self.k += 1
        return self._bet(self.robot.motor_curve(self.q, self.net.kp, self.net.kd, motors), self.net.kp, self.net.kd)

    def _bet(self, q, kp, kd):
        return {self.ID: {
            "act": {"q": list(q), "kp": kp, "kd": kd},
            "expect": {"derived.on_feet": True}, "within": 2500, "maintain": False, "allow_unbet": True, "want": 1.0, "channel": "rung", "skill": self.ID,
        }}
