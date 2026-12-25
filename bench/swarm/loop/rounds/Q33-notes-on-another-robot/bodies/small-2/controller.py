import numpy as np

# Balance-only controller: holds a standing pose with joint PD and ankle pitch feedback.
# It does not walk; it is here as the stable fallback entry.
TMAX = np.array([60, 95, 240, 240, 190, 120] * 2, dtype=float)
Q0 = np.array([0.0, -0.12, 0.24, -0.12, 0.0, 0.0] * 2)
KP = np.array([150, 200, 300, 300, 250, 150] * 2, dtype=float)
KD = np.array([8, 10, 14, 14, 12, 8] * 2, dtype=float)
KB = 2.0     # ankle pitch per rad of body pitch (both ankles)
KBD = 0.2    # ankle pitch per rad/s of body pitch rate


class Controller:
    def __init__(self):
        self.note = []

    def act(self, state):
        q = np.asarray(state["q"], dtype=float)
        dq = np.asarray(state["dq"], dtype=float)
        bal = KB * float(state["pitch"]) + KBD * float(state["wy"])
        qd = Q0.copy()
        qd[1] += bal
        qd[7] += bal
        tau = KP * (qd - q) - KD * dq
        return list(np.clip(tau / TMAX, -1, 1))
