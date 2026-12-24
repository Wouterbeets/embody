"""Get-up network, then walking network with an outer velocity loop."""
import json, math, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "nets"))
from net import Net  # noqa: E402

P = dict(kp=0., kpy=0., ki=0., kiy=0., kw=0., kh=0., brake=0., vmax=1.2, ka=0., kr=0., am=20., rm=6., slipth=.15, adn=2.5, afw=1.1, abk=.8, asd=1., slipk=.2, capa=.88, capb=.6, floor=.55, slipy=.25, bk=1.05, cad=0., cad0=0.)
if (HERE / "params.json").exists():
    P.update(json.loads((HERE / "params.json").read_text()))
_NEG = {1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28}
_SWAP = [*range(6, 12), *range(6), 12, 13, 14, *range(22, 29), *range(15, 22)]


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def mirror(v):
    return [(-v[_SWAP[i]] if i in _NEG else v[_SWAP[i]]) for i in range(29)]


def rot(q):
    w, x, y, z = q
    return ((1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)), (2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)),
            (2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)))


class Runner:
    def __init__(self, name, lo, hi):
        self.net, self.lo, self.hi = Net(name), lo, hi
        self.reset()

    def reset(self):
        self.prev, self.phase, self.cad = None, 0., 0.

    def step(self, up, w, vb, z, fn, q, dq, cmd=(0., 0., 0.), speed=0.):
        n = self.net
        if self.prev is None:
            self.prev = [clamp((q[i]-n.q0[i])/n.scale[i], -8., 8.) for i in range(29)]
        mv = abs(cmd[0])+abs(cmd[1])+abs(cmd[2]) > .03
        if mv:
            self.phase = (self.phase + .02*(1.45+self.cad+.35*speed)) % 1.
        a = 2*math.pi*self.phase
        obs = [*up, *(.25*x for x in w), *vb, z, *(cmd if mv else (0., 0., 0.)), 0., math.sin(a) if mv else 0.,
               math.cos(a) if mv else 0., *(1. if f > 5. else 0. for f in fn), *(q[i]-n.q0[i] for i in range(29)),
               *(.05*dq[i] for i in range(29)), *(.25*p for p in self.prev)]
        y = n([clamp(o, -20., 20.) for o in obs])
        t = [clamp(n.q0[i]+n.scale[i]*clamp(y[i], -10., 10.), self.lo[i]-.1, self.hi[i]+.1) for i in range(29)]
        self.prev = [(t[i]-n.q0[i])/n.scale[i] for i in range(29)]
        return t


