"""grid.py, but wants fall off with distance from the gain that last kept in this niche (reflex memory, a
recency signal held OUTSIDE the ledger)."""
N, SLOPE = 17, .5
NEAR = {}
def propose(s):
    o = s["organ"]
    if "calib" in s:
        for k, g in enumerate(s["calib"]): NEAR[o, k] = g
    elif s["kept"]:
        k, load, y = s["last"]; NEAR[o, k] = y / load
    if s["done"]: return None
    ok = {"t": s["t"] + 1, "kept": True}
    k, load = s["mode"], s["load"]
    c = NEAR[o, k]
    out = {f"o{o}m{k}g{j}": {"act": (2 * j / (N - 1) - 1) * load, "expect": ok, "want": 1 - SLOPE * d / 2}
           for d, j in sorted((abs(2 * j / (N - 1) - 1 - c), j) for j in range(N))}
    return out
