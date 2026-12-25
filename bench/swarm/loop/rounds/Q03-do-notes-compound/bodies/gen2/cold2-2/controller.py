import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import Reader
from math import sin, cos, atan2, acos, sqrt, exp, pi, hypot, asin
DT = 0.002
LIM = (90., 140., 180., 180., 110., 80.) * 2
G = 9.81
MT, ML = 31.0, (4.5, 3.0, 1.2)
P = dict(T=0.38, vmax=1.7, W=0.14, zdes=0.865, clr=0.07, acc=0.8, kcop=1.3, cx0=0.03,
         ztc=0.20, kpr=700., kdr=60., kpp=700., kdp=60., kpy=80., kdy=16., kz=6000., dz=900.,
         pitch0=0.03, yawrate=1.6, alat=3.0, oxl=0.06, bow=0.0)


def clip(x, a, b):
    return a if x < a else b if x > b else x


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def mul(A, B):
    a0, a1, a2, a3, a4, a5, a6, a7, a8 = A
    b0, b1, b2, b3, b4, b5, b6, b7, b8 = B
    return (a0*b0+a1*b3+a2*b6, a0*b1+a1*b4+a2*b7, a0*b2+a1*b5+a2*b8,
            a3*b0+a4*b3+a5*b6, a3*b1+a4*b4+a5*b7, a3*b2+a4*b5+a5*b8,
            a6*b0+a7*b3+a8*b6, a6*b1+a7*b4+a8*b7, a6*b2+a7*b5+a8*b8)


def app(A, x, y, z):
    return (A[0]*x+A[1]*y+A[2]*z, A[3]*x+A[4]*y+A[5]*z, A[6]*x+A[7]*y+A[8]*z)


def tr(A):
    return (A[0], A[3], A[6], A[1], A[4], A[7], A[2], A[5], A[8])


def Rx(a):
    c, s = cos(a), sin(a)
    return (1., 0., 0., 0., c, -s, 0., s, c)


def Ry(a):
    c, s = cos(a), sin(a)
    return (c, 0., s, 0., 1., 0., -s, 0., c)


def Rz(a):
    c, s = cos(a), sin(a)
    return (c, -s, 0., s, c, 0., 0., 0., 1.)


def fk(R, q, side):
    """R pelvis rotation; returns hip,knee,ankle pos, axes, link coms, foot rotation (relative to pelvis origin)"""
    h = app(R, 0., 0.105 * side, -0.06)
    A0 = mul(R, Rz(q[0]))
    A1 = mul(A0, Rx(q[1]))
    A2 = mul(A1, Ry(q[2]))
    k = (h[0]-.4*A2[2], h[1]-.4*A2[5], h[2]-.4*A2[8])
    A3 = mul(A1, Ry(q[2]+q[3]))
    a = (k[0]-.4*A3[2], k[1]-.4*A3[5], k[2]-.4*A3[8])
    A4 = mul(A1, Ry(q[2]+q[3]+q[4]))
    F = mul(A4, Rx(q[5]))
    ey = (A1[1], A1[4], A1[7])
    axes = ((A0[2], A0[5], A0[8]), (A1[0], A1[3], A1[6]), ey, ey, ey, (A4[0], A4[3], A4[6]))
    f = app(F, 0.035, 0., -0.03)
    coms = (((h[0]+k[0])/2, (h[1]+k[1])/2, (h[2]+k[2])/2), ((a[0]+k[0])/2, (a[1]+k[1])/2, (a[2]+k[2])/2),
            (a[0]+f[0], a[1]+f[1], a[2]+f[2]))
    return (h, h, h, k, a, a), axes, coms, F


def ik(R, p, yawf, pitchf, side):
    """ankle target p in heading frame rel. pelvis; foot yaw/pitch in heading frame"""
    Rt = tr(R)
    d = app(Rt, *p)
    q0 = clip(yawf, -0.42, 0.42)
    x, y, z = d[0], d[1]-0.105*side, d[2]+0.06
    c, s = cos(q0), sin(q0)
    x, y = c*x+s*y, -s*x+c*y
    q1 = clip(atan2(y, -z), -0.48, 0.48)
    zl = hypot(y, z)
    L = hypot(x, zl)
    k = 2*acos(clip(L/0.8, 0.3, 0.9995))
    phi = atan2(-x, zl)
    q2 = clip(phi-k/2, -1.3, 0.95)
    Gm = mul(mul(Rx(-q1), Rz(-q0)), mul(Rt, mul(Rz(yawf), Ry(pitchf))))
    sp = atan2(-Gm[6], Gm[0])
    r = atan2(-Gm[5], Gm[4])
    return (q0, q1, q2, k, clip(sp-q2-k, -0.78, 0.78), clip(r, -0.43, 0.43))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def chain_tau(ps, axes, coms, forces, c=None, F=None, Mz=0.):
    """torque balancing: link k needs net non-gravity force forces[k]; optional ground force F at c"""
    out = []
    for i in range(6):
        p, a = ps[i], axes[i]
        mx = my = mz = 0.
        for k in range(0 if i < 3 else (1 if i == 3 else 2), 3):
            r, f = coms[k], forces[k]
            v = cross((r[0]-p[0], r[1]-p[1], r[2]-p[2]), f)
            mx += v[0]; my += v[1]; mz += v[2]
        if F is not None:
            v = cross((c[0]-p[0], c[1]-p[1], c[2]-p[2]), F)
            mx -= v[0]; my -= v[1]; mz -= v[2]+Mz
        out.append(a[0]*mx+a[1]*my+a[2]*mz)
    return out


