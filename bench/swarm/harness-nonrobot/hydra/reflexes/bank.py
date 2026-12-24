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
