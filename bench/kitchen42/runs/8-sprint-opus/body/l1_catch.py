"""L1: always-on capture-point fall detector and involuntary capture-step reflex, outside the bet arbitration (500 Hz)."""
import json
import math
from pathlib import Path

from l0_balance import balance_reflex, squat_manifold
from l0_com import hull_margin, mass_offset
from l0_spec import DT, clamp
from l1_gait import WalkPrim

OMEGA = 3.797
HEEL, TOE, SOLE_W = -0.05, 0.12, 0.03
FOOT_LOADED = 15.0

GATES = {
    "stand": {"margin": 0.011, "tilt": 0.185, "ticks": 3},
    "stop": {"margin": 0.100, "tilt": 0.400, "ticks": 5},
    "gait": {"margin": 0.125, "tilt": 0.620, "ticks": 8},
    "transit": {"margin": 9.0, "tilt": 9.0, "ticks": 8, "up": 0.93},   # the walker IS a capture gait (flight phases, +-2 rad/s ripple): real tilt only
    "reach": {"margin": 0.060, "tilt": 0.620, "ticks": 5, "v_out": 0.45},
}
CONTEXT = {
    "balance_stand": "stand", "unhook_arms": "stand", "micro_stop": "stop", "step_stop": "gait",
    "nav_walk": "transit", "nav_run": None, "micro_align": "gait", "safe_hold": None, "safe_damp": None, "squat_rise": None,
}
SETTINGS = {
    "tilt_lead": 0.16, "min_steps": 2, "calm_tilt": 0.181, "calm_v": 0.248, "lat_pick": 0.650,
    "settle_s": 0.45, "settle_v": 0.16, "settle_max": 2.5, "re_margin": 0.02, "re_tilt": 0.24, "re_after": 0.12,
    "squat": 0.92, "refractory_s": 0.60, "refractory_x": 1.8,
}
GAIT = {
    "T": 0.13413, "z_lift": 0.11943, "h_walk": 0.59862, "k_cp_x": 0.65608, "k_cp_px": 0.08035,
    "k_cp_y": 1.34191, "k_cp_ry": 0.97578, "half_w": -0.00744, "st_ext": 0.02863, "fy_lim": 0.20443,
    "fx_hi": 0.24475, "fx_lo": 0.18168, "v_a": 0.36167, "k_p": 0.82415, "k_pv": 0.13627,
    "k_cx": 1.50775, "k_vx": 0.62744, "k_r": 0.51497, "k_rv": 0.06358, "k_cy": 1.62769,
    "k_vy": 0.51322, "hp_g": 0.78292, "wp_g": -0.02512, "wr_g": -0.65609, "slew": 17.18075,
    "kd_leg": 1.26228, "kp_ank": 6.7854, "sp_g": 0.71196, "cx_ref": 0.00234, "pitch_ref": -0.00341,
    "sw_e": 0.81824, "td": 0.66909, "sep": 0.04241,
}


GIVE_UP, MUTE = 5.0, 8.0     # s


