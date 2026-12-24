"""Stage 1, system identification. Written blind from wake 1: only the resting telemetry line was seen.

Lying on the back with the head at -x: big joints pitch about world y, roll about z, yaw about x.
Torque ratings + mirrored limits group the motors; which side each one drives is the open question, so every
pulse is a pair of rival bets "motor j turns the LEFT / RIGHT limb about this axis".
"""
#      kind        motors (from max_tau and limits)   axis  left limb, right limb (from resting positions, y>0 = left)
GUESS = [("hip_pitch", (3, 10), 1, 7, 6), ("knee", (5, 8), 1, 4, 11), ("hip_roll", (7, 9), 2, 7, 6),
         ("hip_yaw", (6, 11), 0, 7, 6), ("ankle_roll", (2, 12), 2, 9, 8), ("ankle_pitch", (15, 16), 1, 9, 8),
         ("sho_pitch", (4, 13), 1, 1, 5), ("sho_roll", (0, 1), 2, 1, 5), ("elbow", (14, 17), 1, 10, 3)]
JOBS = [(k, j, ax, l, r) for k, js, ax, l, r in GUESS for j in js]
S = dict(job=0, tried=[], pulse=None, u=[0.0] * 18, rest=0)
PULSE = {"hip_pitch": .3, "knee": .2, "hip_roll": .3, "hip_yaw": .3, "ankle_roll": .1, "ankle_pitch": .1,
         "sho_pitch": .3, "sho_roll": .3, "elbow": .15}


def skill(s):
    p = S["pulse"]
    if p:                                   # asked again: that bet is settled; the flags say how
        ok = s.get("limb_turns") and s.get("q_moved")
        if ok or len(S["tried"]) == 3:
            S["job"] += 1; S["tried"] = []
        S["pulse"] = None; S["rest"] = s["t"] + 100
    if S["job"] >= len(JOBS):
        return None
    if s["t"] < S["rest"]:                  # let the last pulse die down
        return {"settle": {"act": {"ask": {}}, "expect": {"t": s["t"] + 100}, "want": .1}} if 0 else None
    k, j, ax, l, r = JOBS[S["job"]]
    m = s["motors"]; q = m["q"][j]
    sg = 1 if m["q_max"][j] - q > q - m["q_min"][j] else -1
    out = {}
    order = [("L", l), ("R", r), ("any", None)]
    side, limb = order[len(S["tried"])]
    S["tried"].append(side)
    S["pulse"] = dict(j=j, t0=s["t"], u=sg * PULSE[k])
    ask = {"q_moved": [f"motors.q.{j}", ">" if sg > 0 else "<", round(q + sg * .06, 4)],
           "limb_turns": [f"limbs.w.{limb}.{ax}", "abs>", 1.0] if limb is not None else [f"motors.dq.{j}", "abs>", .3]}
    return {f"m{j}:{k}:{side}": {"act": {"ask": ask}, "expect": {"q_moved": True, "limb_turns": True}, "within": 8}}


def propose(s):
    if s["subject"] == "skill":
        return skill(s)
    u, p = [0.0] * 18, S["pulse"]
    if p and s["t"] - p["t0"] < 60:
        u[p["j"]] = p["u"]
    return {"clock": {"act": {"u": u}, "expect": {"t": s["t"] + 1}}}
