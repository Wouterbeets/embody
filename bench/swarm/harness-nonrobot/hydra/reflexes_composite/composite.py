"""Composite encoding: ONE state holding all organs, ONE bet whose act is the vector of outputs. Wraps a per-organ
reflex. EXPECT 'all': every organ keeps (exact list match). The ledger sees one id for the whole body."""
import math
PROBE = .02
Q = []; prev = {}
B = lambda g: max(-1., min(1., g))
def propose(s):
    if "calib" in s:
        Q[:] = [[[g, 1] for g in bank] for bank in s["calib"]]
    else:
        for i, r in enumerate(s["reward"]):
            q = Q[i][prev["mode"][i]]; load = prev["load"][i]; p = prev["out"][i] / load
            d = math.sqrt(max(0., 1 / r - 1)) * .17 / load
            q[0] = B(min((p + d, p - d), key=lambda g: abs(g - q[0]) + 4 * max(0., abs(g) - 1.02))); q[1] = -q[1]
    if s["done"]: return None
    out = [B(Q[i][k][0] + Q[i][k][1] * PROBE) * l for i, (k, l) in enumerate(zip(s["mode"], s["load"]))]
    prev.update(mode=s["mode"], load=s["load"], out=out)
    return {"body": {"act": out, "expect": {"t": s["t"] + 1, "kept": [True] * len(out)}}}
