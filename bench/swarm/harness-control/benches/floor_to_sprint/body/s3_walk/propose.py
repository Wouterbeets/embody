"""Stage 1 pulses -> body map -> stage 2 get up -> stage 3 hold. Three subjects:
plan  = which strategy (rivals, settled by `upright`), skill = the phase inside it, spine = 500 Hz torque."""
import json, sys
import ctl, ident, walk
from params import KIP
from wparams import WALK
N = 18
STRAT = {"situp": ctl.default(), "kip": KIP}
S = dict(mode="probe", b=None, jobs=None, i=0, tried=0, p=None, rest=100, s0=None, big=None, map={}, c=None, strat=None, ph=None, u=[0.] * N)
KIND = {}   # motor -> guessed role family, from rating + limits


def guess(m):
    """Rating + limits -> role family; the side is the open question the rival bets settle."""
    out = []
    for j in range(N):
        t, lo, hi = m["max_tau"][j], m["q_min"][j], m["q_max"][j]
        r = ("kn" if hi > 2 else "hp") if t == 220 else "hr" if t == 150 else "ap" if t == 120 else "ar" if t == 80 else \
            "sp" if t == 100 else "hy" if hi - lo < 1.2 else "sr" if max(-lo, hi) > 2.2 and min(-lo, hi) > .3 else "el"
        out.append(r)
    return out


#        limb, world axis when supine, pulse
VIEW = dict(hp=("thigh", 1, .3), kn=("shin", 1, .2), hr=("thigh", 2, .3), hy=("thigh", 0, .25), ap=("foot", 1, .1),
            ar=("foot", 2, .1), sp=("uarm", 1, .3), sr=("uarm", 2, .3), el=("farm", 1, .15))


def probe(s):
    m = s["motors"]
    if S["b"] is None: S["b"] = ident.limbs(s); S["g"] = guess(m)
    if S["p"]:                                      # that bet is settled; score the pulse from telemetry
        j = S["p"]["j"]; S["p"] = None; S["rest"] = s["t"] + 90
        e, role, sd, sg = ident.turned(S["b"], S["tr"], j)
        moved = abs(S["big"]["motors"]["q"][j] - S["s0"]["motors"]["q"][j])
        if moved > .08 or S["tried"] >= 4: S["map"][j] = (role, sd, sg, round(e, 3)); S["i"] += 1; S["tried"] = 0
        return None
    if s["t"] < S["rest"]: return None
    if S["i"] >= N:
        for j, (role, sd, sg, e) in list(S["map"].items()):     # mirrored motors cannot both be left: the worse fit flips
            for k, (r2, sd2, sg2, e2) in S["map"].items():
                if k != j and (role, sd) == (r2, sd2) and e > e2: S["map"][j] = (role, "LR"[sd == "L"], sg, e)
        for j, (role, sd, sg, e) in S["map"].items(): (ctl.L if sd == "L" else ctl.R)[role] = j
        ctl.B.update(S["b"]); print("MAP " + json.dumps(dict(motors=S["map"], limbs=S["b"])), file=sys.stderr, flush=True); S["mode"] = "settle"; S["t0"] = s["t"]
        return None
    j = S["i"]; r = S["g"][j]; limb, ax, pw = VIEW[r]; q = m["q"][j]
    sg = 1 if m["q_max"][j] - q > q - m["q_min"][j] else -1
    S["tried"] += 1; S["p"] = dict(j=j, t0=s["t"], u=sg * pw * (1 + .5 * (S["tried"] - 1))); S["s0"] = S["big"] = s; S["tr"] = []
    ask = {"q_moved": [f"motors.q.{j}", ">" if sg > 0 else "<", round(q + sg * .06, 4)]}
    out = {}
    for k, sd in enumerate("LR"):                   # rivals share one pulse; only the claim differs
        o = "R" if sd == "L" else "L"
        a = dict(ask, claim=[f"limbs.w.{S['b'][sd + limb]}.{ax}", "abs>", 1.2], other=[f"limbs.w.{S['b'][o + limb]}.{ax}", "abs<", .6])
        out[f"m{j}={sd}.{r}"] = {"act": {"ask": a}, "expect": {"q_moved": True, "claim": True, "other": True}, "within": 7}
    return out


