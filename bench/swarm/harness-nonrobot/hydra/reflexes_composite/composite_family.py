"""Composite encoding with a real choice: whole-body bank / tracker / mirror vectors as three rival bets."""
import math
PROBE = .04
C, Q, prev = [], [], {}
B = lambda g: max(-1., min(1., g))
def propose(s):
    if "calib" in s:
        C[:] = s["calib"]; Q[:] = [[[g, 1] for g in b] for b in C]
    else:
        # the world does not echo which act won, but it is recoverable: the state carries the last outputs
        for i, r in enumerate(s["reward"]):
            q = Q[i][prev["mode"][i]]; load = prev["load"][i]; p = s["out"][i] / load
            d = math.sqrt(max(0., 1 / r - 1)) * .17 / load
            q[0] = B(min((p + d, p - d), key=lambda g: abs(g - q[0]) + 4 * max(0., abs(g) - 1.02))); q[1] = -q[1]
    if s["done"]: return None
    prev.update(mode=s["mode"], load=s["load"]); z = list(enumerate(zip(s["mode"], s["load"])))
    ok = {"t": s["t"] + 1, "kept": [True] * len(z)}
    return {"bank": {"act": [C[i][k] * l for i, (k, l) in z], "expect": ok, "want": 1},
            "track": {"act": [B(Q[i][k][0] + Q[i][k][1] * PROBE) * l for i, (k, l) in z], "expect": ok, "want": .95},
            "mirror": {"act": [-C[i][k] * l for i, (k, l) in z], "expect": ok, "want": .9}}
