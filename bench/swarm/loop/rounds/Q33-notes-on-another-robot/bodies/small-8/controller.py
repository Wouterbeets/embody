import math

L1, L2 = 0.48, 0.36
HIP_Y, HIP_Z = 0.105, -0.05
ANKLE_UP = 0.06
LIM = [60, 95, 240, 240, 190, 120] * 2
KP = [300, 350, 1200, 800, 1500, 200] * 2
KD = [8.0, 10.0, 40.0, 25.0, 40.0, 5.0] * 2
H_WALK = 0.94
T_STEP = 0.5
V_MAX = 0.25
RAMP = 0.2
KV = 0.5
KPITCH = 0.0
KAR = 0.0
KVY = 0.0
KA = 0.0
WALK_START = 1.2
JN = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]


def _ik(X, Z):
    D = math.hypot(X, Z)
    D = min(max(D, 0.2), L1 + L2 - 0.02)
    c = (L1 * L1 + L2 * L2 - D * D) / (2 * L1 * L2)
    knee = math.pi - math.acos(max(-1.0, min(1.0, c)))
    alpha = math.atan2(X, -Z)
    cg = (L1 * L1 + D * D - L2 * L2) / (2 * L1 * D)
    gamma = math.acos(max(-1.0, min(1.0, cg)))
    phi_t = alpha + gamma
    phi_s = phi_t - knee
    return -phi_t, knee, phi_s


def _parse(s):
    """Return dict with q(12), dq(12), pos, vel, rpy, gyro, contact(2), goal(2), ok, t, in one layout."""
    if "q" in s:
        q = list(s["q"]); dq = list(s["dq"])
        pos = [s["x"], s["y"], s["z"]]; vel = [s["vx"], s["vy"], s["vz"]]
        rpy = [s["roll"], s["pitch"], s["yaw"]]
        contact = list(s.get("contact", [1, 1]))
        goal = list(s.get("goal", [0, 0]))
        ok = s.get("status", "ok") == "ok"
        t = s.get("t", 0)
    elif "seq" in s and "base" in s:
        b = s["base"]
        q = list(s["joints"]["pos"]); dq = list(s["joints"]["vel"])
        pos = list(b["pos"]); vel = list(b["vel"]); rpy = list(b["rpy"])
        f = s["feet"]
        contact = [float(f["L"]), float(f["R"])]
        goal = list(s["nav"]["goal"])
        ok = s.get("state", "ok") == "ok"
        t = s["seq"]
    else:
        d = {}
        d["roll"] = math.radians(s["imu"]["roll_deg"]); d["pitch"] = math.radians(s["imu"]["pitch_deg"])
        d["yaw"] = math.radians(s["imu"]["yaw_deg"])
        pos = [s["odom"]["x_m"], s["odom"]["y_m"], s["odom"]["z_m"]]
        vel = list(s["odom"]["v_mps"])
        rpy = [d["roll"], d["pitch"], d["yaw"]]
        q = [0.0] * 12; dq = [0.0] * 12
        for k, name in enumerate(JN):
            for side, off in (("r", 0), ("l", 6)):
                j = s["joints"]["%s_%s" % (side, name)]
                q[off + k] = math.radians(j["pos_deg"]); dq[off + k] = math.radians(j["vel_dps"])
        f = s["feet"]
        contact = [1.0 if f["left"] else 0.0, 1.0 if f["right"] else 0.0]
        goal = list(s["nav"]["waypoint"])
        ok = str(s.get("state", "OK")).upper() == "OK"
        t = s["seq"]
    return dict(q=q, dq=dq, pos=pos, vel=vel, rpy=rpy, contact=contact, goal=goal, ok=ok, t=t)


