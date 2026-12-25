import math
from math import sin, cos, atan2, sqrt, exp, acos, hypot
G = 9.81
L1, L2, LF = 0.48, 0.36, 0.06
HY, HZ = 0.105, -0.05
MU, MT, MS, MF = 41.6, 6.1, 4.1, 1.6
ML = MT + MS + MF
TQ = [60., 95., 240., 240., 190., 120.]
LIM = [(-.25, .25), (-.76, .76), (0.03, 1.95), (-1.28, .93), (-.47, .47), (-.42, .42)]
P = dict(T=0.36, H=0.86, W=0.16, V=1.2, yr=0.65, yfr=0.25, toe=0.12, ffy=1.0, acc=0.6, clr=0.09, ubz=0.20,
         kpz=120., kdz=18., kpo=900., kdo=90., kpy=150., kdy=18.,
         KFP=100., KFR=60., pitch0=0.05, cop0=0.02, kcop=0.6,
         KP=[70., 90., 350., 700., 600., 150.], KD=[3., 4., 14., 32., 28., 8.])

def clip(x, a, b):
    return a if x < a else b if x > b else x
def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi
def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def mv(R, v):
    return (dot(R[0], v), dot(R[1], v), dot(R[2], v))
def mtv(R, v):
    return tuple(R[0][i]*v[0]+R[1][i]*v[1]+R[2][i]*v[2] for i in (0, 1, 2))
def rpy(r, p, y):
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    return ((cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr),
            (sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr),
            (-sp, cp*sr, cp*cr))
def col(R, i):
    return (R[0][i], R[1][i], R[2][i])
def rotx(R, a):
    c, s = cos(a), sin(a)
    return tuple((r[0], r[1]*c+r[2]*s, -r[1]*s+r[2]*c) for r in R)
def roty(R, a):
    c, s = cos(a), sin(a)
    return tuple((r[0]*c-r[2]*s, r[1], r[0]*s+r[2]*c) for r in R)
def rotz(R, a):
    c, s = cos(a), sin(a)
    return tuple((r[0]*c+r[1]*s, -r[0]*s+r[1]*c, r[2]) for r in R)
def add(a, b, k=1.):
    return (a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2])

def fk(R, side, q):
    """points relative to pelvis (world axes): hip, knee, ankle; axes by joint index; foot R"""
    hip = mv(R, (0., side*HY, HZ))
    A = [None]*6
    A[5] = col(R, 2); R = rotz(R, q[5])
    A[4] = col(R, 0); R = rotx(R, q[4])
    A[3] = col(R, 1); R = roty(R, q[3]); d1 = col(R, 2)
    knee = add(hip, d1, -L1)
    A[2] = col(R, 1); R = roty(R, q[2]); d2 = col(R, 2)
    ank = add(knee, d2, -L2)
    A[1] = col(R, 1); R = roty(R, q[1])
    A[0] = col(R, 0); R = rotx(R, q[0])
    return hip, knee, ank, A, R

def ik(R, side, d, fyaw, yaw, fp=0.):
    """d: ankle rel. pelvis, world axes. foot flat, with yaw fyaw and pitch fp"""
    v = mtv(R, d)
    v = (v[0], v[1]-side*HY, v[2]-HZ)
    qz = clip(wrap(fyaw-yaw), *LIM[5])
    c, s = cos(qz), sin(qz)
    x, y, z = c*v[0]+s*v[1], -s*v[0]+c*v[1], v[2]
    r = clip(atan2(y, -z), *LIM[4])
    dep = hypot(y, z)
    L = clip(hypot(x, dep), 0.45, 0.836)
    k = math.pi - acos((L1*L1+L2*L2-L*L)/(2*L1*L2))
    h = atan2(-x, dep) - atan2(L2*sin(k), L1+L2*cos(k))
    # shin orientation, then ankle to make sole flat
    Rs = roty(rotx(rotz(R, qz), r), h+k)
    n = mtv(Rs, (0., 0., 1.))          # world up in shin frame = Ry(ap)Rx(ar) z
    ar = -math.asin(clip(n[1], -1, 1))
    ap = atan2(n[0], n[2]) + fp
    return [clip(ar, *LIM[0]), clip(ap, *LIM[1]), k, clip(h, *LIM[3]), r, qz]

def unit(k):
    k = k.lower()
    if 'deg' in k or 'dps' in k: return math.pi/180
    if k.endswith('_mm') or 'mmps' in k: return 1e-3
    if k.endswith('_cm') or 'cmps' in k: return 1e-2
    return 1.
