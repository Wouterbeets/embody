"""Get-up + stand controller on the body map found in stage 1. Pure python, telemetry only."""
from math import sin, cos, atan2, asin, sqrt
L, R, C, B = {}, {}, {}, {}      # role -> motor id (left, right, trunk); limb -> marker id. Filled in by stage 1
MT = dict(hp=88., hr=139., hy=88., kn=139., ar=50., ap=50., sp=25., sr=25., sy=25., el=25., wr=25., wa=5., wb=5., ty=88., tr=50., tp=50.)
KP = dict(hp=200., hr=200., hy=60., kn=200., ar=40., ap=40., sp=40., sr=40., sy=20., el=30., wr=10., wa=5., wb=5., ty=150., tr=150., tp=150.)
KD = dict(hp=6., hr=6., hy=1.5, kn=4., ar=.7, ap=.7, sp=1.5, sr=1.5, sy=.8, el=1., wr=.3, wa=.15, wb=.15, ty=4., tr=4., tp=4.)
G = 9.81
P0 = dict(  # name: (start value, scale)
    a_hip=(-2.4, .3), a_kn=(2.6, .4), a_ap=(-.2, .3), a_sp=(-2.6, .5), a_el=(1., .4), a_T=(.9, .25),
    b_hip=(-1.1, .5), b_kn=(2.4, .3), b_ap=(-.7, .3), b_sp=(1.5, .8), b_el=(1., .4), b_T=(.35, .12),
    c_hip=(-1.9, .4), c_kn=(2.7, .2), c_ap=(-.8, .2), c_sp=(-1.4, .5), margin=(.10, .06), gain=(1.3, .3),
    sq_lean=(.75, .2), sq_T=(.25, .15), rise_T=(1.0, .3), cx=(.03, .015), kx=(1.6, .4), hr=(.08, .04), kfl=(30., 10.), kyh=(300., 100.), krl=(200., 60.), ktr=(300., 40.), dtr=(.066, .015), kld=(.05, .03), chest=(0., .001))


def quat_pr(q):
    """pitch, roll and heading; heading comes from the hip axis, so it is defined lying down too"""
    w, x, y, z = q
    psi = atan2(-2 * (x * y - w * z), 1 - 2 * (x * x + z * z)); c, s = cos(psi), sin(psi)
    zx, zz, zy = 2 * (x * z + w * y), 1 - 2 * (x * x + y * y), 2 * (y * z - w * x)   # trunk +z in world
    return atan2(c * zx + s * zy, zz), asin(max(-1, min(1, s * zx - c * zy))), psi