class Controller:
    def __init__(self):
        self.note = []
        self.started = False
        self.n = 0
        self.t_step = 0.0
        self.swing = 1  # +1 left swing, -1 right swing
        self.foot = {1: None, -1: None}
        self.swing_start = None
        self.swing_target = None
        self.H = 0.95
        self.t0 = None
        self.was_down = False

    def _leg_targets(self, leg, foot_xy, fz, yaw, stance, pitch, pz):
        side = 1 if leg == 1 else -1
        c, s = math.cos(yaw), math.sin(yaw)
        # pelvis reference: planned x, and lateral reference = stance foot (single support) or start midline
        xr = self.xref
        yr = (foot_xy[1] if stance else self.yref) - KVY * self.vyc
        # hip reference position for this leg
        hx = xr - s * (side * HIP_Y)
        hy = yr + c * (side * HIP_Y)
        dx, dy = foot_xy[0] - hx, foot_xy[1] - hy
        X = c * dx + s * dy
        Y = -s * dx + c * dy
        Z = -(self.H - 0.05 - ANKLE_UP) + fz
        hp, kn, ap = _ik(X, Z)
        ap = ap - KA * pitch
        roll = math.atan2(Y, -Z)
        roll = max(-0.45, min(0.45, roll))
        lat = (self.pym - yr) if stance else 0.0
        ar = -roll + KAR * lat
        ar = max(-0.3, min(0.3, ar))
        return [ar, ap, kn, hp, roll, 0.0]

    def act(self, s):
        st = _parse(s)
        self.n += 1
        self.vyc = st["vel"][1]
        self.pym = st["pos"][1]
        t = st["t"] / 500.0 if st["t"] else self.n / 500.0
        px, py, pz = st["pos"]
        vx, vy, vz = st["vel"]
        roll, pitch, yaw = st["rpy"]
        if not st["ok"]:
            self.was_down = True
        if self.was_down and st["ok"]:
            # after a fall: start again as at the beginning, from where the robot now lies
            self.was_down = False
            self.started = False
            self.swing = 1
            self.swing_target = None
            self.t_step = 0.0
        if not self.started:
            self.started = True
            self.foot[1] = (px, py + 0.10)
            self.foot[-1] = (px, py - 0.10)
            self.t0 = t
            self.xref = px
            self.yref = py
        el = t - self.t0
        vdes = min(V_MAX, max(0.0, (el - 1.5) * RAMP))
        self.xref += vdes / 500.0
        self.H = H_WALK if el > 1.0 else 0.95 - (0.95 - H_WALK) * max(0.0, el) / 1.0
        fz = 0.0
        if el > WALK_START:
            if self.swing_target is None:
                # double support: shift the pelvis over the foot that stays, then lift the other
                tgt = self.foot[-self.swing][1]
                d = tgt - self.yref
                self.yref += max(-0.08 / 500.0, min(0.08 / 500.0, d))
                if abs(d) < 0.012 and abs(self.vyc) < 0.05:
                    self._start_step(st, vdes)
            if self.swing_target is not None:
                self.t_step += 1.0 / 500.0
                u = min(1.0, self.t_step / T_STEP)
                x0, y0 = self.swing_start
                x1, y1 = self.swing_target
                sx = (1 - math.cos(math.pi * u)) / 2
                sw = self.swing
                self.foot[sw] = (x0 + (x1 - x0) * sx, y0 + (y1 - y0) * sx)
                fz = 0.05 * math.sin(math.pi * u)
                if u >= 1.0:
                    self.foot[sw] = self.swing_target
                    self.swing = -sw
                    self.swing_target = None
                    self.t_step = 0.0
        qtar = [0.0] * 12
        for leg in (0, 1):
            side = 1 if leg == 1 else -1
            fxy = self.foot[side]
            fzz = fz if side == self.swing and self.swing_target is not None else 0.0
            is_stance = (self.swing_target is not None) and side != self.swing
            tg = self._leg_targets(leg, fxy, fzz, yaw, is_stance, pitch, pz)
            for j in range(6):
                qtar[leg * 6 + j] = tg[j]
        if self.n % 50 == 0:
            self.note = [round(t, 2), [round(v, 2) for v in qtar], [round(self.foot[1][0], 3), round(self.foot[1][1], 3), round(self.foot[-1][0], 3), round(self.foot[-1][1], 3)], self.swing, round(fz, 3), round(self.xref, 3)]
        out = []
        for i in range(12):
            tau = KP[i] * (qtar[i] - st["q"][i]) - KD[i] * st["dq"][i]
            out.append(max(-1.0, min(1.0, tau / LIM[i])))
        return out

    def _start_step(self, st, vdes):
        px, py, pz = st["pos"]
        vx, vy, vz = st["vel"]
        yaw = st["rpy"][2]
        c, s = math.cos(yaw), math.sin(yaw)
        fwd = c * vx + s * vy
        L = vdes * T_STEP / 2 + KV * (fwd - vdes)
        L = max(-0.1, min(0.35, L))
        side = self.swing
        lx = L
        other = self.foot[-side]
        ty = other[1] + side * 0.20
        tx = px + c * lx
        self.swing_start = self.foot[side]
        self.swing_target = (tx, ty)
        self.t_step = 0.0
        self.n_steps = getattr(self, "n_steps", 0) + 1
