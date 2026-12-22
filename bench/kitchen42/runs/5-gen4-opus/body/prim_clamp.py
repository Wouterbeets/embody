"""Layer 1 two-hand floor pick (500 Hz): squat -> both flat hands close on a small object like a vice -> stand up with it.

The backs of the hands face each other (thumbs outside), toed in: two 8 cm wide plates that narrow towards the floor and centre the object between them, need no finger grip, and leave the squat left-right symmetric. Posture = exact-model kinematic solve (finding.floor_clamp).
"""
import math

from prim_arm_fk import L_ARM_IDXS, L_TIP_OFFSET, R_ARM_IDXS, arm_fk_full
from prim_balance_reflex import balance_reflex, squat_manifold
from prim_bimanual import Bimanual
from prim_blade import blade_axes, blade_ik_step
from prim_mass import mass_offset
from prim_spec import DT, HALF_PI, clamp, quat_to_axes

REACH = 0.43                                                    # pelvis to object along the heading
LEG = (-2.317, -0.005, -0.037, 2.153, -0.436, -0.036)            # left leg in the squat, right leg mirrored
WAIST = 0.40
ARM = (-1.822, 0.395, -1.315, 1.100, 1.429, -0.258, -0.176)              # left arm at the object
PRE = (-1.628, 0.497, -1.356, 1.179, 1.468, -0.163, 0.057)     # left arm just behind the object, hands apart
MIR = (1.0, -1.0, -1.0, 1.0, -1.0, 1.0, -1.0)
EDGE = (0.195, 0.015, 0.029)                                     # back of the index finger (hand centre = the gap between the fingers) in the left wrist frame
POSE = dict(T=2.6, tc=0.035, sq=0.012, tc2=1.4, ti=0.5, fk=4.0, toe=0.25, yo=0.012, open=0.06, zt=0.012, pit=1.15, wd=0.10, wl=-0.10, back=0.02, zo=0.07, rise=2.8, hw=0.018, cp=0.6, lb=0.03, tl=1.0, lean=0.6, th=(-1.0, 0.0, 0.0), cf=0.48, cz=0.0, kp=3.0, lock=1, reach=REACH, sq2=0.0, tq=0.5, tw=0.8, psp=0.0, psr=0.0, pel=0.0, mf=1.0, ez=0.029, ezr=None, ko=0.0, drag=0, dx=0.0, dy=0.030, dz=0.022, dp=1.35, dl=0.09, rk=0.03, pf=0, ec=9.0, bb=0.0, bz=0.05, tb=1.2, es=0.0, ds=0.005, dr=0.02,
            place=0, py=-0.55, pb=-0.80, pz=1.07, pd=1.02, pw=0.25, spr=0.10, tf=0.9, crate=0.012, b0=0.8, b1=2.4, sqz=0.025, flex=0.9, tcu=0.02, ak=3.0, cki=0.0, ckp=0.5, px=0.0, yw=0.0, dr2=1.5708, fz=0.029, sx=0.0, two=0, rg=0.016, hz=0.055, ov=-0.07, tp=1.3, dst=0.006, shove=0, sz=0.16, sp=0.5, sw2=0.09, so=0.12, ht=0.0, calm=0.3)
EZ = {"left": 0.029, "right": 0.029}      # which part of each hand meets the object: .029 = crown of the index finger, 0 = the gap between the fingers
# qualified settings (finding.floor_clamp_39pct, finding.floor_drag): FloorClamp(robot, pose=CLAMP | DRAG | dict(CLAMP, **DRAW))
_ENTRY = dict(wl=-0.3, tl=1.2, tw=1.6, rise=2.4, psp=-0.25, psr=0.15)
CLAMP = dict(_ENTRY, pit=1.5, toe=0.28, sq2=0.01, zt=0.026, reach=0.38, ko=4, yo=0.005)
DRAG = dict(_ENTRY, drag=1, pel=-0.3, reach=0.45, ec=1.42, pf=1, dy=0.03, dp=1.35, dl=0.16, tp=2.2, dst=0.0015)      # stand DRAG_DX to the right of the object: at the midline the upper arm jams on the torso
SHOVE = dict(_ENTRY, shove=1)                                      # close a low drawer: the palms end about .62 in front of the stance
DRAG_DX = 0.13
NUDGE = dict(DRAG, dl=0.0, dx=-0.065, sx=0.18, ov=-0.14, ht=0.5, dst=0.003, dy=0.02, dp=1.2)      # sideways out from under a low handle; stand NUDGE_DX to the right
NUDGE_DX = 0.16
WALL = dict(DRAG, dl=0.20, sx=0.05)
WALL_YAW = 2.5
DRAW = dict(bb=0.09)                                             # experimental: pull the held object towards the chest before rising
SIDES = (("left", L_ARM_IDXS, 1.0), ("right", R_ARM_IDXS, -1.0))