class Controller:
    def __init__(self, spec):
        js = sorted(spec["joints"], key=lambda j: j["idx"])
        lo, hi = [j["q_min"] for j in js], [j["q_max"] for j in js]
        self.up, self.walk = Runner("getup", lo, hi), Runner("walk", lo, hi)
        self.down, self.good, self.low, self.flip = True, 0, 0, False
        self.k, self.cmd, self.note = 0, None, None
        self.goal, self.I, self.F = [0.]*3, [0.]*3, [0.]*3
        self.ref = [0., 0.]
        self.calm, self.slip, self.smax, self.load, self.fp = True, 0., 0., [0, 0], None

    def command(self, g, v):
        """50 Hz: goal and measured heading-frame velocity in, network command out."""
        if g != self.goal:
            self.goal, self.I = g, [0.]*3
        icy = self.smax > P["slipth"]
        if icy:       # slippery floor: walk the target over to the new goal instead of jumping
            g = [min(g[0], max(P["floor"], P["capa"]-P["capb"]*(self.smax-.2))), g[1], g[2]]
            x, y = self.ref
            a = P["adn"] if x*(g[0]-x) < -1e-9 else P["afw"] if g[0] > x else P["abk"]
            b = P["adn"] if y*(g[1]-y) < -1e-9 else P["asd"]
            self.ref = [x+clamp(g[0]-x, -.02*a, .02*a), y+clamp(g[1]-y, -.02*b, .02*b)]
            g = [*self.ref, g[2]]
        else:
            self.ref = g[:2]
        if abs(g[0])+abs(g[1])+abs(g[2]) < .03:
            if not P["brake"] or self.calm or math.hypot(v[0], v[1]) < .15:
                self.calm = True
                return [0.]*3
        else:
            self.calm = False
        out = []
        for i in range(3):
            e = g[i]-v[i]
            self.I[i] = clamp(self.I[i]+.02*P["kiy" if i == 2 else "ki"]*e, -.3, .3)
            out.append(g[i]+((P["slipy"] if icy else P["kpy"]) if i == 2 else P["slipk"] if icy else P["kp"])*e+self.I[i])
        if icy:
            out[0] = max(out[0], P["bk"]*min(self.ref[0], 0.)-.03)
        return [clamp(out[0], -.6, P["vmax"]), clamp(out[1], -.5, .5), clamp(out[2], -1.3, 1.3)]

    def act(self, s):
        b, m = s["body"], s["motors"]
        z, fn, v, w, u = b["pelvis_pos"][2], b["foot_fn"], b["pelvis_vel"], b["pelvis_angvel"], b["upright"]
        if u < .72 or z < .45 or (z < .55 and sum(fn) < 200.):
            if not self.down:
                self.up.reset()
                self.low, self.flip, self.k = 0, False, 0
            self.down, self.good = True, 0
            self.low = self.low+1 if z < .45 else 0
            if self.low >= 1250:
                self.low, self.flip, self.k = 0, not self.flip, 0
                self.up.reset()
        elif self.down:
            calm = z > .66 and u > .92 and math.hypot(v[0], v[1]) < .5 and math.hypot(w[0], w[1]) < 1. and min(fn) > 5.
            self.good = self.good+1 if calm else 0
            if self.good >= (100 if s["t"] < 6.5 else 50):
                self.down, self.k = False, 0
                self.walk.reset()
                self.slip = self.smax = 0.
        fp = [b["l_foot"], b["r_foot"]]
        if self.fp:
            for i in (0, 1):
                self.load[i] = self.load[i]+1 if fn[i] > 120. else 0
                if self.load[i] > 10:      # sliding speed of a loaded ankle
                    d = math.hypot(fp[i][0]-self.fp[i][0], fp[i][1]-self.fp[i][1])/.002
                    self.slip += .02*(d-self.slip)
        self.smax = max(self.smax*.9998, self.slip)
        self.fp = fp
        if self.k % 10 == 0:
            R, q, dq = rot(b["pelvis_quat"]), m["q"], m["dq"]
            vb = [R[0][i]*v[0]+R[1][i]*v[1]+R[2][i]*v[2] for i in range(3)]
            if self.down:
                if self.flip:
                    t = mirror(self.up.step([R[2][0], -R[2][1], R[2][2]], [-w[0], w[1], -w[2]], [vb[0], -vb[1], vb[2]], z,
                                            fn[::-1], mirror(q), mirror(dq)))
                else:
                    t = self.up.step(R[2], w, vb, z, fn, q, dq)
                net, self.note = self.up.net, "getup"
            else:
                yaw = math.atan2(R[1][0], R[0][0])
                c, sn = self.head = math.cos(yaw), math.sin(yaw)
                vh = [c*v[0]+sn*v[1], c*v[1]-sn*v[0], R[2][0]*w[0]+R[2][1]*w[1]+R[2][2]*w[2]]
                g = list(s["goal"])
                cmd = self.command(g, vh)
                self.walk.cad = P["cad"] if self.smax > P["slipth"] else P["cad0"]
                t = self.walk.step(R[2], w, vb, z, fn, q, dq, cmd, math.hypot(cmd[0], cmd[1]))
                net, self.note = self.walk.net, [round(x, 3) for x in vh+cmd+[self.slip, self.smax]]
            self.cmd = {"q": t+[0.]*14, "kp": net.kp, "kd": net.kd, "tau": [0.]*43}
        self.k += 1
        if self.down:
            return self.cmd
        # yaw-rate damping: react against the torso and the standing leg
        e = clamp(w[2]-s["goal"][2], -1.5, 1.5)
        tau = [0.]*43
        tot = max(sum(fn), 50.)
        tau[12] = P["kw"]*e
        kh = 0. if self.smax > P["slipth"] else P["kh"]
        tau[2], tau[8] = kh*e*fn[0]/tot, kh*e*fn[1]/tot
        # velocity error: shift the load under the standing feet
        c, sn = self.head
        ex, ey = self.ref[0]-c*v[0]-sn*v[1], self.ref[1]-c*v[1]+sn*v[0]
        ka, kr = (0., 0.) if self.smax > P["slipth"] else (P["ka"], P["kr"])
        tx, ty = clamp(ka*ex, -P["am"], P["am"]), clamp(kr*ey, -P["rm"], P["rm"])
        for i, j in ((0, 4), (1, 10)):
            f = min(1., fn[i]/tot)
            tau[j], tau[j+1] = -tx*f, ty*f
        return {**self.cmd, "tau": tau}