class Ctl:
    def __init__(s, p):
        s.p = p; s.phase = "tuck"; s.t0 = None; s.vx = s.vy = s.wx = s.wy = 0.; s.last = None; s.kn = None; s.log = []; s.ld = {1: 0., -1: 0.}

    def go(s, name, t):
        s.phase, s.t0 = name, t; s.log.append((name, round(t, 3)))

    def __call__(s, o):
        p, t, m = s.p, o["time_s"], o["motors"]; q, dq = m["q"], m["dq"]; li = o["body"]; I = li["imu"]; T = o["task"]
        com = T["com"]
        if s.t0 is None: s.t0 = t; s.q0 = list(q)
        if s.last and t > s.last[0]:
            d = t - s.last[0]; a = d / (d + .012)
            s.wx += a * ((com[0] - s.last[1]) / d - s.wx); s.wy += a * ((com[1] - s.last[2]) / d - s.wy)
        s.last = (t, com[0], com[1])
        pit, rol, yaw = quat_pr(I["pelvis_q"]); cy_, sy_ = cos(yaw), sin(yaw)
        rot = lambda v: [cy_ * v[0] + sy_ * v[1], cy_ * v[1] - sy_ * v[0], v[2]]      # world -> heading frame
        com = rot(com); w = rot(I["pelvis_w"])
        if s.phase in ("squat", "rise", "stand") and p["chest"] > .5:     # the pelvis alone is light: read the heavy chest instead
            pit, rol, _ = quat_pr(I["torso_q"]); w = rot(I["torso_w"]); s.vx, s.vy, _ = rot([s.wx, s.wy, 0])
        lf, rf = rot(li["cam_p"][B["Lfoot"]]), rot(li["cam_p"][B["Rfoot"]])
        fx = (lf[0] + rf[0]) / 2; fy = (lf[1] + rf[1]) / 2
        om = sqrt(G / max(.35, com[2])); xi = com[0] + s.vx / om; yi = com[1] + s.vy / om
        e = t - s.t0; u = [0.] * len(q)

        def pd(sd, j, target, ff=0., k=1.):
            i = sd[j]; u[i] = (k * KP[j] * (target - q[i]) - sqrt(k) * KD[j] * dq[i] + ff) / MT[j]

        def pose(hp, kn, ap, sp, el, k=1., hr=.0):
            for sd, sg in ((L, 1), (R, -1)):
                pd(sd, "hp", hp, k=k); pd(sd, "kn", kn, k=k); pd(sd, "ap", ap); pd(sd, "sp", sp, k=k); pd(sd, "el", el)
                pd(sd, "hr", sg * hr); pd(sd, "hy", 0); pd(sd, "ar", -sg * hr); pd(sd, "sr", sg * .15)
        for sd in (L, R):
            for j, v in (("sy", 0.), ("wr", 0.), ("wa", 0.), ("wb", 0.)): pd(sd, j, v)
        for j in ("ty", "tr", "tp"): pd(C, j, 0.)
        if s.phase == "tuck":
            a = min(1., e / (.6 * p["a_T"]))
            mix = lambda j, v: a * v + (1 - a) * (s.q0[L[j]] + s.q0[R[j]]) / 2
            pose(mix("hp", p["a_hip"]), mix("kn", p["a_kn"]), p["a_ap"], mix("sp", p["a_sp"]), p["a_el"], hr=p["hr"])
            if e > p["a_T"]: s.go("throw", t)
        elif s.phase == "throw":
            pose(p["b_hip"], p["b_kn"], p["b_ap"], p["b_sp"], p["b_el"], k=p["gain"], hr=p["hr"])
            if e > p["b_T"]: s.go("gather", t)
        elif s.phase == "gather":
            pose(p["c_hip"], p["c_kn"], p["c_ap"], p["c_sp"], 1., k=p["gain"], hr=p["hr"])
            if xi > fx - p["margin"]: s.go("squat", t); s.kn = (q[L["kn"]] + q[R["kn"]]) / 2; s.lean0 = pit
        if s.phase in ("squat", "rise", "stand"):
            e = t - s.t0
            if s.phase == "squat" and e > p["sq_T"]: s.go("rise", t); e = 0
            if s.phase == "rise" and e > p["rise_T"] + .3: s.go("stand", t)
            z = 0. if s.phase == "squat" else 1. if s.phase == "stand" else min(1., e / p["rise_T"])
            z = z * z * (3 - 2 * z)
            kn = s.kn + (.2 - s.kn) * z; lean = p["sq_lean"] * (1 - z) + .03
            Fz = 330.
            c = fx + p["cx"]; cop = max(fx - .05, min(fx + .12, c + p["kx"] * (xi - c)))
            tap = Fz / 2 * (cop - fx)
            cy = max(-.12, min(.12, 1.6 * (yi - fy)))
            thp = .5 * (p["ktr"] * (pit - lean) + p["ktr"] * p["dtr"] * w[1]) - .5 * 190 * .2 * sin(pit)
            for sd, sg in ((L, 1), (R, -1)):
                sh = pit + q[sd["hp"]] ; shin = sh + q[sd["kn"]]
                raw = min(1., o["body"]["fn"][B["Lfoot" if sg > 0 else "Rfoot"]] / 60)
                s.ld[sg] += (.25 if raw > s.ld[sg] else p["kld"]) * (raw - s.ld[sg]); load = s.ld[sg]    # quick to load, slow to let go
                pd(sd, "hp", -pit - kn / 2 - .05); u[sd["hp"]] = load * thp / MT["hp"] + (1 - load) * u[sd["hp"]]
                pd(sd, "kn", kn, ff=-.5 * 270 * .31 * abs(sin(sh)))
                u[sd["ap"]] = (load * tap - p["kfl"] * (shin + q[sd["ap"]]) - .7 * dq[sd["ap"]]) / MT["ap"]
                pd(sd, "hr", sg * p["hr"] - rol)
                hold = 60 * (sg * p["hr"] - rol - q[sd["hr"]]) + p["krl"] * rol + p["krl"] * .07 * w[0] + p["kyh"] * (yi - fy)
                u[sd["hr"]] = load * hold / MT["hr"] + (1 - load) * u[sd["hr"]]
                pd(sd, "ar", -rol - q[sd["hr"]], ff=-load * max(-6., min(6., 260 * (yi - fy))))
                pd(sd, "hy", 0); pd(sd, "sr", sg * .15)
                pd(sd, "sp", p["c_sp"] * (1 - z)); pd(sd, "el", 1.)
        return [max(-1., min(1., v)) for v in u]


def default():
    return {k: v[0] for k, v in P0.items()}


def settle(q, dq, a):
    """lie straight, arms along the body; a ramps 0..1"""
    u = [0.] * len(q)
    for d in (L, R, C):
        for r, j in d.items(): u[j] = max(-1, min(1, (.5 * a * KP[r] * ((1. if r == "el" else 0) - q[j]) - .7 * KD[r] * dq[j]) / MT[r]))
    return u
