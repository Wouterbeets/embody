"""Walking on the same body map: swing foot placed from the capture point, stance hip holds the trunk."""
from math import sin, cos, asin, sqrt
import ctl
from ctl import quat_pr, KP, KD, MT, L, R, B
LEG = .8
W0 = dict(T=(.36, .06), lift=(1.0, .25), cv=(.18, .05), cd=(.12, .05), vd=(.35, .12), lean=(.06, .04), wide=(.10, .03),
          ky=(.30, .08), kc=(.12, .08), cy=(.0, .03), knst=(.2, .06), kpt=(1., .25), off=(0., .03), ff=(45., 12.), push=(0., .05), ramp=(.5, .3))


class Walk:
    def __init__(s, p, side=1):
        s.p = p; s.sg = side; s.t0 = None; s.vx = s.vy = 0.; s.last = None; s.n = 0; s.brake = False

    def __call__(s, o):
        p, t, m = s.p, o["time_s"], o["motors"]; q, dq = m["q"], m["dq"]; li = o["limbs"]; com = o["task"]["com"]
        if s.t0 is None: s.t0 = s.start = t
        if s.last and t > s.last[0]:
            d = t - s.last[0]; a = d / (d + .012)
            s.vx += a * ((com[0] - s.last[1]) / d - s.vx); s.vy += a * ((com[1] - s.last[2]) / d - s.vy)
        s.last = (t, com[0], com[1])
        pit, rol, yaw = quat_pr(li["q"][B["pelvis"]]); w = li["w"][B["pelvis"]]; pel = li["p"][B["pelvis"]]
        ph = (t - s.t0) / p["T"]
        sw = B["Lfoot"] if s.sg > 0 else B["Rfoot"]
        if ph >= 1 or (ph > .65 and li["fn"][sw] > 60):
            s.t0 = t; s.sg = -s.sg; s.n += 1; ph = 0
        SW, ST = (L, R) if s.sg > 0 else (R, L)
        sf = li["p"][B["Rfoot"] if s.sg > 0 else B["Lfoot"]]
        vd = 0. if s.brake else p["vd"] * min(1, (t - s.start) / max(.05, p["ramp"]))
        # swing foot target (world, relative to the hip)
        dx = com[0] - pel[0] + p["cv"] * s.vx + p["cd"] * (s.vx - vd) + p["off"]
        yd = com[1] + s.sg * p["wide"] + p["ky"] * s.vy + p["cy"] * (com[1])
        dy = yd - (pel[1] + s.sg * .105)
        dx = max(-.4, min(.45, dx)); dy = max(-.25, min(.25, dy))
        u = [0.] * 18

        def pd(sd, j, target, ff=0., k=1.):
            i = sd[j]; u[i] = (k * KP[j] * (target - q[i]) - sqrt(k) * KD[j] * dq[i] + ff) / MT[j]
        a = min(1, ph / .65); a = a * a * (3 - 2 * a)
        kn = p["knst"] + p["lift"] * max(0, sin(3.1416 * min(1, ph / .85)))
        th = -asin(dx / LEG) * a - kn / 2
        pd(SW, "hp", th - pit, k=1.5); pd(SW, "kn", kn, k=1.); pd(SW, "hr", asin(dy / LEG) - rol, k=1.5); pd(SW, "hy", -yaw * .5)
        pd(SW, "ap", -(pit + q[SW["hp"]] + q[SW["kn"]])); pd(SW, "ar", -(rol + q[SW["hr"]]))
        st = -s.sg    # stance side sign
        u[ST["hp"]] = p["kpt"] * (400 * (pit - p["lean"]) + 40 * w[1]) / MT["hp"] - 280 * .25 * sin(pit) / MT["hp"]
        sh = pit + q[ST["hp"]]
        pd(ST, "kn", p["knst"], ff=-400 * .4 * abs(sin(sh)))
        u[ST["hr"]] = (p["kpt"] * (400 * rol + 40 * w[0]) + st * p["ff"]) / MT["hr"]
        cop = max(-.06, min(.14, .04 + p["kc"] * (s.vx - vd) - p["push"] * (ph > .5)))
        u[ST["ap"]] = (460 * cop - 1.5 * dq[ST["ap"]]) / MT["ap"]
        u[ST["ar"]] = max(-14, min(14, -460 * .3 * (com[1] + s.vy * .3 - sf[1] - s.sg * .05))) / MT["ar"]
        pd(ST, "hy", yaw)
        for sd, sg in ((L, 1), (R, -1)):
            pd(sd, "sr", sg * .15); pd(sd, "sp", .4 * (pit + q[(R if sd is L else L)["hp"]])); pd(sd, "el", -.3)
        return [max(-1., min(1., v)) for v in u]


def default():
    return {k: v[0] for k, v in W0.items()}
