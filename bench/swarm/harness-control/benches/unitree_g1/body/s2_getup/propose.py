"""29 motors: stage 1 pulses (ident.py) -> body map -> get up -> hold. Same three subjects as on the 18-motor body."""
import json, sys
import ctl, ident
from params import KIP
N = 29
STRAT = {"kip": KIP}
S = dict(mode="probe", c=None, strat="kip", ph=None, u=[0.] * N)
NAME = dict(hip_roll="hr", hip_pitch="hp", knee="kn", hip_yaw="hy", sho_roll="sr", sho_pitch="sp", sho_yaw="sy", elbow="el",
            ank_pitch="ap", ank_roll="ar", wri_roll="wr", wri_py="wa", waist_yaw="ty")


def use_map():
    for j, (f, sd) in ident.S["map"].items():
        if f == "waist_rp":                          # roll or pitch: which way did the chest IMU turn against the pelvis?
            ctl.C["tr" if ident.waist_axis(j) == 0 else "tp"] = j
        elif sd == "C": ctl.C[NAME[f]] = j
        else:
            d = ctl.L if sd == "L" else ctl.R; k = NAME[f]
            d["wb" if k in d else k] = j
    print("MAP " + json.dumps(dict(motors=ident.S["map"], roles=[ctl.L, ctl.R, ctl.C])), file=sys.stderr, flush=True)
    ctl.B.update(Lfoot=ident.MK["foot"][0], Rfoot=ident.MK["foot"][1])


def plan(s):
    if S["mode"] == "probe":
        if ident.S["i"] < ident.N: return None
        use_map(); S["mode"] = "settle"; S["t0"] = s["t"]
    if S["mode"] == "settle":
        if s["t"] - S["t0"] < 400: return None
        S["mode"] = "getup"; S["c"] = None
    if S["mode"] == "hold" and (s["task"]["up_z"] < .5 or s["body"]["imu"]["pos"][2] < .4):   # fell: wait out any motor cool-down, lie straight, start over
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
    return {"hold3s": {"act": {"ask": {"down": ["task.up_z", "<", .5]}}, "expect": {"stage_idx": 1, "upright": True},
                       "within": 170, "until": {"down": True}}} if s["stage_idx"] == 0 else \
           {"keep_up": {"act": {"ask": {f"later{s['t']}": ["t", ">", s["t"] + 490], "down": ["task.up_z", "<", .5]}},
                        "expect": {f"later{s['t']}": True, "upright": True}, "within": 60, "until": {"down": True}}}



PH = {"tuck": ("tuck_ok", lambda: [f"motors.q.{ctl.L['kn']}", ">", 1.1], 75),
      "throw": ("throw_ok", lambda: ["task.up_z", ">", .8], 60),
      "gather": ("gather_ok", lambda: ["task.up_z", ">", .8], 60),
      "squat": ("squat_ok", lambda: ["body.imu.pos.2", ">", .45], 60),
      "rise": ("rise_ok", lambda: ["body.imu.pos.2", ">", .7], 75)}


def skill(s):
    if S["mode"] == "probe": return ident.skill(s)
    c = S["c"]
    if c is None or c.phase not in PH: return None
    flag, f, within = PH[c.phase]
    if (c, c.phase) == S["ph"]: return None         # one bet per phase
    S["ph"] = (c, c.phase)
    return {f"{S['strat']}:{c.phase}": {"act": {"ask": {flag: f()}}, "expect": {flag: True}, "within": within}}


def spine(s):
    if S["mode"] == "probe": return ident.spine(s)
    u = [0.] * N; t = s["t"]; nxt = {"t": t + 1}
    if S["mode"] == "settle":
        u = ctl.settle(s["motors"]["q"], s["motors"]["dq"], max(0, min(1, (t - S["t0"]) / 200)))
    else:
        if S["c"] is None:
            S["c"] = ctl.Ctl(STRAT[S["strat"]]) if S["mode"] == "getup" else S["live"]; S["live"] = S["c"]
        c = S["c"]
        if t % 2 == 0: S["u"] = c(s)
        u = S["u"]
        if c.phase == "stand" and s["upright"]:
            return {"balance": {"act": {"u": [round(v, 4) for v in u]}, "expect": dict(nxt, upright=True)}}
    return {"clock": {"act": {"u": [round(v, 4) for v in u]}, "expect": nxt}}


def propose(s):
    return {"plan": plan, "skill": skill, "spine": spine}[s["subject"]](s)