def plan(s):
    if S["mode"] == "probe": return None
    if S["mode"] == "settle":
        if s["t"] - S["t0"] < 400: return None
        S["mode"] = "getup"; S["c"] = None
    if S["mode"] == "hold" and (s["task"]["up_z"] < .5 or s["limbs"]["p"][S["b"]["pelvis"]][2] < .5):   # fell: wait out any motor cool-down, lie straight, start over
        S["mode"] = "settle"; S["t0"] = s["t"] + 250 + int(500 * s["task"].get("hw", {}).get("cooldown_s", 0)); return None
    if S["mode"] == "getup":
        S["c"] = None                               # asked again = last strategy settled
        if s["upright"]: S["mode"] = "hold"
        elif S.pop("tried_getup", 0):               # missed: lie flat again before the next pick
            S["mode"] = "settle"; S["t0"] = s["t"]; return None
        else:
            S["tried_getup"] = 1
            return {k: {"act": {"ask": {f"use_{n}": ["t", ">" if n == k else "<", -1] for n in STRAT}},
                        "expect": {"upright": True}, "within": 200} for k in STRAT}
    if s["stage_idx"] == 1:
        return {"walk3m": {"act": {"ask": {"down": ["task.up_z", "<", .5]}}, "expect": {"stage_idx": 2, "upright": True}, "within": 1500,
                           "until": {"down": True}}}
    return {"hold3s": {"act": {"ask": {"down": ["task.up_z", "<", .5]}}, "expect": {"stage_idx": 1, "upright": True},
                       "within": 170, "until": {"down": True}}} if s["stage_idx"] == 0 else \
           {"keep_up": {"act": {"ask": {f"later{s['t']}": ["t", ">", s["t"] + 490], "down": ["task.up_z", "<", .5]}},
                        "expect": {f"later{s['t']}": True, "upright": True}, "within": 60, "until": {"down": True}}}


PH = {"tuck": ("tuck_ok", lambda: [f"motors.q.{ctl.L['kn']}", ">", 1.1], 75),
      "throw": ("throw_ok", lambda: ["task.up_z", ">", .8], 60),
      "gather": ("gather_ok", lambda: ["task.up_z", ">", .8], 60),
      "squat": ("squat_ok", lambda: [f"limbs.p.{ctl.B['pelvis']}.2", ">", .55], 60),
      "rise": ("rise_ok", lambda: [f"limbs.p.{ctl.B['pelvis']}.2", ">", .8], 75)}


def skill(s):
    if S["mode"] == "probe": return probe(s)
    c = S["c"]
    if c is None or c.phase not in PH: return None
    flag, f, within = PH[c.phase]
    if (c, c.phase) == S["ph"]: return None         # one bet per phase
    S["ph"] = (c, c.phase)
    return {f"{S['strat']}:{c.phase}": {"act": {"ask": {flag: f()}}, "expect": {flag: True}, "within": within}}


def spine(s):
    u = [0.] * N; t = s["t"]; nxt = {"t": t + 1}
    if S["mode"] == "probe":
        p = S["p"]
        if p:
            S["tr"].append(s); j = p["j"]; dq = s["motors"]["q"][j] - S["s0"]["motors"]["q"][j]
            if abs(dq) > abs(S["big"]["motors"]["q"][j] - S["s0"]["motors"]["q"][j]): S["big"] = s
            if t - p["t0"] < 55 and abs(dq) < .4: u[j] = p["u"]
    elif S["mode"] == "settle":
        a = max(0, min(1, (t - S["t0"]) / 200)); m = s["motors"]
        for sd in (ctl.L, ctl.R):
            for r, j in sd.items(): u[j] = max(-1, min(1, (.4 * a * ctl.KP[r] * (0 - m["q"][j]) - .6 * ctl.KD[r] * m["dq"][j]) / ctl.MT[r]))
    else:
        if S["c"] is None:
            S["strat"] = next((n for n in STRAT if s.get(f"use_{n}")), S["strat"])
            S["c"] = ctl.Ctl(STRAT[S["strat"]]) if S["mode"] == "getup" else S.get("live")
            S["live"] = S["c"]
        c = S["c"]
        if s["stage_idx"] == 1 and c.phase == "stand" and S["mode"] == "hold" and S.get("w") is None and s["upright"] and t > S.get("w_after", 0): S["w"] = walk.Walk(WALK)
        if S.get("w") and S["mode"] != "hold": S["w"] = None
        if S.get("w") and (s["stage_idx"] > 1):                          # arrived: brake, then stand again
            S["w"].brake = True
            if abs(S["w"].vx) < .12 and S["w"].n >= S.setdefault("n0", S["w"].n) + 2: c.go("stand", s["time_s"]); S["w"] = None
        if S.get("w"):
            if t % 2 == 0: S["u"] = S["w"](s)
            return {"step": {"act": {"u": [round(v, 4) for v in S["u"]]}, "expect": dict(nxt, upright=True)}} if s["upright"] else {"clock": {"act": {"u": [round(v, 4) for v in S["u"]]}, "expect": nxt}}
        if t % 2 == 0: S["u"] = c(s)
        u = S["u"]
        if c.phase == "stand" and s["upright"]:
            return {"balance": {"act": {"u": [round(v, 4) for v in u]}, "expect": dict(nxt, upright=True)}}
    return {"clock": {"act": {"u": [round(v, 4) for v in u]}, "expect": nxt}}


def propose(s):
    return {"plan": plan, "skill": skill, "spine": spine}[s["subject"]](s)