def smooth(v):
    v = clamp(v, 0.0, 1.0)
    return v * v * (3.0 - 2.0 * v)


def mirror(a):
    return tuple(m * v for m, v in zip(MIR, a))


REST = {"left": ARM, "right": mirror(ARM)}


class Vice:
    """Both hands as one tool: put the midpoint between the finger pads at a world point, `gap` apart, pointing `pitch` below the heading."""

    def __init__(self, robot):
        self.robot = robot
        self.reset()

    rest_k, toe = 0.03, 0.33

    def reset(self, q=None):
        self.rest = REST
        self.ik, self.trim, self.err = (list(q) if q is not None else None), [0.0] * 14, 9.0

    def step(self, q, qn, b, mid, gap, yaw, pitch, integrate=True, rate=0.006):
        pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
        for k in (12, 13, 14):
            self.ik[k] = qn[k]
        ct, st = math.cos(self.toe), math.sin(self.toe)
        lx, ly, self.err = -math.sin(yaw), math.cos(yaw), 0.0
        for i, (side, idx, s) in enumerate(SIDES):
            f, l, z = blade_axes(yaw, pitch)
            A = (tuple(ct * a - s * st * c for a, c in zip(f, l)), tuple(-ct * c - s * st * a for a, c in zip(f, l)), tuple(-a for a in z))   # toed in: the plates narrow towards the floor
            o = (L_TIP_OFFSET[0] - EDGE[0], s * (L_TIP_OFFSET[1] - EDGE[1]), -EZ[side])
            at = (mid[0] + 0.5 * s * gap * lx, mid[1] + 0.5 * s * gap * ly, mid[2])
            tip = [at[k] + sum(o[j] * A[j][k] for j in range(3)) for k in range(3)]
            for _ in range(2):
                e = blade_ik_step(self.ik, side, pp, pq, tip, A, self.robot.q_min, self.q_max, step=rate, rest_k=self.rest_k, rest=self.rest[side])[0]
            self.err = max(self.err, e)
            for k, j in enumerate(idx):
                if integrate:
                    self.trim[7 * i + k] = clamp(self.trim[7 * i + k] + 0.008 * (self.ik[j] - qn[j]), -0.3, 0.3)
                q[j] = self.ik[j] + self.trim[7 * i + k]


def edge_mid(qn, b):
    """World midpoint and distance of the two finger pads (measured)."""
    pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
    l, r = (arm_fk_full(qn, side, pp, pq, (EDGE[0], s * EDGE[1], EZ[side]))[0] for side, _, s in SIDES)
    return tuple(0.5 * (l[k] + r[k]) for k in range(3)), math.dist(l, r)


