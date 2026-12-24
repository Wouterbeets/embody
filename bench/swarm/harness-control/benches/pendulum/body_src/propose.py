"""Reflex: C tracker/balancer (ctl.so + plan.bin). cfg.json picks how the bet is written.
bet: clock   expect {t+1}                      acts every tick, says nothing about physics
     exact1  expect {t+1, vx} within 1         bench guard key, horizon 1, exact match
     exact10 expect {vx at t+10} within 10     the bench guard as literally as v0 allows
     gagK    expect {t+K} within K             isolates the actuator gag
     balK    clock bets for the swing-up, expect {t+K} within K once balanced
     disc    expect {t+1, upright:true} within 1 once balanced, else clock
     self    clock bets, but the reflex checks {expect,tol,horizon} itself and offers {} on a violation
     band    needs a harness with ranges and `steer`: the bench guard itself, {t+10, vx and tip_z within tol}, acting every tick
     band1   needs ranges: {t+1, vx within tol1}, a new physics bet on every tick
     tol     native tolerance if the harness has it (see FINDINGS)"""
import ctypes as C, json, math, os
D = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(D + "/cfg.json"))
L = C.CDLL(D + "/ctl.so")
if L.load((D + "/plan.bin").encode()): raise RuntimeError("plan.bin")
L.act.restype = L.tipz.restype = C.c_double
L.predict.argtypes = [C.c_void_p, C.c_double, C.c_int, C.c_int, C.c_void_p]
SGN, BET, KH, NULL = cfg.get("sign", 1), cfg["bet"], cfg.get("k", 1), {"zero": 1, "hold": 2}[cfg.get("null", "zero")]
TOL, H = cfg.get("tol", {"vx": .06, "tip_z": .01}), 10
T1 = cfg.get("tol1", .005)
due = {}

def propose(o):
    if o["done"]: return None
    n, t = o["links"], o["t"]; m = 2 * n + 2
    w, a = [], 0.0
    for v in o["dq"]: a += v; w.append(a)
    s = (C.c_double * m)(o["x"], *o["abs_q"], o["vx"], *w)
    if BET == "self":
        d = due.pop(t, None)
        if d and any(abs(o[k] - d[k]) > TOL[k] for k in d):
            due.clear(); return {}
    u = L.act(t, s); p = (C.c_double * m)()
    def pred(h, mode):
        L.predict(s, u, h, mode, p); return {"vx": round(p[n + 1], 5), "tip_z": round(L.tipz(p), 5)}
    g = pred(H, 0) if t % 5 == 0 else None
    k = KH if BET == "gag" else 1
    act = {"u": round(max(-1, min(1, u * (k if cfg.get("boost") else 1))) * SGN, 6)}
    if g and BET != "gag" and BET != "exact10":
        act["predict"] = {"expect": g, "tol": TOL, "horizon": H}
        if BET == "self": due[t + H] = g
    b = {"act": act, "expect": {"t": t + 1}}
    if BET == "exact1": b["expect"]["vx"] = pred(1, 0)["vx"]
    elif BET == "exact10": b.update(expect={"vx": pred(H, NULL)["vx"]}, within=H)
    elif BET == "gag": b.update(expect={"t": t + KH}, within=KH)
    elif BET == "disc" and o["upright"] and o["upright_ticks"] > 50: b["expect"]["upright"] = True
    elif BET == "bal" and o["upright"] and o["upright_ticks"] > 50: b.update(expect={"t": t + KH}, within=KH)
    elif BET == "band1":
        v = pred(1, 0)["vx"]; b["expect"]["vx"] = {"min": v - T1, "max": v + T1}
    elif BET == "band":
        if g: due["g"] = {"t": t + H, **{q: {"min": g[q] - TOL[q], "max": g[q] + TOL[q]} for q in g}}
        if "g" in due and due["g"]["t"] > t: b.update(expect=due["g"], within=due["g"]["t"] - t, steer=True)
    return {BET: b}
