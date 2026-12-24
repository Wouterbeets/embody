"""Get-up + stand controller on the body map found in stage 1. Pure python, telemetry only."""
from math import sin, cos, atan2, asin, sqrt
L, R = {}, {}      # role -> motor id, filled in by the identification stage
MT = dict(hp=220., hr=150., hy=90., kn=220., ar=80., ap=120., sp=100., sr=90., el=90.)
KP = dict(hp=300., hr=300., hy=100., kn=300., ar=60., ap=80., sp=80., sr=80., el=60.)
KD = dict(hp=12., hr=12., hy=4., kn=10., ar=3., ap=4., sp=4., sr=4., el=3.)
B = {}             # limb role -> limb id
G = 9.81
P0 = dict(  # name: (start value, scale)
    a_hip=(-2.1, .3), a_kn=(1.2, .6), a_ap=(0., .3), a_sp=(-2.6, .5), a_el=(-.3, .3), a_T=(.9, .25),
    b_hip=(-2.1, .4), b_kn=(2.35, .3), b_ap=(-.7, .3), b_sp=(.3, .8), b_el=(-.2, .4), b_T=(.35, .12),
    c_hip=(-2.1, .3), c_kn=(2.35, .2), c_ap=(-.8, .2), c_sp=(-1.4, .5), margin=(.10, .06), gain=(1.3, .3),
    sq_lean=(.75, .2), sq_T=(.25, .15), rise_T=(1.0, .3), cx=(.04, .02), kx=(1.6, .4), hr=(.12, .05))


def quat_pr(q):
    w, x, y, z = q
    zx, zz, zy = 2 * (x * z + w * y), 1 - 2 * (x * x + y * y), 2 * (y * z - w * x)   # trunk +z in world
    return atan2(zx, zz), asin(max(-1, min(1, -zy))), 2 * (x * y + w * z)


class Ctl:
    def __init__(s, p):
        s.p = p; s.phase = "tuck"; s.t0 = None; s.vx = s.vy = 0.; s.last = None; s.kn = None; s.log = []

    def go(s, name, t):
        s.phase, s.t0 = name, t; s.log.append((name, round(t, 3)))

    def __call__(s, o):
        p, t, m = s.p, o["time_s"], o["motors"]; q, dq = m["q"], m["dq"]; li = o["limbs"]; T = o["task"]
        com = T["com"]
        if s.t0 is None: s.t0 = t; s.q0 = list(q)
        if s.last and t > s.last[0]:
            d = t - s.last[0]; a = d / (d + .012)
            s.vx += a * ((com[0] - s.last[1]) / d - s.vx); s.vy += a * ((com[1] - s.last[2]) / d - s.vy)
        s.last = (t, com[0], com[1])
        pit, rol, yaw = quat_pr(li["q"][B["pelvis"]]); w = li["w"][B["pelvis"]]
        fx = (li["p"][B["Lfoot"]][0] + li["p"][B["Rfoot"]][0]) / 2; fy = (li["p"][B["Lfoot"]][1] + li["p"][B["Rfoot"]][1]) / 2
        om = sqrt(G / max(.35, com[2])); xi = com[0] + s.vx / om; yi = com[1] + s.vy / om
        e = t - s.t0; u = [0.] * 18

        def pd(sd, j, target, ff=0., k=1.):
            i = sd[j]; u[i] = (k * KP[j] * (target - q[i]) - sqrt(k) * KD[j] * dq[i] + ff) / MT[j]

        def pose(hp, kn, ap, sp, el, k=1., hr=.0):
            for sd, sg in ((L, 1), (R, -1)):
                pd(sd, "hp", hp, k=k); pd(sd, "kn", kn, k=k); pd(sd, "ap", ap); pd(sd, "sp", sp, k=k); pd(sd, "el", el)
                pd(sd, "hr", sg * hr); pd(sd, "hy", 0); pd(sd, "ar", -sg * hr); pd(sd, "sr", sg * .15)
        if s.phase == "tuck":
            a = min(1., e / (.6 * p["a_T"]))
            mix = lambda j, v: a * v + (1 - a) * (s.q0[L[j]] + s.q0[R[j]]) / 2
            pose(mix("hp", p["a_hip"]), mix("kn", p["a_kn"]), p["a_ap"], mix("sp", p["a_sp"]), p["a_el"], hr=p["hr"])
            if e > p["a_T"]: s.go("throw", t)
        elif s.phase == "throw":
            pose(p["b_hip"], p["b_kn"], p["b_ap"], p["b_sp"], p["b_el"], k=p["gain"], hr=p["hr"])
            if e > p["b_T"]: s.go("gather", t)
        elif s.phase == "gather":
            pose(p["c_hip"], p["c_kn"], p["c_ap"], p["c_sp"], -.2, k=p["gain"], hr=p["hr"])
            if xi > fx - p["margin"]: s.go("squat", t); s.kn = (q[L["kn"]] + q[R["kn"]]) / 2; s.lean0 = pit
        if s.phase in ("squat", "rise", "stand"):
            e = t - s.t0
            if s.phase == "squat" and e > p["sq_T"]: s.go("rise", t); e = 0
            if s.phase == "rise" and e > p["rise_T"] + .3: s.go("stand", t)
            z = 0. if s.phase == "squat" else 1. if s.phase == "stand" else min(1., e / p["rise_T"])
            z = z * z * (3 - 2 * z)
            kn = s.kn + (.2 - s.kn) * z; lean = p["sq_lean"] * (1 - z) + .03
            Fz = 460.
            c = fx + p["cx"]; cop = max(fx - .07, min(fx + .16, c + p["kx"] * (xi - c)))
            tap = Fz / 2 * (cop - fx)
            cy = max(-.12, min(.12, 1.6 * (yi - fy)))
            thp = .5 * (500 * (pit - lean) + 45 * w[1]) - .5 * 280 * .25 * sin(pit)
            for sd, sg in ((L, 1), (R, -1)):
                sh = pit + q[sd["hp"]] ; shin = sh + q[sd["kn"]]
                u[sd["hp"]] = thp / MT["hp"]
                pd(sd, "kn", kn, ff=-.5 * 400 * .4 * abs(sin(sh)))
                u[sd["ap"]] = (tap - 1.0 * dq[sd["ap"]]) / MT["ap"]
                pd(sd, "hr", sg * p["hr"] + .8 * rol + .1 * w[0], ff=0)
                pd(sd, "ar", -sg * p["hr"], ff=-60 * (yi - fy) * 4 * .5)
                pd(sd, "hy", 0); pd(sd, "sr", sg * .15)
                pd(sd, "sp", p["c_sp"] * (1 - z)); pd(sd, "el", -.2)
        return [max(-1., min(1., v)) for v in u]


def default():
    return {k: v[0] for k, v in P0.items()}
