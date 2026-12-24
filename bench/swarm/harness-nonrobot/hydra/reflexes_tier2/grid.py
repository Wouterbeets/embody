"""Pure test of the choice rule. Stateless apart from the calibrated bank: every niche offers the calibrated gain
and a fixed grid of gains; only the harness's ledger can say which one is right now."""
N, SLOPE = 13, 0.
CALIB = {}
def propose(s):
    o = s["organ"]
    if "calib" in s: CALIB[o] = s["calib"]
    if s["done"]: return None
    ok = {"t": s["t"] + 1, "kept": True}
    k, load = s["mode"], s["load"]
    c = CALIB[o][k]
    out = {f"o{o}m{k}c": {"act": c * load, "expect": ok, "want": 1}}
    for d, j in sorted((abs(2 * j / (N - 1) - 1 - c), j) for j in range(N)):
        out[f"o{o}m{k}g{j}"] = {"act": (2 * j / (N - 1) - 1) * load, "expect": ok, "want": 1 - SLOPE * (.1 + d / 2)}
    return out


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
