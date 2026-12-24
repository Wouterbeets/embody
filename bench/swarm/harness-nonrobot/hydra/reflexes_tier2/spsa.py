"""Port of the published es_spsa arm into propose.py. One id per niche: the ledger scores it but never chooses.
Only the random stream differs (Python's Mersenne twister instead of Go's PCG)."""
import math, random
RNG = random.Random(9173)
Q = {}
B = lambda g: max(-1., min(1., g))
def propose(s):
    o = s["organ"]
    if "calib" in s:
        for k, g in enumerate(s["calib"]): Q[o, k] = [g, 0., 0., .035]   # center, delta, loss, radius
    else:
        k, load, _ = s["last"]; q = Q[o, k]
        loss = (1 / s["reward"] - 1) * .17 * .17 / (load * load)
        if q[2] == 0: q[2] = max(loss, 1e-16)
        else:
            u, v = B(q[0] + q[1]), B(q[0] - q[1])
            grad = (q[2] - loss) / (u - v)
            step = min(.5 * abs(grad), math.sqrt(loss) + q[3])
            q[0] = B((u + v) / 2 - math.copysign(step, grad)); q[3] = min(.13, .035 + .26 * step); q[1] = q[2] = 0.
    if s["done"]: return None
    k, load = s["mode"], s["load"]; q = Q[o, k]
    if q[1] == 0:
        q[1] = q[3] * RNG.choice((-1, 1)); g = B(q[0] + q[1])
    else: g = B(q[0] - q[1])
    return {f"o{o}m{k}": {"act": g * load, "expect": {"t": s["t"] + 1, "kept": True}}}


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
