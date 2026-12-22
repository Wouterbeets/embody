"""Layer 0 online SIGReg JEPA latent world-model observer (zero blocking at 500 Hz)."""
import os
from pathlib import Path

from prim_spec import (
    L_ANK_P, L_ELB, L_HIP_P, L_HIP_R, L_KNEE, L_SH_P, L_SH_R,
    R_ANK_P, R_ELB, R_HIP_P, R_HIP_R, R_KNEE, R_SH_P, R_SH_R, WAIST_P,
)

try:
    from jepa_predict import Predictor
except Exception:
    Predictor = None

JEPA_PATH = Path(os.environ.get("SELF_HOME", "/state")) / "jepa.bin"


class JepaObserver:
    """Async SIGReg LeJEPA dynamics learner with prequential honesty stats."""

    def __init__(self):
        self.model = None
        self.async_on = False
        self.prev_obs = None
        self.prev_act = None
        self.prev_z_hat = None
        self.prev_seq = -1
        self.last_stats = {}
        self.voe = 0.0
        self.voe_ewma = 0.10
        self.surprise = 0.0
        self.ticks = 0
        if Predictor is not None:
            try:
                self.model = Predictor(obs_dim=32, act_dim=8, z_dim=16, hid=32, cap=8192, seed=42)
                if JEPA_PATH.exists():
                    self.model.load(str(JEPA_PATH))
            except Exception:
                self.model = None

    def _obs(self, state, d):
        b, q, dq = state["body"], state["motors"]["q"], state["motors"]["dq"]
        x_fwd, y_left, z_up = d["axes"]
        p, v, av, fn = b["pelvis_pos"], b["pelvis_vel"], b["pelvis_angvel"], b["foot_fn"]
        return [
            p[2], x_fwd[2], y_left[2], z_up[2],
            v[0], v[1], v[2], av[0] * 0.2, av[1] * 0.2, av[2] * 0.2,
            d["rel_fwd"], d["rel_left"], fn[0] / 200.0, fn[1] / 200.0,
            b["l_foot"][2], b["r_foot"][2], b["l_hand"][2], b["r_hand"][2],
            0.5 * (q[L_HIP_P] + q[R_HIP_P]), 0.5 * (q[L_KNEE] + q[R_KNEE]),
            0.5 * (q[L_ANK_P] + q[R_ANK_P]), q[WAIST_P],
            0.5 * (q[L_SH_P] + q[R_SH_P]), 0.5 * (q[L_ELB] + q[R_ELB]),
            0.5 * (q[L_HIP_R] - q[R_HIP_R]),
            0.05 * (dq[L_HIP_P] + dq[R_HIP_P]), 0.05 * (dq[L_KNEE] + dq[R_KNEE]),
            0.05 * (dq[L_ANK_P] + dq[R_ANK_P]), 0.1 * dq[WAIST_P],
            0.05 * (dq[L_SH_P] + dq[R_SH_P]), 0.05 * (dq[L_ELB] + dq[R_ELB]),
            0.05 * (dq[L_HIP_R] - dq[R_HIP_R]),
        ]

    def _act(self, q):
        return [
            0.5 * (q[L_HIP_P] + q[R_HIP_P]) / 2.5, 0.5 * (q[L_KNEE] + q[R_KNEE]) / 2.8,
            0.5 * (q[L_ANK_P] + q[R_ANK_P]) / 0.9, q[WAIST_P] / 0.5,
            0.5 * (q[L_SH_P] + q[R_SH_P]) / 2.8, 0.5 * (q[L_SH_R] - q[R_SH_R]) / 1.5,
            0.5 * (q[L_ELB] + q[R_ELB]) / 1.6, 0.5 * (q[L_HIP_R] - q[R_HIP_R]) / 0.5,
        ]

    def update(self, state, derived, q_cmd):
        self.ticks += 1
        if self.model is None or (self.ticks % 10) != 0:
            return
        if not self.async_on and self.ticks >= 50:
            self.model.start_async(batch_size=32, lr=2e-3, sigreg_lambda=0.05, sleep_us=2500)
            self.async_on = True
        cur = self._obs(state, derived)
        seq = int((state.get("applied") or {}).get("cmd_seq", 0))
        valid = bool(state["body"].get("valid", True))
        if self.prev_obs is not None and self.prev_act is not None and seq > self.prev_seq:
            self.last_stats = self.model.learn(self.prev_obs, self.prev_act, cur, valid=valid)
            # Prequential VoE surprise (only trusted when competence & action_gain are positive)
            if valid and self.prev_z_hat is not None:
                z_cur = self.model.encode(cur)
                voe = sum((self.prev_z_hat[i] - z_cur[i]) ** 2 for i in range(len(z_cur)))
                self.voe = voe
                self.voe_ewma = 0.95 * self.voe_ewma + 0.05 * voe
                comp = float(self.last_stats.get("competence", 0.0))
                ag = float(self.last_stats.get("action_gain", 0.0))
                self.surprise = (voe / max(self.voe_ewma, 0.05)) if (comp > 0.20 and ag > 0.25) else 0.0
        self.prev_obs, self.prev_seq = cur, seq
        if q_cmd is not None:
            self.prev_act = self._act(q_cmd)
            try:
                self.prev_z_hat = self.model.predict(self.model.encode(cur), self.prev_act)
            except Exception:
                self.prev_z_hat = None

    def save(self):
        if self.model is not None and self.async_on:
            try:
                self.model.save(str(JEPA_PATH))
            except Exception:
                pass

    def close(self):
        if self.model is not None:
            try:
                self.model.stop_async()
                if self.ticks > 50:
                    self.model.save(str(JEPA_PATH))
                self.model.close()
            except Exception:
                pass
            self.model = None
