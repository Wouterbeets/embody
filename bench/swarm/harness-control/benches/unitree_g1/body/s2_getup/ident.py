"""Stage 1 on the 29-motor body, written blind from the resting telemetry line + metis.md.
Ratings and stops sort the motors into families; the side is open for all but the mirrored-limit ones.
Side claims: big joints -> which marker leaves its place; ankles and wrists barely move a marker, so -> which
neighbouring joint feels the reaction. Every pulse is a pair (or four) of rival bets."""
N = 29
#       markers by resting place: (left, right)
MK = {}
WATCH = dict(  # family -> marker watched, metres it should move, pulse (or: known joint that feels the reaction, rad/s)
    hip_roll=("foot", .02, .25), hip_pitch=("foot", .02, .3), knee=("foot", .02, .12), hip_yaw=("foot", .015, .2), sho_roll=("elb", .02, .3),
    sho_pitch=("elb", .02, .3), sho_yaw=("hand", .015, .25), elbow=("hand", .02, .25), ank_pitch=("knee", .15, .15), ank_roll=("hip_roll", .03, .15),
    wri_roll=("sho_yaw", .05, .15), wri_py=("elbow", .05, .5), waist_yaw=("sho", .01, .3), waist_rp=("sho", .01, .8))
JOBS, FAMSIDE = [], []


def family(tau, lo, hi):
    """Rating and stops -> joint family; the hip and shoulder rolls have mirrored stops, which gives their side away."""
    sym = abs(lo + hi) < .01
    if tau > 130: return ("knee", 0) if lo > -.2 else ("hip_roll", "L" if hi > 1.5 else "R")
    if tau > 80: return ("hip_pitch", 0) if not sym else ("hip_yaw", 0) if hi > 2.7 else ("waist_yaw", "C")
    if tau > 40: return ("ank_pitch", 0) if not sym else ("ank_roll", 0) if hi < .4 else ("waist_rp", "C")
    if tau > 20:
        if sym: return ("wri_roll", 0) if hi < 2.2 else ("sho_yaw", 0)
        return ("sho_pitch", 0) if lo < -3 else ("elbow", 0) if abs(lo + 1.047) < .05 else ("sho_roll", "L" if hi > 2 else "R")
    return "wri_py", 0


def look(s):
    """First line, lying on the back: sort the markers of each side from the head down, and the motors by family."""
    p = s["body"]["cam_p"]; m = s["motors"]
    sides = [sorted((i for i in range(14) if p[i][1] * g > .02), key=lambda i: p[i][0]) for g in (1, -1)]
    for n, l, r in zip(("sho", "elb", "hand", "thigh", "shin", "foot"), *sides): MK[n] = (l, r)
    fam = [family(m["max_tau"][j], m["q_min"][j], m["q_max"][j]) for j in range(N)]
    for f, (mk, d, pw) in WATCH.items():
        js = sorted((j for j in range(N) if fam[j][0] == f), key=lambda j: str(fam[j][1]))
        FAMSIDE.append((f, any(fam[j][1] for j in js))); JOBS.extend((f, j, fam[j][1], mk, d, pw) for j in js)


S = dict(i=0, tried=0, p=None, rest=100, map={}, ref=None, tr=[], s0=None)


def far(p, q): return sum((a - b) ** 2 for a, b in zip(p, q)) ** .5
def side_joint(fam, sd): return next((j for j, (f, s) in S["map"].items() if f == fam and s == sd), None)


def pair(fam):
    """Mirrored motors cannot both be left: rank the family by its left/right evidence."""
    js = [j for j, (f, _) in S["map"].items() if f == fam and j in S["rec"]]
    if fam.startswith("waist") or len(js) < (4 if fam == "wri_py" else 2) or dict(FAMSIDE)[fam]: return
    js.sort(key=lambda j: S["rec"][j]["e"][0] / (S["rec"][j]["e"][1] + 1e-6), reverse=True)
    for i, j in enumerate(js): S["map"][j] = (fam, "L" if i < len(js) / 2 else "R")