class Controller:
    def __init__(self):
        self.p = dict(P)
        self.read = Reader()
        self.note = [0]
        self.br = self.bp = 0.
        self.kg = [1., 1.]; self.d0 = [0., 0.]; self.dd = [0., 0.]; self.n = [0, 0]
        self.vz0 = None; self.imp = self.tot = 0.
        self.reset()

    def reset(self):
        self.st = None
        self.v = 0.
        self.w2 = 0.
        self.mI = 0.
        self.Td = P['T']*0.8

    def act(self, S):
        try:
            return self.act_(self.read(S))
        except Exception as e:
            self.note = repr(e)+repr(S)[:1500]
            return None

    def act_(self, S):
        if S['status'] != 'ok':
            self.reset()
            return [0.]*12
        P = self.p
        q, dq = S['q'], S['dq']
        roll, pitch, yaw = S['roll']-self.br, S['pitch']-self.bp, S['yaw']
        wx, wy, wz = S['wx'], S['wy'], S['wz']
        X, Y, z = S['x'], S['y'], S['z']
        cy, sy = cos(yaw), sin(yaw)
        self.z = z
        vx, vy = cy*S['vx']+sy*S['vy'], -sy*S['vx']+cy*S['vy']
        R = mul(Ry(pitch), Rx(roll))
        q = [float(a) for a in q]
        legs = [fk(R, q[:6], 1), fk(R, q[6:], -1)]
        con = S['contact']
        T = P['T']

        def w2h(pw):
            dx, dy = pw[0]-X, pw[1]-Y
            return cy*dx+sy*dy, -sy*dx+cy*dy

        def h2w(px, py):
            return X+cy*px-sy*py, Y+sy*px+cy*py
        # com
        m = MT
        tc = app(R, 0., 0., P['ztc'])
        cx, cyy, cz = MT*tc[0], MT*tc[1], MT*tc[2]
        for l in legs:
            for k in range(3):
                mk = ML[k]; r = l[2][k]
                cx += mk*r[0]; cyy += mk*r[1]; cz += mk*r[2]
        m += 2*sum(ML)
        cx /= m; cyy /= m; cz /= m
        cvx = vx + wy*cz
        cvy = vy - wx*cz

        if self.st is None:
            self.st = 1; self.t = 0.; self.new_swing(legs, h2w, yaw)
            self.fvx, self.fvy = cvx, cvy
            self.yawd = yaw
            self.vw = [0., 0.]
        self.fvx += 0.3*(cvx-self.fvx); self.fvy += 0.3*(cvy-self.fvy)
        self.t += DT
        sw = 1-self.st
        if con[sw] and self.t > 0.62*T:
            self.st = sw; sw = 1-sw
            self.Td = clip(self.Td+0.25*(self.t-self.Td), 0.7*T, 1.15*T); self.t = 0.; self.new_swing(legs, h2w, yaw)
        Td = self.Td
        t = self.t
        st = self.st
        side = 1 if st == 0 else -1     # +1 left stance
        # desired velocity
        gx, gy = S['goal'][0]-X, S['goal'][1]-Y
        head = atan2(gy, gx)
        vt = P['vmax']*clip(1.25-0.6*abs(wrap(head-self.yawd)), 0.4, 1.)
        vt *= clip(1.35-1.4*abs(wrap(self.yawd-yaw)), 0.08, 1.)
        # yaw wobble: slow down until it has died away
        self.w2 += DT/0.6*(wz*wz-self.w2)
        vt *= clip(1.25-0.22*sqrt(self.w2), 0.35, 1.)
        self.v += clip(vt-self.v, -3.0*DT, P['acc']*DT)
        ax, ay = self.v*cos(head)-self.vw[0], self.v*sin(head)-self.vw[1]
        k = min(1., P['alat']*DT/max(hypot(ax, ay), 1e-6))
        self.vw[0] += k*ax; self.vw[1] += k*ay
        e = wrap((atan2(self.vw[1], self.vw[0]) if self.v > 0.2 else head)-self.yawd)
        yrate = clip(6*e, -P['yawrate'], P['yawrate'])
        self.yawd += yrate*DT
        self.yawd = yaw+clip(wrap(self.yawd-yaw), -0.7, 0.7)
        vdx, vdy = cy*self.vw[0]+sy*self.vw[1], -sy*self.vw[0]+cy*self.vw[1]
        vdx, vdy = max(vdx, -0.1), clip(vdy, -0.6, 0.6)
        # DCM
        zc = max(z+cz, 0.6)
        w = sqrt(G/zc)
        xi, yi = cx+self.fvx/w, cyy+self.fvy/w
        E = exp(w*Td)
        bx = vdx*Td/(E-1)
        W = P['W']
        byn = vdy*Td/(E-1)
        A = legs[st]
        ank = A[0][4]
        Fy = atan2(A[3][3], A[3][0])
        cF, sF = cos(Fy), sin(Fy)
        fx, fy = ank[0]+P['cx0']*cF, ank[1]+P['cx0']*sF
        ew = exp(w*min(t, Td))
        ex = xi-fx-bx*ew
        ey = yi-fy-(byn-side*W/(1+E))*ew
        # cop in foot frame
        ox = clip(P['kcop']*(cF*ex+sF*ey), -P['oxl'], P['oxl'])
        oy = clip(P['kcop']*(-sF*ex+cF*ey), -0.035, 0.035)
        copx, copy = fx+cF*ox-sF*oy, fy+sF*ox+cF*oy
        rem = max(Td-t, 0.)
        er = exp(w*rem)
        xT, yT = copx+(xi-copx)*er, copy+(yi-copy)*er
        # next foot (sw side) in heading frame, relative to present pelvis
        nx = xT-bx-P['cx0']
        ny = yT-byn-side*W/(1+E)
        lat = (ank[1]-ny)*side
        if lat < 0.12:
            ny = ank[1]-side*0.12
        elif lat > 0.5:
            ny = ank[1]-side*0.5
        nx = clip(nx, vx*rem-0.42, vx*rem+0.42)
        # swing
        tgt = h2w(nx, ny)
        fyaw = self.yawd+yrate*0.5*T
        dl = 0.008
        Q = []; FK = []; B = legs[sw]
        for i in range(3):
            tt = t+(i)*dl
            ph = clip(tt/(0.95*T), 0., 1.)
            pp = min(ph/0.84, 1.); s = 0.5*pp*pp*pp*(10-15*pp+6*pp*pp)+0.25*(1-cos(pi*pp))
            pz = 0.06+P['clr']*16*(ph*(1-ph))**2 + (self.p0[2]-0.06)*(1-ph)**2*(1+2*ph) - 0.012*s
            if tt > 0.95*T:
                pz -= 0.4*(tt-0.95*T)
            wxp = self.p0[0]+(tgt[0]-self.p0[0])*s
            wyp = self.p0[1]+(tgt[1]-self.p0[1])*s
            hx, hy = w2h((wxp, wyp))
            hy -= side*P['bow']*16*(s*(1-s))**2
            hx -= vx*i*dl; hy -= vy*i*dl
            fp = self.p0[3]*(1-pp)**2*(1+2*pp)-0.06*s
            yf = self.p0[4]+wrap(fyaw-self.p0[4])*s
            qd = ik(R, (hx, hy, pz-z), clip(wrap(yf-yaw), -0.25, 0.25), fp, -side)
            Q.append(qd)
            if i == 0:
                dbg = (hx-B[0][4][0], hy-B[0][4][1], pz, B[0][4][2]+z, asin(clip(-B[3][6], -1, 1)))
            c3 = fk(R, qd, -side)[2]
            # world-ish positions (add pelvis motion)
            FK.append([(r[0]+vx*i*dl, r[1]+vy*i*dl, r[2]) for r in c3])
        fr = []
        Mx = My = Mzz = 0.
        for k in range(3):
            ac = [clip((FK[2][k][j]-2*FK[1][k][j]+FK[0][k][j])/dl/dl, -60, 60) for j in range(3)]
            fr.append((ML[k]*ac[0], ML[k]*ac[1], ML[k]*(ac[2]+G)))
            r = legs[sw][2][k]
            v = cross((r[0]-cx, r[1]-cyy, r[2]-cz), (ML[k]*ac[0], ML[k]*ac[1], ML[k]*ac[2]))
            Mx += v[0]; My += v[1]; Mzz += v[2]
        B = legs[sw]
        tsw = chain_tau(B[0], B[1], B[2], fr)
        so = 6*sw
        KP = (200., 500., 500., 350., 200., 120.); KD = (6., 18., 18., 10., 5., 3.)
        tau = [0.]*12
        for i in range(6):
            qdd = (Q[1][i]-Q[0][i])/dl
            tau[so+i] = tsw[i]+clip(0.09*(Q[2][i]-2*Q[1][i]+Q[0][i])/dl/dl, -20, 20)+KP[i]*(Q[0][i]-q[so+i])+KD[i]*clip(qdd-dq[so+i], -15, 15)+1.8*qdd
        tau[so+3] *= self.kg[sw]/min(self.kg)
        # stance wrench
        lead = 1.0
        Mx = clip(lead*Mx, -60, 60)+clip(P['kpr']*(0-roll)-P['kdr']*wx, -140, 140)
        My = clip(lead*My, -120, 120)+clip(P['kpp']*(P['pitch0']-pitch)-P['kdp']*wy, -140, 140)
        ye = wrap(self.yawd-yaw)
        Mz = clip(clip(Mzz, -25, 25)+P['kpy']*clip(ye, -0.25, 0.25)+P['kdy']*(yrate-wz), -40, 40)
        m *= min(self.kg)
        Fz = m*G+P['kz']*(P['zdes']-z)-P['dz']*S['vz']
        Fz = clip(Fz, 0.4*m*G, 1.8*m*G)
        h = zc
        dx, dy = copx-cx, copy-cyy
        FX = clip(-(My+dx*Fz)/h, -0.7*Fz, 0.7*Fz)
        FY = clip((Mx-dy*Fz)/h, -0.6*Fz, 0.6*Fz)
        c = (copx, copy, -z)
        # Mz about com includes force offset
        mzc = dx*FY-dy*FX
        Mg = clip(Mz-mzc, -32, 32)
        A = legs[st]
        tst = chain_tau(A[0], A[1], A[2], [(0., 0., k*G) for k in ML], c, (FX, FY, Fz), Mg)
        so = 6*st
        for i in range(6):
            tau[so+i] = tst[i]+1.0*dq[so+i]
        tau[so+3] *= self.kg[st]/min(self.kg)
        # knee strength estimate: commanded against measured vertical impulse, per leg
        if 0.15*Td < t < 0.8*Td and con[st] and not con[sw]:
            if self.vz0 is None:
                self.vz0 = [S['vz']]; self.imp = self.tot = 0.
            self.imp += (Fz/m-G)*DT; self.tot += Fz/m*DT
            self.vz0.append(S['vz'])
        elif self.vz0 is not None:
            L = self.vz0
            if len(L) > 60:
                d = (self.imp-(sum(L[-8:])-sum(L[:8]))/8)/self.tot
                self.dd[st] = d
                if S['t'] < 4900:
                    if S['t'] > 1500:
                        self.n[st] += 1
                        self.d0[st] += (d-self.d0[st])/self.n[st]
                elif self.n[st] > 3:
                    self.kg[st] = clip(self.kg[st]*(1+(1.7 if d-self.d0[st] > 0.08 else 0.8)*clip(d-self.d0[st], -0.15, 0.4)), 1., 3.)
            self.vz0 = None
        Fr = A[3]
        fpitch, froll = asin(clip(-Fr[6], -1, 1)), atan2(Fr[7], Fr[8])
        if con[st] and 0.3 < t/Td < 0.8 and Fz > 200 and abs(fpitch) < 0.2 and abs(froll) < 0.2:
            self.bp = clip(self.bp+7.*DT*clip(fpitch, -0.12, 0.12), -0.35, 0.35)
            self.br = clip(self.br+7.*DT*clip(froll, -0.12, 0.12), -0.35, 0.35)
        self.note = [round(float(u), 3) for u in (st, t, self.v, vx, vy, ex, ey, ox, oy, nx, ny, fpitch, froll, Fz, FX, FY,
                     wrap(head-yaw), ye, Mg, My, Mx, self.bp, self.br, con[0], con[1], self.Td, Mzz)+dbg+tuple(self.kg)+tuple(self.dd)+tuple(self.d0)]
        return [clip(float(tau[i])/LIM[i], -1., 1.) for i in range(12)]

    def new_swing(self, legs, h2w, yaw):
        l = legs[1-self.st]
        a = l[0][4]; F = l[3]
        wx, wy = h2w(a[0], a[1])
        self.p0 = (wx, wy, max(0.05, self.z+a[2]), asin(clip(-F[6], -1, 1)), yaw+atan2(F[3], F[0]))