JN = ['ankle_roll', 'ankle_pitch', 'knee', 'hip_pitch', 'hip_roll', 'hip_yaw']
def jidx(k):
    k = k.lower().replace('-', '_').replace('.', '_')
    for i, a in enumerate(JN):
        if a in k:
            left = k.startswith('l') or k.endswith('_l') or 'left' in k
            return i+(6 if left else 0)
    return None
def isvel(k):
    k = k.lower()
    return 'vel' in k or 'dps' in k or 'mps' in k or 'speed' in k or 'rate' in k or 'gyro' in k or 'omega' in k or 'rad_s' in k or 'm_s' in k or k in ('dq', 'qd', 'v', 'w')
def num(v): return isinstance(v, (int, float))
def decode(s):
    """read a state whose fields were renamed, nested or given in other units"""
    n = {}
    def joints(k, v):
        if isinstance(v, dict):
            for a, b in v.items():
                i = jidx(a)
                if i is not None:
                    n['named'] = True
                    if isinstance(b, dict):
                        for c, d in b.items():
                            if num(d): n.setdefault('dq' if isvel(c) else 'q', [0.]*12)[i] = d*unit(c)
                    elif num(b): n.setdefault('dq' if isvel(k) else 'q', [0.]*12)[i] = b*unit(k)
                else: joints(a, b)
        elif isinstance(v, (list, tuple)) and len(v) == 12:
            n['dq' if isvel(k) else 'q'] = [a*unit(k) for a in v]
    def walk(k, v):
        kl = k.lower()
        if isinstance(v, dict):
            ks = {a.lower(): b for a, b in v.items()}
            if len(ks) == 2 and all(a[0] in 'lr' for a in ks) and not any(isinstance(b, (dict, list)) for b in ks.values()):
                n['contact'] = [int(float([b for a, b in ks.items() if a[0] == 'l'][0]) > 0), int(float([b for a, b in ks.items() if a[0] == 'r'][0]) > 0)]
                return
            if any(jidx(a) is not None for a in v) or 'joint' in kl or 'motor' in kl: joints(k, v); return
            for a, b in v.items(): walk(a, b)
        elif isinstance(v, (list, tuple)):
            u = unit(k)
            if len(v) == 12: joints(k, v)
            elif len(v) == 3:
                if 'gyro' in kl or 'omega' in kl or 'ang' in kl and isvel(k): t = ('wx', 'wy', 'wz')
                elif isvel(k): t = ('vx', 'vy', 'vz')
                elif 'rpy' in kl or 'euler' in kl or 'att' in kl or 'orient' in kl: t = ('roll', 'pitch', 'yaw')
                else: t = ('x', 'y', 'z')
                for a, b in zip(t, v): n[a] = b*u
            elif len(v) == 2:
                if 'contact' in kl or 'feet' in kl or 'foot' in kl or 'touch' in kl: n['contact'] = [int(v[0]), int(v[1])]
                else: n['goal'] = [a*u for a in v]
        elif isinstance(v, str):
            if v.lower() in ('ok', 'down', 'fallen', 'up', 'upright', 'fall'): n['status'] = 'ok' if v.lower() in ('ok', 'up', 'upright') else 'down'
        elif num(v):
            u = unit(k); b = kl.split('_')[0]
            if b in ('seq', 't', 'tick', 'ticks'): n['t'] = v
            elif b in ('roll', 'pitch', 'yaw', 'x', 'y', 'z', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz'): n[b] = v*u
    for k, v in s.items(): walk(k, v)
    n.setdefault('status', 'ok')
    return n

def _prof():
    n = 400; r = 0.08; a = []
    for i in range(n+1):
        u = i/n
        a.append(min(1., u/r, (1-u)/r, abs(u-0.5)/r) * (1 if u < 0.5 else -1))
    v = [0.]; p = [0.]
    for i in range(n): v.append(v[-1]+(a[i]+a[i+1])/2/n)
    for i in range(n): p.append(p[-1]+(v[i]+v[i+1])/2/n)
    return [q/p[-1] for q in p]
PROF = _prof()
def prof(u):
    if u <= 0: return 0.
    if u >= 1: return 1.
    k = u*400; i = int(k)
    return PROF[i]+(PROF[i+1]-PROF[i])*(k-i)

class Controller:
    def __init__(self):
        self.note = []
        self.p = dict(P); self.fell = False; self.rat = {1: 1., -1: 1.}; self.imp = None
        self.bp = 0.; self.br = 0.; self.kg = {1: 1.08, -1: 1.08}; self.eza = 0.; self.slip = 0.1; self.V = P['V']; self.Vm = 1.21; self.trouble = False; self.tt = -9.; self.osc = 0.; self.p0 = None
        self.t0 = None
        self.reset()

    def reset(self):
        self.st = -1      # stance side: +1 left, -1 right
        self.t0 = None
        self.v = 0.3; self.osc = 0.; self.slip = 0.1
        self.trouble = False
        if self.fell: self.V = min(self.V, 0.9)
        self.fell = True
        self.nstep = 0
        self.yrf = 0.; self.iz = 0.; self.vf = 0.
        self.va = 0.3; self.vr = 0.3; self.psw = None; self.bf = -0.08; self.bl = 0.037; self.learn = False
        self.ydes = None

    def begin(self, t, foot, yaw):
        self.ts = t
        self.lift = foot
        self.lyaw = yaw
        self.tgt = None
        self.down = 0.

    def norm(self, s):
        if 'status' in s and 'q' in s and 'x' in s:
            self.ql = s['q']; n = s
        else:
            n = decode(s)
        if n is not s or getattr(self, 'swap', False):
            q, dq = n['q'], n['dq']
            if not hasattr(self, 'swap'):
                e0 = sum((a-b)**2 for a, b in zip(q, self.ql)); e1 = sum((a-b)**2 for a, b in zip(q[6:]+q[:6], self.ql))
                self.swap = e1 < 0.3*e0 and not n.get('named')
                self.fwinfo = [round(e0, 4), round(e1, 4)]
            if self.swap: n = dict(n, q=q[6:]+q[:6], dq=dq[6:]+dq[:6])
        return n

    def act(self, s):
        try:
            c = self._act(self.norm(s))
            if getattr(self, 'swap', False): c = c[6:]+c[:6]
            if hasattr(self, 'fwinfo'): self.note = self.note+self.fwinfo
            return c
            return self._act(s)
        except Exception as e:
            self.note = repr(e)+repr(s)[:900]
            return None

    def _act(self, s):
        P = self.p
        if s['status'] != 'ok':
            self.reset(); return [0.]*12
        t = s['t']/500.
        q, dq = s['q'], s['dq']
        roll, pitch, yaw = s['roll']-self.br, s['pitch']-self.bp, s['yaw']
        x, y, z, vx, vy, vz = (s[k] for k in ('x', 'y', 'z', 'vx', 'vy', 'vz'))
        R = rpy(roll, pitch, yaw)
        off = {-1: 0, 1: 6}
        K = {}
        for sd in (-1, 1):
            o = off[sd]
            K[sd] = fk(R, sd, q[o:o+6])
        goal = s['goal']
        gx, gy = goal[0]-x, goal[1]-y
        hd = atan2(gy, gx)
        if self.t0 is None:
            self.t0 = t; self.ydes = yaw
            a = K[-self.st][2]
            self.begin(t, (x+a[0], y+a[1], z+a[2]), yaw)
        T = P['T']
        dt = 0.002
        self.yrf += dt/0.2*(clip(2.5*wrap(hd-self.ydes), -P['yr'], P['yr'])-self.yrf)
        self.ydes = wrap(self.ydes + self.yrf*dt)
        herr = wrap(hd-yaw)
        # cruise speed: creep up while the yaw is calm, back off when it starts to swing
        self.osc += dt/0.8*(min(abs(s['wz']), 6.)-self.osc)
        if self.osc > 0.9 or self.slip > 0.32:
            if not self.trouble:
                self.trouble = True
                self.V = max(min(self.V, self.v), 0.7)
                if t-self.tt > 6.:
                    self.Vm = clip(min(self.va, self.V)-0.13, min(self.Vm, 0.9 if self.slip < 0.3 else 0.62), self.Vm)
                self.tt = t
            self.V = max(self.V-0.4*dt, min(self.V, 0.72 if self.slip < 0.3 else 0.58))
        else:
            if self.osc > 0.7 and self.V > 1.1: self.V = max(1.1, min(self.V, self.v+0.05)-0.25*dt)
            if self.osc < 0.6 and self.slip < 0.25:
                self.trouble = False
                self.Vm = min(self.Vm+(0.03 if self.Vm < 1.05 else 0.012 if self.Vm < 1.22 else 0.003)*dt, 1.7)
                self.V = max(self.V, min(self.V+0.2*dt, self.Vm))
        vt = self.V*clip(1.25-abs(herr), 0.4, 1.)
        self.v += clip(vt-self.v, -1.5*dt, P['acc']*dt)
        self.vf += dt/0.3*(vx*cos(self.ydes)+vy*sin(self.ydes)-self.vf)
        self.v = max(self.v, min(self.vf-0.25, 2.2))
        ph = (t-self.ts)/T
        con = {1: s['contact'][0], -1: s['contact'][1]}
        # --- switch
        sw = -self.st
        if (con[sw] and ph > 0.7) or ph > 1.4:
            self.st = sw; sw = -sw; self.nstep += 1
            if self.psw:
                d = ((x-self.psw[0])*cos(self.ydes)+(y-self.psw[1])*sin(self.ydes))/max(t-self.psw[2], .1)
                self.va += 0.5*(d-self.va); self.vr += 0.5*(self.v-self.vr)
            self.psw = (x, y, t)
            a = K[sw][2]; Rf = K[sw][4]
            self.begin(t, (x+a[0], y+a[1], z+a[2]), atan2(Rf[1][0], Rf[0][0]))
            ph = 0.; self.learn = True
        st = self.st
        hip, knee, ank, A, Rf = K[st]
        H = P['H']
        w = sqrt(G/H)
        # --- capture point relative to stance reference (foot centre)
        c, sn = cos(self.ydes), sin(self.ydes)
        fx, fy = Rf[0][0], Rf[1][0]
        n = hypot(fx, fy) or 1.; fx /= n; fy /= n
        cx, cy = ank[0]+P['cop0']*fx, ank[1]+P['cop0']*fy    # rel. pelvis
        xi = (-cx+vx/w, -cy+vy/w)                        # rel. centre
        trem = max(T*(1-ph), 0.)
        # reference xi in this step for in-foot feedback
        eT = exp(w*T)
        Lx = self.v*T
        bx = Lx/(eT-1); by = P['W']/(eT+1)
        ew = exp(w*T*min(ph, 1.))
        rf, rl = bx*ew, -st*by*ew
        xf, xl = c*xi[0]+sn*xi[1], -sn*xi[0]+c*xi[1]
        k = P['kcop']
        cf = clip(k*(xf-rf), -0.045, 0.045); cl = clip(k*(xl-rl), -0.035, 0.035)
        copw = (c*cf-sn*cl, sn*cf+c*cl)
        if self.learn and ph > 0.12:
            self.learn = False
            if self.nstep > 2:
                self.bf = clip(self.bf+0.05*clip(self.va-self.vr, -.4, .4)/max(self.v, .7), -0.11, 0.06)
                self.bl = clip(self.bl+0.15*clip(-st*xl-by*ew, -.1, .1), -0.05, 0.08)
        if 0.25 < ph < 0.65 and con[st] and not con[-st]:
            ep = -Rf[2][0]; er = Rf[2][1]
            if abs(ep) < 0.3 and abs(er) < 0.3:
                self.bp = clip(self.bp+dt/0.15*clip(ep, -.1, .1), -.3, .3)
                self.br = clip(self.br+dt/0.15*clip(er, -.1, .1), -.3, .3)
        if ph < 0.2: self.p0 = None
        elif con[st]:
            if self.p0 is None: self.p0 = (x+cx, y+cy, t)
            elif ph > 0.7 and len(self.p0) == 3 and t-self.p0[2] > 0.12:
                sv = hypot(x+cx-self.p0[0], y+cy-self.p0[1])/(t-self.p0[2])
                self.slip += 0.25*(min(sv, 1.)-self.slip); self.p0 += (0,)
        # --- predicted xi at touchdown and foot target
        g = exp(w*trem)
        pf, pl = cf+(xf-cf)*g, cl+(xl-cl)*g
        tf = pf - bx + self.bf*self.v
        tl = pl + sw*(by - self.bl)
        # reach limits, relative to stance foot
        tl = sw*clip(sw*tl, 0.13, 0.60)
        tf = clip(tf, -0.55, 0.95)
        # world ankle target
        ax = x+cx+c*tf-sn*tl - P['cop0']*c
        ay = y+cy+sn*tf+c*tl - P['cop0']*sn
        if self.tgt is None:
            self.tgt = [ax, ay]
        al = 0.05
        self.tgt[0] += al*(ax-self.tgt[0]); self.tgt[1] += al*(ay-self.tgt[1])
        # --- swing trajectory
        def traj(ph):
            b = prof(ph/0.96)
            if ph < 0.4:
                uu = clip(ph/0.4, 0, 1); zz = LF+P['clr']*(uu*uu*(3-2*uu))
                zz = max(zz, self.lift[2]*(1-uu)+zz*uu)
            else:
                uu = clip((ph-0.4)/0.6, 0, 1); zz = LF+P['clr']*(1-uu*uu*(3-2*uu))
            if ph > 0.92: zz -= (ph-0.92)*T*0.5
            px = self.lift[0]+(self.tgt[0]-self.lift[0])*b; py = self.lift[1]+(self.tgt[1]-self.lift[1])*b
            ex, ey = px-x-ank[0], py-y-ank[1]
            f_, l_ = c*ex+sn*ey, sw*(-sn*ex+c*ey)
            need = 0.14-0.4*max(0., abs(f_)-0.15)
            if l_ < need:
                l_ = sw*(need-l_)*min(1., ph/0.15)
                px -= sn*l_; py += c*l_
            return (px, py, zz)
        h = 0.01
        yf = self.ydes+sw*P['toe']
        cmd = [0.]*12
        d0 = traj(ph); d1 = traj(ph+h/T)
        fp = 0.
        q0 = ik(R, sw, (d0[0]-x, d0[1]-y, d0[2]-z), yf, yaw, fp)
        wz_ = clip(s['wz'], -6, 6)*h
        R1 = rpy(roll, pitch, yaw+wz_)
        q1 = ik(R1, sw, (d1[0]-x-vx*h, d1[1]-y-vy*h, d1[2]-z-vz*h), yf, yaw+wz_, fp)
        d2 = traj(ph+2*h/T)
        R1 = rpy(roll, pitch, yaw+2*wz_)
        q2 = ik(R1, sw, (d2[0]-x-2*vx*h, d2[1]-y-2*vy*h, d2[2]-z-2*vz*h), yf, yaw+2*wz_, fp)
        o = off[sw]
        shp, skn, san, SA, SR = K[sw]
        mt = add(shp, add(knee, hip, -1), 0) ; mt = tuple(0.55*shp[i]+0.45*skn[i] for i in range(3))
        ms = tuple(0.55*skn[i]+0.45*san[i] for i in range(3))
        orig = [san, san, skn, shp, shp, shp]
        INER = [.08, .08, .45, 1.9, 1.7, .15]
        tsw = [0.]*6
        for i in range(6):
            a = SA[i]; p0 = orig[i]
            gt = 0.
            for m, pc, lo in ((MT, mt, 3), (MS, ms, 2), (MF, san, 0)):
                if i >= lo:
                    # axis . (r x (0,0,-mg)) negated
                    rx, ry = pc[0]-p0[0], pc[1]-p0[1]
                    gt += m*G*(a[0]*ry - a[1]*rx)
            v0 = clip((q1[i]-q0[i])/h, -14, 14)
            acc = clip((q2[i]-2*q1[i]+q0[i])/(h*h), -150, 150)
            tau = P['KP'][i]*(q0[i]-q[o+i]) + P['KD'][i]*(v0-dq[o+i]) + gt + 1.8*dq[o+i] + 0.7*INER[i]*acc
            tau = clip(tau, -TQ[i], TQ[i])
            tsw[i] = tau
            cmd[o+i] = clip(tau/TQ[i]*(self.kg[sw] if i == 2 else 1.), -1, 1)
        # --- stance
        W = mv(R, (s['wx'], s['wy'], s['wz']))
        cyw, syw = cos(yaw), sin(yaw)
        ep, er = P['pitch0']-pitch, -roll
        wr, wp = cyw*W[0]+syw*W[1], -syw*W[0]+cyw*W[1]
        nr = clip(P['kpo']*er-P['kdo']*wr, -150, 150)
        npp = clip(P['kpo']*ep-P['kdo']*wp, -170, 170)
        nz = clip(P['kpy']*wrap(self.ydes-yaw)-P['kdy']*(W[2]-self.yrf), -70, 70)
        N = [cyw*nr-syw*npp, syw*nr+cyw*npp, nz]
        # hip moment of the swing leg on the pelvis: M.a_i = tau_i with a_yaw, a_roll, (z x roll) orthonormal
        ay = cross(SA[5], SA[4]); rr = q[off[sw]+4]
        be = (tsw[3]-tsw[5]*sin(rr))/cos(rr)
        for j in range(3): N[j] += tsw[4]*SA[4][j]+tsw[5]*SA[5][j]+be*ay[j]
        N[2] += tsw[3]*SA[3][2]   # stands in for the unmodelled part of the swing yaw reaction
        com = col(R, 2); ub = P['ubz']
        N[0] += MU*G*com[1]*ub + ML*G*shp[1]
        N[1] -= MU*G*com[0]*ub + ML*G*shp[0]
        k = ML*0.45/(h*h)
        Fr = (-k*(d2[0]-2*d1[0]+d0[0]), -k*(d2[1]-2*d1[1]+d0[1]), 0.)
        mr = cross(shp, Fr)
        N[0] -= mr[0]; N[1] -= mr[1]; N[2] -= P['ffy']*mr[2]
        ez = H-z
        self.iz = clip(self.iz+ez*dt*150, -3., 8.)
        Fz = (MU+ML)*(G+self.iz+clip(P['kpz']*ez, -6, 10)-P['kdz']*vz)
        Fz = clip(Fz, 150., 1300.)
        # weak knee: compare, side by side, the lift a stance gave with the lift that was asked for
        if ph < 0.15: self.imp = None
        elif con[st]:
            if self.imp is None: self.imp = [t, vz, 0., 0]
            m_ = self.imp
            if m_[3] >= 0:
                m_[2] += Fz/(MU+ML); m_[3] += 1
                if ph > 0.8 and t-m_[0] > 0.12:
                    ra = clip(((vz-m_[1])/(t-m_[0])+G)/(m_[2]/m_[3]), 0.3, 1.5)
                    m_[3] = -1
                    if self.nstep > 3:
                        self.rat[st] += 0.4*(ra-self.rat[st])
                        lr = math.log(self.rat[-st]/self.rat[st])
                        if abs(lr) > 0.12: self.kg[st] = clip(self.kg[st]*exp(0.3*clip(lr, -.5, .5)), 1.08, 2.5)
        copx, copy = cx+copw[0], cy+copw[1]
        rx, ry, rz = -copx, -copy, -(ank[2]-LF)
        Fx = (rx*Fz-N[1])/rz; Fy = (N[0]+ry*Fz)/rz
        fm = 0.75*Fz; ff = hypot(Fx, Fy)
        if ff > fm: Fx *= fm/ff; Fy *= fm/ff
        F = (Fx, Fy, Fz)
        # ground yaw moment within foot friction (about the CoP)
        mz = N[2] - copx*Fy + copy*Fx
        ml = P['yfr']*Fz
        N[2] += clip(mz, -ml, ml) - mz
        o = off[st]
        orig = [ank, ank, knee, hip, hip, hip]
        for i in range(6):
            p0 = orig[i]
            m = cross((-p0[0], -p0[1], -p0[2]), F)
            tau = -dot(A[i], (N[0]+m[0], N[1]+m[1], N[2]+m[2])) + 1.8*dq[o+i]
            if i == 2 and q[o+2] < 0.12: tau += 300*(0.12-q[o+2])
            if i < 2 and con[st]:
                e = -Rf[2][0] if i == 1 else Rf[2][1]
                wf = tuple(W[j]+sum(A[m_][j]*dq[o+m_] for m_ in range(6)) for j in range(3))
                rate = dot(wf, A[i])
                kk = P['KFP'] if i == 1 else P['KFR']
                tau += clip(-kk*e-0.04*kk*rate, -60, 60)
            if i == 2: tau *= self.kg[st]
            cmd[o+i] = clip(tau/TQ[i], -1, 1)
        self.dbg = (st, ph, xf-rf, xl-rl, tf, tl, Fz, q0, tsw)
        Rfs = Rf
        self.note = [st, round(ph, 2), round(self.v, 2), round(self.V, 2), round(self.osc, 2), round(xf, 3), round(rf, 3), round(xl, 3), round(rl, 3), round(tf, 3), round(tl, 3),
                     round(Fz), round(npp), round(nr), round(-Rfs[2][0], 3), round(Rfs[2][1], 3), round(z+ank[2], 3),
                     round(d0[0]-x-san[0], 3), round(d0[1]-y-san[1], 3), round(d0[2]-z-san[2], 3), round(self.iz, 2), round(self.bf, 3), round(self.slip, 2), round(self.va, 2), round(self.bl, 3), round(mz), round(self.bp, 3), round(self.br, 3), round(self.kg[1], 2), round(self.kg[-1], 2), round(q[o+5], 2)]
        return cmd