def skill(s):
    if not JOBS: look(s)
    m = s["motors"]
    if S["p"] and s["t"] - S["p"]["t0"] < 100: return None      # settled early; keep watching the pulse
    if S["p"]:
        f, j, sd, mk, d, pw = S["p"]["job"]; tr = S["tr"]; s0 = S["s0"]; S_u = S["p"]["u"]; S["p"] = None; S["rest"] = s["t"] + 125
        w = [[sum(x["body"]["cam_p"][a][k] for x in tr[i:i + 12]) / 12 for k in range(3)] for a in range(14) for i in range(0, len(tr) - 12, 6)]
        n = len(w) // 14; peak = [max(far(q, S["base"][a]) for q in w[a * n:a * n + n]) for a in range(14)]
        if mk in MK:
            e = [peak[a] for a in MK[mk]]
        else:                                                    # reaction felt by the known joints of either leg / arm
            top = "sho_yaw" if f.startswith("wri") else "hip_roll"
            near = [r for r in (("sho_yaw", "elbow", "sho_roll", "sho_pitch") if f.startswith("wri") else ("hip_roll", "knee", "ank_pitch")) if r != f and side_joint(r, "L") is not None and side_joint(r, "R") is not None]
            e = [sum(max(abs(x["motors"]["dq"][side_joint(r, q)] - s0["motors"]["dq"][side_joint(r, q)]) for x in tr) for r in near) for q in "LR"]
        qe = max(tr, key=lambda x: abs(x["motors"]["q"][j] - s0["motors"]["q"][j])); S.setdefault("rec", {})[j] = dict(f=f, e=e, u=S_u, s0=s0, s1=qe, peak=peak)
        moved = max(abs(x["motors"]["q"][j] - s0["motors"]["q"][j]) for x in tr)
        if moved > .03 or S["tried"] >= 3:
            S["map"][j] = (f, sd or ("L" if e[0] > e[1] else "R")); S.setdefault("ev", {})[j] = (round(e[0], 3), round(e[1], 3), round(moved, 2))
            S["i"] += 1; S["tried"] = 0; pair(f)
        return None
    if s["t"] < S["rest"] or S["i"] >= N: return None
    f, j, sd, mk, d, pw = job = JOBS[S["i"]]; q = m["q"][j]
    sg = 1 if m["q_max"][j] - q > q - m["q_min"][j] else -1
    S["tried"] += 1; S["tr"] = []; S["s0"] = s
    S["p"] = dict(job=job, j=j, t0=s["t"], u=sg * pw * (1 + .5 * (S["tried"] - 1)))
    h = S["hist"]; S["base"] = [[sum(x[a][k] for x in h) / len(h) for k in range(3)] for a in range(14)]
    x = f"_{j}_{s['t']}"; base = {"q" + x: [f"motors.q.{j}", ">" if sg > 0 else "<", round(q + sg * .03, 4)]}
    out = {}
    for c in ([sd] if sd in ("L", "R", "C") else "LR"):
        k = 1 if c == "R" else 0
        if mk in MK:
            a, b = MK[mk][k], MK[mk][1 - k]
            ask = dict(base, **{"claim"+c+x: [f"body.cam_p.{a}", "far>", [S["base"][a], d]], "other"+c+x: [f"body.cam_p.{b}", "far<" if c != "C" else "far>", [S["base"][b], d]]})
        else:
            a, b = side_joint(mk, c), side_joint(mk, "LR"[1 - k])
            ask = dict(base, **{"claim"+c+x: [f"motors.dq.{a}", "abs>", d], "other"+c+x: [f"motors.dq.{b}", "abs<", d]})
        out[f"m{j}={c}.{f}"] = {"act": {"ask": ask}, "expect": {"q" + x: True, "claim" + c + x: True, "other" + c + x: True}, "within": 11}
    return out


def spine(s):
    u = [0.] * N; p = S["p"]; S.setdefault("hist", []).append(s["body"]["cam_p"]); S["hist"] = S["hist"][-40:]
    if p:
        S["tr"].append(s); j = p["j"]; k = s["t"] - p["t0"]
        if k < (90 if p["job"][0][:3] in ("wai", "wri") and p["job"][0] != "wri_roll" else 50) and abs(s["motors"]["q"][j] - S["s0"]["motors"]["q"][j]) < (.9 if p["job"][0] == "wri_py" else .35): u[j] = p["u"]
    return {"clock": {"act": {"u": u}, "expect": {"t": s["t"] + 1}}}


def waist_axis(j):
    def rel(s):
        i = s["body"]["imu"]; w, x, y, z = i["pelvis_q"]; W, X, Y, Z = i["torso_q"]; x, y, z = -x, -y, -z
        v = (w * X + x * W + y * Z - z * Y, w * Y - x * Z + y * W + z * X); return v if w * W - x * X - y * Y - z * Z > 0 else (-v[0], -v[1])
    a, b = rel(S["rec"][j]["s0"]), rel(S["rec"][j]["s1"]); d = [abs(q - p) for p, q in zip(a, b)]
    return 0 if d[0] > d[1] else 1
