"""Three rival MODELS per organ, not gains per niche: the calibrated bank, its mirror image, and the online tracker of
pair_self (which learns off-policy from any played gain). The ledger must notice when the bank stops being true."""
import math
PROBE = .04
C, Q = {}, {}
B = lambda g: max(-1., min(1., g))
def propose(s):
    o = s["organ"]
    if "calib" in s:
        C[o] = s["calib"]
        for k, g in enumerate(s["calib"]): Q[o, k] = [g, 1]
    else:
        k, load, y = s["last"]; q = Q[o, k]; p = y / load
        d = math.sqrt(max(0., 1 / s["reward"] - 1)) * .17 / load
        q[0] = B(min((p + d, p - d), key=lambda g: abs(g - q[0]) + 4 * max(0., abs(g) - 1.02))); q[1] = -q[1]
    if s["done"]: return None
    k, load = s["mode"], s["load"]; ok = {"t": s["t"] + 1, "kept": True}; q = Q[o, k]
    return {f"o{o}bank": {"act": C[o][k] * load, "expect": ok, "want": 1},
            f"o{o}track": {"act": B(q[0] + q[1] * PROBE) * load, "expect": ok, "want": .95},
            f"o{o}mirror": {"act": -C[o][k] * load, "expect": ok, "want": .9}}


# --- Tier 2: classify the noisy cue with online running means (threshold before update), as the published arms do.
_inner, _C, _seen, _mode = propose, {}, {}, {}
def propose(s):
    o = s["organ"]; s = dict(s)
    if "last" in s: s["last"] = [_mode[o], *s["last"][1:]]     # the world says -1; use our own classification
    if not s["done"]:
        c = _C.setdefault(o, [0., 0., 0.]); n = _seen[o] = _seen.get(o, 0) + 1; k = 0
        for j, v in enumerate(s["cue"]):
            if v > c[j]: k |= 1 << j
            c[j] += (v - c[j]) / n
        s["mode"] = _mode[o] = k
    return _inner(s)