class CatchReflex:
    """Fall detector plus capture stepping; each swing is clock-bounded, so a blocked foot is abandoned within one step."""

    ID = "step_catch"

    def __init__(self, robot, params=None):
        params = dict(params or {})
        self.robot = robot
        self.gates = {k: dict(v, **params.get("gates", {}).get(k, {})) for k, v in GATES.items()}
        self.p = dict(SETTINGS, **{k: v for k, v in params.items() if k in SETTINGS})
        walk = json.loads(Path(__file__).with_name("loco_params.json").read_text(encoding="utf-8"))["walk"]
        self.gait = WalkPrim(robot, {**walk, **GAIT, **params.get("g", {})})
        self.enabled = True
        self.count = 0
        self.task_ids = frozenset()
        self.offset = None
        self.vo = [0.0, 0.0]
        self.refractory = self.mute = 0.0
        self.reset()

    def reset(self):
        self.mode = None
        self.t = self.age = 0.0
        self.steps = self.hot = 0

    @property
    def active(self):
        return self.mode is not None

    def observe(self, state, d, active_id):
        """Publish capture-point margin and predicted tilt; arm the reflex when the running context's gate is crossed."""
        body, ax = state["body"], d["axes"]
        ox, oy = mass_offset(state["motors"]["q"], body, ax)
        if self.offset is not None:
            self.vo[0] += 0.12 * ((ox - self.offset[0]) / DT - self.vo[0])
            self.vo[1] += 0.12 * ((oy - self.offset[1]) / DT - self.vo[1])
        self.offset = (ox, oy)
        v, w, fn = body["pelvis_vel"], body["pelvis_angvel"], body["foot_fn"]
        self.vel = vx, vy = v[0] + self.vo[0], v[1] + self.vo[1]
        self.xi = xi = (d["px"] + ox + vx / OMEGA, d["py"] + oy + vy / OMEGA)
        n = math.hypot(ax[0][0], ax[0][1]) or 1e-6
        self.head = fx, fy = ax[0][0] / n, ax[0][1] / n
        pts = [
            (foot[0] + a * fx - b * fy, foot[1] + a * fy + b * fx)
            for foot, f in ((body["l_foot"], fn[0]), (body["r_foot"], fn[1])) if f > FOOT_LOADED or foot[2] < 0.05
            for a in (HEEL, TOE) for b in (-SOLE_W, SOLE_W)
        ]
        self.margin, self.nx, self.ny = hull_margin(pts, *xi) if pts else (-1.0, 0.0, 0.0)
        self.v_out = vx * self.nx + vy * self.ny
        lead = self.p["tilt_lead"]
        self.pitch = -math.asin(clamp(ax[0][2], -1.0, 1.0))
        self.roll = math.asin(clamp(ax[1][2], -1.0, 1.0))
        self.tilt = math.hypot(self.pitch + lead * w[1], self.roll + lead * w[0])
        if not self.active:
            self._watch(d, active_id)
        d["cp_margin"], d["tilt_pred"], d["catch_done"] = round(self.margin, 4), round(self.tilt, 4), not self.active

    def _watch(self, d, active_id):
        self.mute = max(0.0, self.mute - DT)
        ctx = None if self.mute > 0.0 else "reach" if active_id in self.task_ids else CONTEXT.get(active_id)
        if not self.enabled or ctx is None or d["z"] < 0.58 or d["upright"] < 0.70 or d["sum_fn"] < 1.0:
            self.hot = 0
            return
        gate, wide = self.gates[ctx], 1.0
        if self.refractory > 0.0:
            self.refractory -= DT
            wide = self.p["refractory_x"]
        outside = self.margin < -wide * gate["margin"] and self.v_out > gate.get("v_out", -9.0)
        self.hot = self.hot + 1 if outside or self.tilt > wide * gate["tilt"] or d["upright"] < gate.get("up", 0.0) else 0
        if self.hot >= gate["ticks"]:
            self.mode, self.count = "start", self.count + 1

    def _pick_stance(self, body):
        """0 stands on the left foot and throws the right; sideways falls always throw the foot on the falling side."""
        fx, fy = self.head
        l, r, fn = body["l_foot"], body["r_foot"], body["foot_fn"]
        heavier = 0 if fn[0] > fn[1] else 1
        if min(fn) < FOOT_LOADED:
            return heavier
        left = self.ny * fx - self.nx * fy
        if abs(left) > self.p["lat_pick"]:
            return 1 if left > 0.0 else 0
        ahead = (l[0] - r[0]) * self.nx + (l[1] - r[1]) * self.ny
        return heavier if abs(ahead) <= 0.05 else (0 if ahead > 0.0 else 1)

    def _begin(self, body, q_cmd):
        g = self.gait
        g.reset(q_cmd)
        g.stance, g.ramp = self._pick_stance(body), 1.0
        self.mode, self.steps = "step", 0

    def _step(self, state, q_cmd):
        g, d = self.gait, state["derived"]
        was = g.stance
        q, kp, kd = g.step(state["body"], state["motors"]["q"], d["axes"][0], d["axes"][1])
        if g.stance != was:
            self.steps += 1
            if self.steps >= self.p["min_steps"] and self.tilt < self.p["calm_tilt"] and math.hypot(*self.vel) < self.p["calm_v"]:
                self.mode, self.t = "settle", 0.0
        return q, kp, kd

    def _stand(self, state, q_cmd):
        p, d = self.p, state["derived"]
        self.t += DT
        s = p["squat"]
        tgt = balance_reflex(self.robot, squat_manifold(self.robot, s, tuck_arms=True), state["body"], d, squat_s=s)
        quiet = math.hypot(*self.vel) < p["settle_v"] and d["min_fn"] > 50.0
        if self.t >= p["re_after"] and (self.margin < -p["re_margin"] or self.tilt > p["re_tilt"]):
            self.mode = "start"
        elif (self.t >= p["settle_s"] and quiet) or self.t > p["settle_max"]:
            self.refractory = p["refractory_s"]
            self.reset()
        return self.robot.slew(q_cmd, tgt, max_rate=3.8), self.robot.kp_bal, self.robot.kd_bal

    def propose(self, state, q_cmd):
        d = state["derived"]
        if self.active and (d["z"] < 0.42 or d["upright"] < 0.50):
            self.reset()
        self.age += DT
        if self.active and self.age > GIVE_UP:      # no fall lasts this long: the body is wedged and stepping only keeps it there, let the others try
            self.reset()
            self.mute = MUTE
        if not self.active:
            self.age = 0.0
            return None
        if self.mode == "start":
            self._begin(state["body"], q_cmd)
        q, kp, kd = (self._step if self.mode == "step" else self._stand)(state, q_cmd)
        return {
            "act": {"q": q, "kp": kp, "kd": kd}, "expect": {"derived.catch_done": True}, "within": 2500,
            "maintain": False, "allow_unbet": True, "want": 1.0, "channel": "rung", "skill": self.ID,
        }
