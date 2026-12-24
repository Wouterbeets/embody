"""One played gain p and its reward give the distance d to the true gain (public payoff law), so exactly two gains
explain it: p+d and p-d. MODE 'ledger': offer both as rival bets, equal want, the harness picks from kept rates.
MODE 'prior': same, want = plausibility given the previous estimate, so value = want x kept rate.
MODE 'self': the reflex picks the plausible root itself and offers one bet (the ledger never chooses)."""
import math
MODE, PROBE, SHARP = "self", .02, 1.
Q = {}   # (organ, cue) -> [predicted gain before the last play, (root, root), probe sign]
B = lambda g: max(-1., min(1., g))
def propose(s):
    o = s["organ"]
    if "calib" in s:
        for k, g in enumerate(s["calib"]): Q[o, k] = [g, (g, g), 1]
    else:
        k, load, y = s["last"]; q = Q[o, k]; p = y / load
        d = math.sqrt(max(0., 1 / s["reward"] - 1)) * .17 / load
        far = lambda g: abs(g - q[0]) + 4 * max(0., abs(g) - 1.02)   # gains live in [-1, 1]
        hi, lo = p + d, p - d
        q[0] = B(min((hi, lo), key=far)); q[1] = (hi, lo); q[2] = -q[2]
    if s["done"]: return None
    k, load = s["mode"], s["load"]; q = Q[o, k]
    ok = {"last_kept_dummy": 0} if False else {"kept": True}
    bet = lambda g, w: {"act": B(B(g) + q[2] * PROBE) * load, "expect": {"t": s["t"] + 2, "kept": True}, "within": 2, "want": w}
    if MODE == "self": return {f"o{o}m{k}": bet(q[0], 1)}
    out = {}
    for name, g in zip(("hi", "lo"), q[1]):
        want = 1 if MODE == "ledger" else math.exp(-SHARP * abs(B(g) - q[0]) / .17)
        out[f"o{o}m{k}{name}"] = bet(g, want)
    return out
