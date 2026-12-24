"""Frozen calibration: one hypothesis per organ x cue niche plus a low-want neutral fallback (the `cut` action set)."""
CALIB = {}
def propose(s):
    o = s["organ"]
    if "calib" in s: CALIB[o] = s["calib"]
    if s["done"]: return None
    ok = {"t": s["t"] + 1, "kept": True}   # the tick makes the bet about the NEXT outcome (see README quirk)
    k = s["mode"]
    return {f"o{o}m{k}": {"act": CALIB[o][k] * s["load"], "expect": ok, "want": 1},
            f"o{o}n": {"act": 0.0, "expect": ok, "want": .1}}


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