class FloorClamp:
    def __init__(self, robot, pose=None):
        self.robot, self.p, self.vice = robot, dict(POSE, **(pose or {})), Vice(robot)
        kp, kd = list(robot.kp_bal), list(robot.kd_bal)
        for j in L_ARM_IDXS + R_ARM_IDXS:
            kp[j], kd[j] = self.p["kp"] * kp[j], math.sqrt(self.p["kp"]) * kd[j]
        for j in range(29, 43):
            kp[j], kd[j] = 4.0, 0.3          # the plates must not fold
        EZ["left"], EZ["right"] = self.p["ez"], self.p["ez"] if self.p["ezr"] is None else self.p["ezr"]
        self.q_max = list(robot.q_max)             # an elbow past straight (1.45) bends the wrong way: keep the IK out of that branch
        for j in (L_ARM_IDXS[3], R_ARM_IDXS[3]):
            self.q_max[j] = min(self.q_max[j], self.p["ec"])
        self.vice.q_max = self.q_max
        self.kp, self.kd = kp, kd
        self.vice.toe = self.p["toe"]
        T, p0 = self.p["T"], self.p
        self.t_ready = 0.3 + T + 0.2
        self.t_down = self.t_ready + 0.5
        self.t_close = self.t_down + 0.9
        self.t_lift = self.t_close + p0["tc2"]
        if p0["drag"] or p0["shove"]:
            self.t_lift = self.t_ready + 2.1 + p0["ht"] + p0["tp"]
        self.t_end = self.t_lift + self.p["tl"] + self.p["rise"] + 0.6
        self.t_up = self.t_lift + p0["tl"]
        self.t_fwd = self.t_up + p0["rise"]
        self.t_dn = self.t_fwd + p0["tf"]
        self.t_open = self.t_dn + 0.35
        self.t_back = self.t_open + 0.35
        self.t_fold = self.t_back + 0.9
        if p0["place"]:
            self.t_end = self.t_fold + 1.3
        self.t_calm = self.t_end
        self.t_end += p0["calm"]
        self.bi = Bimanual(robot)
        self.reset()

    def reset(self):
        self.t, self.arm0, self.yaw, self.gap, self.pin, self.hold = 0.0, None, None, 0.0, None, None
        self.wi, self.fix, self.pullq, self.draw = 0.0, [0.0, 0.0, 0.0], None, None
        self.ref = self.mid0 = self.fold0 = None
        self.ci = 0.0
        self.fixes = ([0.0] * 3, [0.0] * 3)
        self.kp0 = (self.kp[4], self.kd[4])
        self.vice.reset()

    @property
    def done(self):
        return self.t >= self.t_end

    def aiming(self):
        return self.t < self.t_ready

    def step(self, state, q_cmd, xy):
        p, t, R = self.p, self.t, self.robot
        self.t += DT
        d, b, qn = state["derived"], state["body"], state["motors"]["q"]
        u = smooth((t - 0.3) / p["T"]) if t < self.t_lift else smooth(1.0 - (t - self.t_lift - p["tl"]) / p["rise"])
        s0 = 0.164
        s = 0.92 + (s0 - 0.92) * u
        q, qs = squat_manifold(R, s, tuck_arms=True), squat_manifold(R, s0)
        for k in range(6):
            q[k] += u * (LEG[k] - qs[k])
            q[6 + k] += u * (LEG[k] * (-1.0 if k in (1, 2, 5) else 1.0) - qs[6 + k])
        wt = WAIST + p["wd"] * smooth((t - self.t_down) / 0.8) + (p["wl"] - p["wd"]) * smooth((t - self.t_lift - (p["tb"] if p["bb"] else 0.0)) / p["tw"])   # the waist is the eighth reach joint
        q[14] += u * (wt - qs[14])
        if p["place"]:
            q[12] -= p["yw"] * smooth((t - self.t_fwd) / p["tf"]) * (1.0 - smooth((t - self.t_back) / 0.9))
            q[14] += p["pw"] * smooth((t - self.t_fwd + 0.3) / 0.9) * (1.0 - smooth((t - self.t_back) / 1.2))
        self.wi = clamp(self.wi + 0.006 * (q[14] - qn[14]), -0.5, 0.2) if u > 0.3 else self.wi * 0.996   # it sags .2 rad under the torso
        wi = self.wi
        ax, mo = d["axes"], mass_offset(qn, b, d["axes"])
        n = math.hypot(ax[0][0], ax[0][1])
        fx, fy = ax[0][0] / n, ax[0][1] / n
        cx = b["pelvis_pos"][0] + mo[0] - 0.5 * (b["l_foot"][0] + b["r_foot"][0])
        cy = b["pelvis_pos"][1] + mo[1] - 0.5 * (b["l_foot"][1] + b["r_foot"][1])
        w = smooth(t / 0.5)
        dd = dict(d)
        dd["rel_fwd"] += w * (cx * fx + cy * fy - p["tc"] + (p["tcu"] * smooth((t - self.t_up) / 1.0) if not p["shove"] else 0.0) - d["rel_fwd"])
        dd["rel_fwd"] -= 0.61 * p["lean"] * u        # the reflex holds pitch 0: give it the pitch of the posture as reference
        if not p["shove"] and t >= self.t_up:         # two raised arms load the ankles: stiffer, and an integral on the balance point
            e, v = dd["rel_fwd"], smooth((t - self.t_up) / 0.5)
            self.ci = clamp(self.ci + p["cki"] * DT * e, -0.15, 0.15) if u < 0.6 else self.ci
            dd["rel_fwd"] += (self.ci + p["ckp"] * e) * (1.0 - smooth((t - self.t_fold) / 1.2))
            for j in (4, 10):
                self.kp[j], self.kd[j] = self.kp0[0] * (1.0 + v * (p["ak"] - 1.0)), self.kp0[1] * math.sqrt(1.0 + v * (p["ak"] - 1.0))
        self.com = (cx * fx + cy * fy, dd["rel_fwd"])
        dd["rel_left"] += w * (cy * fx - cx * fy - d["rel_left"])
        q = balance_reflex(R, q, b, dd, squat_s=s)
        q[14] += wi
        self._arms(q, qn, q_cmd, b, xy, fx, fy)
        if t >= self.t_close:              # stiff only once closed: stiff fingers landing on the floor tip the squat over
            for j in range(29, 43):
                self.kp[j] = 4.0 + (p["fk"] - 4.0) * smooth((t - self.t_close) / 0.6)
        v = smooth(t / 0.5)
        for k in range(3):                # thumbs out of the way of the knees
            q[29 + k], q[36 + k] = v * p["th"][k], -v * p["th"][k]
        for k, a in ((3, -1.35), (4, -1.5)):   # middle fingers fold away outside
            w = smooth((t - self.t_ready) / 0.4)     # not earlier: folded they catch the thighs on the way down
            q[29 + k], q[36 + k] = w * a * (p["mf"] if EZ["left"] > 0.015 else 0.0), -w * a * (p["mf"] if EZ["right"] > 0.015 else 0.0)
        return R.slew(q_cmd, q, max_rate=3.8), self.kp, self.kd

    def _arms(self, q, qn, q_cmd, b, xy, fx, fy):
        p, t = self.p, self.t
        idx = L_ARM_IDXS + R_ARM_IDXS
        if self.arm0 is None:
            self.arm0 = [q_cmd[j] for j in idx]
            self.arm0h = list(self.arm0)
        if t < self.t_ready:              # arms forward over the knees while sinking
            v = smooth((t - 0.5) / (0.8 * p["T"]))
            pre = (PRE[0] + p["psp"], PRE[1] + p["psr"], PRE[2], PRE[3] + p["pel"]) + PRE[4:]
            for k, j in enumerate(idx):
                q[j] = self.arm0[k] + v * ((pre + mirror(pre))[k] - self.arm0[k])
            return
        if self.yaw is None:
            self.yaw = math.atan2(fy, fx)
            seed = list(q_cmd)
            for j, v in zip(idx, PRE + mirror(PRE)):
                seed[j] = v
            self.vice.reset(seed)
            self.arm0 = [q_cmd[j] for j in idx]
        if p["shove"]:
            return self._shove(q, qn, q_cmd, b, xy, fx, fy)
        if p["drag"]:
            return self._drag(q, qn, q_cmd, b, xy, fx, fy)
        wide, shut = 2.0 * (p["hw"] + p["open"]), 2.0 * (p["hw"] - p["sq"])
        if t >= self.t_close and self.vice.rest is REST:      # a held object: the elbows stay on the branch they gripped with
            self.vice.rest = {side: tuple(self.vice.ik[j] for j in ix) for side, ix, _ in SIDES}
        if t >= self.t_lift - p["tq"] and p["lock"]:   # closed: both arms are one rigid tool, waist and legs lift it (IK leaves the straight-arm singularity one arm first and opens the hands)
            if self.hold is None:
                self.hold = {j: q_cmd[j] for j in idx}
                self.press = self._press(qn, b) if p["sq2"] else {}
            v = smooth((t - self.t_lift + p["tq"]) / max(0.05, 0.8 * p["tq"]))
            for j, h in self.hold.items():
                q[j] = h + v * self.press.get(j, 0.0)
            if p["place"] and t >= self.t_up:
                return self._carry(q, qn, q_cmd, b, fx, fy)
            if p["bb"] and t >= self.t_lift:
                self._draw_in(q, qn, b, fx, fy)
            return
        if t < self.t_lift + self.p["tl"]:
            v, z = smooth((t - self.t_ready) / 0.5), smooth((t - self.t_down) / 0.8)
            c, up = smooth((t - self.t_close) / 0.5), smooth((t - self.t_lift) / p["tl"])
            bk = p["back"] * (1.0 - z) - p["yo"] * z     # come in low from behind: door handles hang above the far side
            bk += p["lb"] * up
            over = (xy[0] - bk * fx, xy[1] - bk * fy, p["zo"])
            mid = list(over)
            mid[2] += z * (p["zt"] - over[2]) + 0.08 * up
            self.gap = wide + c * (shut - wide)
            self.pin = list(mid)
            if p["ko"] and t > self.t_down:        # close the loop on where the pads really are
                m = edge_mid(qn, b)[0]
                for k in range(3):
                    self.fix[k] = clamp(self.fix[k] + p["ko"] * DT * (mid[k] - m[k]), -0.035, 0.035)
                    mid[k] += self.fix[k]
            self.vice.step(q, qn, b, mid, self.gap, self.yaw, p["pit"], integrate=self.t_ready + 0.3 < t < self.t_close + p["ti"])
            for k, j in enumerate(idx):
                q[j] = self.arm0[k] + v * (q[j] - self.arm0[k])
            return
        r = smooth((t - self.t_lift - p["tl"]) / p["rise"])     # into the carry place in front of the chest while the legs stretch
        pp = b["pelvis_pos"]
        fwd0, z0 = self.pin[0] * fx + self.pin[1] * fy - pp[0] * fx - pp[1] * fy, self.pin[2]
        lat = (self.pin[0] - pp[0]) * -fy + (self.pin[1] - pp[1]) * fx
        f, l = fwd0 + r * (p["cf"] - fwd0), lat * (1.0 - r)
        zc = max(z0, z0 + r * (pp[2] + p["cz"] - z0))
        yaw = self.yaw + r * ((math.atan2(fy, fx) - self.yaw + math.pi) % (2.0 * math.pi) - math.pi)
        self.vice.step(q, qn, b, (pp[0] + f * fx - l * fy, pp[1] + f * fy + l * fx, zc), self.gap, yaw, p["pit"] + r * (p["cp"] - p["pit"]), integrate=False, rate=0.01)
        self.hold = {j: q[j] for j in idx}

    def _drag(self, q, qn, q_cmd, b, xy, fx, fy):
        """Index fingers down behind the object (between it and the furniture), then pull it towards the feet. two=1: both hands, side by side = a rake."""
        p, rel, sides = self.p, self.t - self.t_ready, SIDES if self.p["two"] else SIDES[:1]
        for k, j in enumerate(R_ARM_IDXS):
            q[j] = self.arm0[7 + k]
        if self.t >= self.t_lift:
            if self.hold is None:
                self.hold = {j: q_cmd[j] for j in L_ARM_IDXS + R_ARM_IDXS}
            v = smooth((self.t - self.t_lift) / 0.6)
            for i, (_, idx, _) in enumerate(sides):
                for k, j in enumerate(idx):
                    q[j] = self.hold[j] + v * (self.arm0[7 * i + k] - self.hold[j])
            return
        h = p["ht"]                                                 # hover behind the furniture handles until the hand is in line
        dn, pull = smooth((rel - 1.25 - h) / 0.6), smooth((rel - 1.9 - h) / p["tp"])
        pp, pq, ik = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"]), self.vice.ik
        if rel > 1.9 + h and p["pf"] and self.pullq is None:
            self.pullq = {side: tuple(ik[j] for j in idx) for side, idx, _ in sides}      # stay on this elbow branch while pulling
        for k in (12, 13, 14):
            ik[k] = qn[k]
        fwd, self.vice.err = p["dy"] + (1.0 - smooth((rel - 0.8 - h) / 0.45)) * p["ov"] - pull * p["dl"], 0.0
        for i, (side, idx, s) in enumerate(sides):
            lat = p["dx"] + pull * p["sx"] - (s * p["rg"] if p["two"] else 0.0)              # > 0 = towards the right hand
            mid = [xy[0] + fwd * fx + lat * fy, xy[1] + fwd * fy - lat * fx, p["dz"] + p["hz"] * (1.0 - dn)]
            f, l, z = blade_axes(self.yaw, p["dp"], s * p["dr2"])
            off = (0.205, s * 0.005, p["fz"])                      # middle of the index finger tip
            fix = self.fixes[i]
            if rel > 0.6:
                m = arm_fk_full(qn, side, pp, pq, off)[0]
                for k in range(3):
                    fix[k] = clamp(fix[k] + 4.0 * DT * (mid[k] - m[k]), -0.04, 0.04)
            o = (L_TIP_OFFSET[0] - off[0], s * L_TIP_OFFSET[1] - off[1], -off[2])
            tip = [mid[k] + fix[k] + o[0] * f[k] + o[1] * l[k] + o[2] * z[k] for k in range(3)]
            rest = self.pullq[side] if self.pullq else PRE if side == "left" else mirror(PRE)
            for _ in range(2):
                e = blade_ik_step(ik, side, pp, pq, tip, (f, l, z), self.robot.q_min, self.q_max, step=p["dst"] if rel > 1.9 + h else 0.006, rest_k=p["rk"], rest=rest)[0]
            self.vice.err = max(self.vice.err, e)
            v = smooth(rel / 0.7)
            for k, j in enumerate(idx):
                q[j] = self.arm0[7 * i + k] + v * (ik[j] - self.arm0[7 * i + k])

    def _shove(self, q, qn, q_cmd, b, xy, fx, fy):
        """Both palms push a low open drawer shut: from where the hands are to the front plane xy (heading +y)."""
        p, rel = self.p, self.t - self.t_ready
        pp, pq, ik = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"]), self.vice.ik
        for k in (12, 13, 14):
            ik[k] = qn[k]
        back = self.t >= self.t_lift
        if back and self.hold is None:
            self.hold = {j: q_cmd[j] for j in L_ARM_IDXS + R_ARM_IDXS}
        for i, (side, idx, s) in enumerate(SIDES):
            if back:
                v = smooth((self.t - self.t_lift) / 0.8)
                for k, j in enumerate(idx):
                    q[j] = self.hold[j] + v * (self.arm0[7 * i + k] - self.hold[j])
                continue
            f, l, z = blade_axes(self.yaw, p["sp"])
            off = (p["so"], 0.0, 0.0)
            if self.draw is None or side not in self.draw:
                self.draw = dict(self.draw or {}, **{side: arm_fk_full(qn, side, pp, pq, off)[0]})
            h, u, w = self.draw[side], smooth(rel / 0.6), smooth((rel - 0.5) / 2.2)
            y0 = h[1] - 0.04
            at = (xy[0] - s * p["sw2"], h[1] + u * (y0 - h[1]) + w * (xy[1] - y0), h[2] + u * (p["sz"] - h[2]))
            o = (L_TIP_OFFSET[0] - off[0], s * L_TIP_OFFSET[1], 0.0)
            tip = [at[k] + o[0] * f[k] + o[1] * l[k] for k in range(3)]
            for _ in range(2):
                blade_ik_step(ik, side, pp, pq, tip, (f, l, z), self.robot.q_min, self.q_max, step=0.004, rest_k=0.03, rest=PRE if side == "left" else mirror(PRE))
            v = smooth(rel / 0.6)
            for k, j in enumerate(idx):
                q[j] = self.arm0[7 * i + k] + v * (ik[j] - self.arm0[7 * i + k])

    def _draw_in(self, q, qn, b, fx, fy):
        """Holding: move both hands together up and towards the chest (furniture hangs over the far side), then ride along frozen."""
        p, t = self.p, self.t
        ex = [L_ARM_IDXS[3], R_ARM_IDXS[3]]
        if self.draw is None:
            pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
            ik = list(q)
            for k in (12, 13, 14):
                ik[k] = qn[k]
            at = {side: arm_fk_full(ik, side, pp, pq, L_TIP_OFFSET if side == "left" else (L_TIP_OFFSET[0], -L_TIP_OFFSET[1], L_TIP_OFFSET[2]))[:2] for side, _, _ in SIDES}
            lim = list(self.robot.q_max)
            for j in ex:
                lim[j] = min(lim[j], ik[j] + p["es"])      # the elbow may only bend, never pass through straight
            self.draw = (ik, {k: (v[0], quat_to_axes(v[1])) for k, v in at.items()}, lim, {side: tuple(ik[j] for j in ix) for side, ix, _ in SIDES})
        ik, at, lim, rest = self.draw
        if t < self.t_lift + p["tb"] + 0.2:
            u = smooth((t - self.t_lift) / p["tb"])
            pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
            for k in (12, 13, 14):
                ik[k] = qn[k]
            for side, ix, _ in SIDES:
                (x, y, z), A = at[side]
                tip = (x - p["bb"] * u * fx, y - p["bb"] * u * fy, z + p["bz"] * min(1.0, 2.0 * u))
                for _ in range(2):
                    blade_ik_step(ik, side, pp, pq, tip, A, self.robot.q_min, lim, step=p["ds"], rest_k=p["dr"], rest=rest[side])
        for j in L_ARM_IDXS + R_ARM_IDXS:
            q[j] = ik[j]

    def _carry(self, q, qn, q_cmd, b, fx, fy):
        """Holding: the closed chain takes the object up in front of the furniture, over the worktop (heading +y), lets go and folds back."""
        p, t = self.p, self.t
        pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
        idx = L_ARM_IDXS + R_ARM_IDXS
        if self.ref is None:
            self.ref = [q[j] if j in self.hold else qn[j] for j in range(43)]
            self.mid0 = self.bi.grip(self.ref, pp, pq)
            self.ref0 = list(self.ref)
        if t >= self.t_fold:
            if self.fold0 is None:
                self.fold0 = [q_cmd[j] for j in idx]
            v = smooth((t - self.t_fold) / 1.2)
            for k, j in enumerate(idx):
                q[j] = self.fold0[k] + v * (self.arm0h[k] - self.fold0[k])
            return
        for k in (12, 13, 14):
            self.ref[k] = qn[k]
        up, fw, dn, op, bk = smooth((t - self.t_up) / (p["rise"] + 0.1)), smooth((t - self.t_fwd) / p["tf"]), smooth((t - self.t_dn) / 0.35), smooth((t - self.t_open) / 0.35), smooth((t - self.t_back) / 0.9)
        x0, y0, z0 = self.mid0
        yb = min(y0, p["pb"])
        y = y0 + min(1.0, 2.0 * up) * (yb - y0) + (fw - bk) * (p["py"] - yb)
        z = z0 + up * (p["pz"] - z0) + (dn - min(1.0, 2.0 * bk)) * (p["pd"] - p["pz"])
        tgt = (x0 + p["px"] * (fw - bk), y, z)
        self.bi.flex = p["flex"] if t > self.t_up + p["b0"] else None
        w = smooth((t - self.t_up - p["b0"]) / (p["b1"] - p["b0"]))
        if w < 1.0:                       # the arms ride along with the rising body first, then take over the world path
            for k in (12, 13, 14):
                self.ref0[k] = qn[k]
            fl, fr = self.bi._fk(self.ref0, pp, pq)
            tgt = tuple((1.0 - w) * 0.5 * (a + c) + w * v for a, c, v in zip(fl[0], fr[0], tgt))
        self.gerr = self.bi.step(self.ref, pp, pq, tgt, spread=p["spr"] * op - p["sqz"] * smooth((t - self.t_up) / 0.4), rate=p["crate"])
        for j in idx:
            q[j] = self.ref[j]

    def _press(self, qn, b):
        """Joint offsets that push both finger pads `sq2` further together from the pose they have now."""
        pp, pq = tuple(b["pelvis_pos"]), tuple(b["pelvis_quat"])
        ik, at = list(qn), {}
        for side, _, s in SIDES:
            at[side] = arm_fk_full(qn, side, pp, pq, L_TIP_OFFSET if side == "left" else (L_TIP_OFFSET[0], -L_TIP_OFFSET[1], L_TIP_OFFSET[2]))[:2]
        lx, ly, n = -math.sin(self.yaw), math.cos(self.yaw), {}
        for side, ix, s in SIDES:
            p0, r = at[side]
            tip = (p0[0] - s * self.p["sq2"] * lx, p0[1] - s * self.p["sq2"] * ly, p0[2])
            A = quat_to_axes(r)
            for _ in range(12):
                blade_ik_step(ik, side, pp, pq, tip, A, self.robot.q_min, self.q_max, step=0.05, rest_k=0.0)
            for j in ix:
                n[j] = clamp(ik[j] - qn[j], -0.2, 0.2)
        return n

    def carry_q(self):
        return dict(self.hold)
