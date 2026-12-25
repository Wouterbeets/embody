import math
S, C = math.sin, math.cos
G = 9.81
P = dict(T=0.35, v=1.2, z=0.86, acc=0.6, width=0.16, uend=.95, yff=.1, lift=0.10, kpz=7000., kdz=900., kpt=700., kdt=70., mu=0.7,
         sw=0.8, yawrate=.8, ctorso=0.18, xoff=0.02, kiv=0.08, kpv=0.05, kf=.06, kfq=.2, ff=1.0, ucb=1., cop0=0., hcl=.42, quick=.5, kg=5., kiz=1500., imy=40., imx=12., kdl=.055, cb=.05, cf=.08, cl=.03, mxl=40., myl=150., mzmax=18., lead=.15)
P.update(v=1.4, mzmax=30, yawrate=0.65)
TM = [90., 140., 180., 180., 110., 80.]
LO = [math.radians(a) for a in (-25, -28, -75, -5, -45, -25)]
HI = [math.radians(a) for a in (25, 28, 55, 115, 45, 25)]
KP = [300., 700., 900., 350., 180., 100.]
KD = [15., 45., 50., 14., 4., 3.]
MT, MH, MS, MF = 31., 4.5, 3.0, 1.2
MTOT = MT + 2 * (MH + MS + MF)
HZ = -0.06


def clamp(v, a, b): return a if v < a else b if v > b else v
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def mv(R, v): return (R[0][0]*v[0]+R[0][1]*v[1]+R[0][2]*v[2], R[1][0]*v[0]+R[1][1]*v[1]+R[1][2]*v[2], R[2][0]*v[0]+R[2][1]*v[1]+R[2][2]*v[2])
def tmv(R, v): return (R[0][0]*v[0]+R[1][0]*v[1]+R[2][0]*v[2], R[0][1]*v[0]+R[1][1]*v[1]+R[2][1]*v[2], R[0][2]*v[0]+R[1][2]*v[1]+R[2][2]*v[2])
def mm(A, B): return tuple(tuple(A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j] for j in range(3)) for i in range(3))
def Rx(a): c, s = C(a), S(a); return ((1, 0, 0), (0, c, -s), (0, s, c))
def Ry(a): c, s = C(a), S(a); return ((c, 0, s), (0, 1, 0), (-s, 0, c))
def Rz(a): c, s = C(a), S(a); return ((c, -s, 0), (s, c, 0), (0, 0, 1))
def col(R, j): return (R[0][j], R[1][j], R[2][j])
def add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def rot(yaw, v): c, s = C(yaw), S(yaw); return (c*v[0]-s*v[1], s*v[0]+c*v[1])


class Leg:
    """Forward kinematics of one leg, relative to the pelvis origin, world axes."""
    def __init__(L, R, w, q, dq, side):
        o = mv(R, (0, side*0.105, HZ))
        R1 = mm(R, Rz(q[0])); R2 = mm(R1, Rx(q[1])); R3 = mm(R2, Ry(q[2])); R4 = mm(R3, Ry(q[3])); R5 = mm(R4, Ry(q[4])); R6 = mm(R5, Rx(q[5]))
        zt = col(R3, 2); zs = col(R4, 2)
        kn = (o[0]-.4*zt[0], o[1]-.4*zt[1], o[2]-.4*zt[2])
        an = (kn[0]-.4*zs[0], kn[1]-.4*zs[1], kn[2]-.4*zs[2])
        L.hip, L.knee, L.ank, L.Rf = o, kn, an, R6
        y = col(R2, 1)
        L.ax = (col(R, 2), col(R1, 0), y, y, y, col(R5, 0))
        L.o = (o, o, o, kn, an, an)
        L.ct = (o[0]-.18*zt[0], o[1]-.18*zt[1], o[2]-.18*zt[2])
        L.cs = (kn[0]-.18*zs[0], kn[1]-.18*zs[1], kn[2]-.18*zs[2])
        L.cf = add(an, mv(R6, (.035, 0, -.03)))
        # velocities relative to pelvis origin
        wt = w
        for j in range(3): a = L.ax[j]; wt = (wt[0]+a[0]*dq[j], wt[1]+a[1]*dq[j], wt[2]+a[2]*dq[j])
        ws = (wt[0]+y[0]*dq[3], wt[1]+y[1]*dq[3], wt[2]+y[2]*dq[3])
        vh = cross(w, o)
        L.vct = add(vh, cross(wt, sub(L.ct, o)))
        vk = add(vh, cross(wt, sub(kn, o)))
        L.vcs = add(vk, cross(ws, sub(L.cs, kn)))
        L.van = add(vk, cross(ws, sub(an, kn)))

    def tau(L, F, p, mz):
        out = []
        for j in range(6):
            o = L.o[j]
            m = cross(sub(p, o), F) if F else (0, 0, 0)
            mx, my = m[0], m[1]
            ks = ((L.ct, MH),) if j < 3 else ()
            for c, ma in ks + (((L.cs, MS),) if j < 4 else ()) + ((L.cf, MF),):
                mx -= (c[1]-o[1])*ma*G; my += (c[0]-o[0])*ma*G
            a = L.ax[j]
            out.append(-(a[0]*mx+a[1]*my+a[2]*(m[2]+mz)))
        return out


def ik(R, side, ank, fyaw, yaw, froll, fpitch):
    """ank: ankle target relative to pelvis origin (world axes)."""
    v = tmv(R, ank); v = (v[0], v[1]-side*0.105, v[2]-HZ)
    q0 = clamp(wrap(fyaw-yaw), LO[0], HI[0])
    c, s = C(q0), S(q0); x = c*v[0]+s*v[1]; y = -s*v[0]+c*v[1]; z = min(v[2], -0.2)
    q1 = clamp(math.atan2(y, -z), LO[1], HI[1])
    l = math.hypot(y, z); d = clamp(math.hypot(x, l), 0.3, 0.7985)
    q3 = math.acos(clamp((d*d-.32)/.32, -1, 1))
    q2 = math.atan2(-x, l) - q3/2
    return [q0, q1, clamp(q2, LO[2], HI[2]), q3, clamp(fpitch-q2-q3, LO[4], HI[4]), clamp(froll-q1, LO[5], HI[5])]


class Controller:
    def __init__(s):
        s.note = []
        s.t0 = 0; s.last = -1; s.br = 0.; s.bp = 0.
        s.reset(None)

    def reset(s, st):
        s.init = False; s.vc = [0., 0.]; s.bo = 0.; s.vf = 0.; s.cb = 0.; s.dis = 0.; s.vio = 0.; s.kg = [1., 1.]; s.vzp = None; s.iz = 0.; s.im = [0., 0.]; s.qrp = None; s.con = 0; s.side = 0

    def start(s, st, legs, t):
        s.init = True; s.st = 1  # stance leg index (right)
        s.t0 = t; s.T = 0.22; s.yd = st['yaw']; s.head = st['yaw']
        s.begin(legs, st)
        s.tstart = t

    def begin(s, legs, st):
        a = legs[1-s.st].ank
        s.p0 = (st['x']+a[0], st['y']+a[1], st['z']+a[2]-.06); s.tgt = None; s.qrp = None
        b = legs[s.st].ank
        s.sf = [st['x']+b[0], st['y']+b[1]]
        s.syaw = math.atan2(legs[s.st].Rf[1][0], legs[s.st].Rf[0][0])

    def act(s, st):
        try:
            if 't' not in st: st = s.convert(st)
            s.lastcmd = s.core(st)
        except Exception as e:
            s.note = 'ERR '+repr(e)[:200]+repr(st)[:2000]
        return s.lastcmd

    lastcmd = [0.]*12

    def convert(s, m):
        b, j = m['base'], m['joints']; o = {'t': m['seq'], 'status': m['state'], 'q': j['pos'], 'dq': j['vel'], 'goal': m['nav']['goal'], 'contact': [m['feet']['L'], m['feet']['R']]}
        o['x'], o['y'], o['z'] = b['pos']; o['vx'], o['vy'], o['vz'] = b['vel']
        o['roll'], o['pitch'], o['yaw'] = b['rpy']; o['wx'], o['wy'], o['wz'] = b['gyro']
        return o

    def core(s, st):
        t = st['t']/500.; st = dict(st)
        if st['status'] != 'ok':
            s.reset(st); return [0.]*12
        dt = .002; q, dq = list(st['q']), list(st['dq'])
        raw = (st['x'], st['y'], st['z'], st['roll']-s.br, st['pitch']-s.bp, st['yaw'])
        wx, wy, wz = st['wx'], st['wy'], st['wz']
        if not s.init: s.f = list(raw); s.fq = list(q); s.fd = [st['vx'], st['vy'], st['vz'], wx, wy, wz]
        cr, sr, tp = C(raw[3]), S(raw[3]), math.tan(clamp(raw[4], -1.2, 1.2))
        yd = (sr*wy+cr*wz)/C(clamp(raw[4], -1.2, 1.2))
        rate = (st['vx'], st['vy'], st['vz'], wx+tp*(sr*wy+cr*wz), cr*wy-sr*wz, yd)
        for i in range(6):
            pr = s.f[i]+rate[i]*dt; er = raw[i]-pr
            if i == 5: er = wrap(er)
            s.f[i] = pr+P['kf']*er
        for i in range(12):
            pr = s.fq[i]+dq[i]*dt; s.fq[i] = pr+P['kfq']*(q[i]-pr)
        q = list(s.fq)
        for i, a in enumerate((st['vx'], st['vy'], st['vz'], wx, wy, wz)): s.fd[i] += .4*(a-s.fd[i])
        st['x'], st['y'], st['z'], st['roll'], st['pitch'], st['yaw'] = s.f
        st['vx'], st['vy'], st['vz'], st['wx'], st['wy'], st['wz'] = s.fd
        r, p, yaw = st['roll'], st['pitch'], st['yaw']
        R = mm(Rz(yaw), mm(Ry(p), Rx(r)))
        w = mv(R, (st['wx'], st['wy'], st['wz']))
        legs = (Leg(R, w, q[:6], dq[:6], 1), Leg(R, w, q[6:], dq[6:], -1))
        # centre of mass
        ct = P['ctorso']; c = [R[0][2]*ct*MT, R[1][2]*ct*MT, R[2][2]*ct*MT]
        vt = cross(w, (R[0][2]*ct, R[1][2]*ct, R[2][2]*ct)); v = [vt[0]*MT, vt[1]*MT, vt[2]*MT]
        for L in legs:
            for i in range(3):
                c[i] += MH*L.ct[i]+MS*L.cs[i]+MF*L.cf[i]; v[i] += MH*L.vct[i]+MS*L.vcs[i]+MF*L.van[i]
        c = [a/MTOT for a in c]; v = [a/MTOT for a in v]
        cx, cy = st['x']+c[0], st['y']+c[1]; vx, vy = st['vx']+v[0], st['vy']+v[1]
        if not s.init: s.start(st, legs, t)
        # route
        gx, gy = st['goal'][0]-st['x'], st['goal'][1]-st['y']; gd = math.hypot(gx, gy)
        want = math.atan2(gy, gx)
        dh = wrap(want-s.head);         hr = clamp(3*dh, -P['yawrate'], P['yawrate']); s.head = s.head+hr*dt
        s.head = yaw+clamp(wrap(s.head-yaw), -P['hcl'], P['hcl'])
        vmax = P['v']*clamp(1.15-abs(dh)*.6, .4, 1.)
        if s.dis > 0: vmax *= .45; s.dis -= dt
        sp = s.vc[0]; sp += clamp(vmax-sp, -1.5*dt, P['acc']*dt); s.vc[0] = sp
        # gait clock
        s.t0 -= P['quick']*clamp(s.vio/.08, 0, 1)*dt
        tau = t-s.t0; T = s.T; sw = 1-s.st; con = st['contact']
        s.con = s.con+1 if con[sw] else 0
        ph = tau/T
        if (ph > .6 and s.con >= 2) or ph > 1.5:
            s.st = sw; sw = 1-sw; s.t0 = t; s.T = T = P['T']; tau = 0.; ph = 0.; s.con = 0; s.begin(legs, st)
        ls, lw = legs[s.st], legs[sw]
        sgn = 1 if sw == 0 else -1   # side of swing foot
        h = clamp(st['z']+c[2], .6, 1.1); om = math.sqrt(G/h)
        xi = (cx+vx/om, cy+vy/om)
        xo = P['xoff']; rem = max(T-tau, 0.0); e = math.exp(om*rem); eT = math.exp(om*P['T'])
        a = ls.ank; fo = rot(s.syaw, (xo, 0)); sf = (st['x']+a[0]+fo[0], st['y']+a[1]+fo[1])  # nominal cop
        hd = s.head
        vl = rot(hd, (sp, 0.)); vfn = C(hd)*vx+S(hd)*vy; s.vf += (vfn-s.vf)*dt/.3; ve = sp-s.vf
        s.bo = clamp(s.bo+P['kiv']*clamp(ve, -.5, .5)*dt, -.05, .2)
        bx = sp*P['T']/(eT-1)+s.bo+P['kpv']*clamp(ve, -.5, .5); by = P['width']/(eT+1)
        # stance cop
        bs = rot(hd, (bx, sgn*by)); de = (sf[0]+bs[0]*eT, sf[1]+bs[1]*eT)
        e2 = math.exp(om*max(rem, .12))
        dl = rot(yaw, (-P['kdl']*s.vf*S(math.pi*clamp(ph, 0, 1)), 0.))
        dcx = (de[0]-dl[0]-xi[0]*e2)/(1-e2)-sf[0]; dcy = (de[1]-dl[1]-xi[1]*e2)/(1-e2)-sf[1]
        d = rot(-s.syaw, (dcx, dcy))
        if s.dis <= 0: s.cb = clamp(s.cb+dt/1.5*(clamp(d[0], -.3, .3)-s.cb-P['cop0']), -.25, .1)
        d = (d[0]-s.cb*P['ucb'], d[1])
        wd = clamp(s.vio/.08, 0, 1); d = (clamp(d[0], -P['cb']-.02*wd, P['cf']+.02*wd), clamp(d[1], -P['cl']-.015*wd, P['cl']+.015*wd))
        if tau < .03 and s.con == 0: pass
        cop_l = d;  d = rot(s.syaw, d); cop = (sf[0]+d[0], sf[1]+d[1])
        # step target
        xT = (cop[0]+(xi[0]-cop[0])*e+dl[0], cop[1]+(xi[1]-cop[1])*e+dl[1])
        bb = rot(hd, (bx, -sgn*by)); tg = (xT[0]-bb[0]-fo[0], xT[1]-bb[1]-fo[1])
        rl = rot(-hd, (tg[0]-s.sf[0], tg[1]-s.sf[1]))
        s.vio = max(.125-sgn*rl[1], sgn*rl[1]-.45, rl[0]-.85, -.45-rl[0], 0) if tau > .03 else 0.
        if s.vio > .06 or max(abs(r), abs(p)) > .22: s.dis = .8
        rl = (clamp(rl[0], -.6, .9), sgn*clamp(sgn*rl[1], .125, .55)); g = rot(hd, rl); tg = (s.sf[0]+g[0], s.sf[1]+g[1])
        if s.tgt is None: s.tgt = list(tg)
        k = .06
        s.tgt[0] += k*(tg[0]-s.tgt[0]); s.tgt[1] += k*(tg[1]-s.tgt[1])
        u = clamp(ph/P['uend'], 0, 1); sm = .4*u*u*u*(10-15*u+6*u*u)+.3*(1-C(math.pi*u))
        fx = s.p0[0]+sm*(s.tgt[0]-s.p0[0]); fy = s.p0[1]+sm*(s.tgt[1]-s.p0[1])
        if ph < 1:
            fz = s.p0[2]*(1-sm) + P['lift']*(S(math.pi*ph)**2 if ph > .5 else S(math.pi*ph)) - .01*ph
        else: fz = -.01-.25*(tau-T)
        fz = max(fz, -.08)
        fpitch = 0.0
        qr = ik(R, sgn, (fx-st['x'], fy-st['y'], fz+.06-st['z']), hd+P['lead']*hr, yaw, -r, fpitch-p)
        ex = qr[2]+qr[3]-.72
        if ex > 0:
            fz += .17*S(ex); qr = ik(R, sgn, (fx-st['x'], fy-st['y'], fz+.06-st['z']), hd+P['lead']*hr, yaw, -r, fpitch-p)
        if s.qrp is None: s.qrp = qr; s.dqr = list(dq[6*sw:6*sw+6]); s.ddq = [0.]*6
        for i in range(6):
            od = s.dqr[i]; s.dqr[i] += .4*((qr[i]-s.qrp[i])/dt-od); s.ddq[i] += .2*(clamp((s.dqr[i]-od)/dt, -150, 150)-s.ddq[i])
        s.qrp = qr
        gt = lw.tau(None, None, 0.); o = 6*sw
        a2, a3 = s.ddq[2], s.ddq[3]; c3 = .418*C(q[o+3]); s3 = .418*S(q[o+3]); w2, w3 = dq[o+2], dq[o+3]
        Il = 1.318+2*c3
        ff = [0., Il*s.ddq[1], (1.318+2*c3)*a2+(.36+c3)*a3-s3*(2*w2*w3+w3*w3), (.36+c3)*a2+.44*a3+s3*w2*w2, .1*s.ddq[4], .09*s.ddq[5]]
        cmd = [0.]*12
        for i in range(6):
            x = KP[i]*(qr[i]-q[o+i])+KD[i]*(clamp(s.dqr[i], -12, 12)-dq[o+i])+P['ff']*ff[i]
            cmd[o+i] = clamp((x+gt[i]+1.8*dq[o+i])/TM[i], -1, 1)
        # stance leg wrench
        ez = P['z']-st['z']; s.iz = clamp(s.iz+P['kiz']*ez*dt, -100, 400)
        Fz = clamp(MTOT*G+P['kpz']*ez-P['kdz']*st['vz']+s.iz, 120, 1300)
        if s.vzp is not None and tau > .04 and not con[sw]:
            s.kg[s.st] = clamp(s.kg[s.st]+P['kg']*((Fz-s.iz)/MTOT*dt-G*dt-(st['vz']-s.vzp))/G-.05*dt*(s.kg[s.st]-1), 1., 2.8)
        s.vzp = st['vz']
        if .08 < tau < .26 and con[s.st]:
            fv = rot(-yaw, (ls.Rf[0][2], ls.Rf[1][2]))
            if max(abs(fv[0]), abs(fv[1])) < .3:
                a = dt/.2; dp = a*clamp(fv[0], -.12, .12); da = -a*clamp(fv[1], -.12, .12)
                s.bp = clamp(s.bp+dp, -.3, .3); s.br = clamp(s.br+da, -.3, .3); s.f[3] -= da; s.f[4] -= dp
        up = rot(-yaw, (R[0][2], R[1][2]))     # lean forward, lean left
        wl = rot(-yaw, (w[0], w[1]))
        lean = P.get('lean', 0.0)
        My = -P['kpt']*(up[0]-lean)-P['kdt']*wl[1]; Mx = P['kpt']*up[1]-P['kdt']*wl[0]
        s.im[0] = clamp((s.im[0]+My*dt*.8)*.9995, -P['imy'], P['imy']); s.im[1] = clamp((s.im[1]+Mx*dt*.5)*.999, -P['imx'], P['imx'])
        My += s.im[0]+P['sw']*clamp(cmd[o+2]*TM[2]-gt[2], -150, 150); Mx += s.im[1]+P['sw']*clamp(cmd[o+1]*TM[1]-gt[1], -100, 100)
        a = P['mxl']+500*max(abs(up[1])-.06, 0); Mx = clamp(Mx, -a, a); a = P['myl']+900*max(abs(up[0])-.08, 0); My = clamp(My, -a, a)
        M = rot(yaw, (Mx, My))
        cw = (cop[0]-st['x'], cop[1]-st['y'], -st['z'])
        rx, ry, rz = cw[0]-c[0], cw[1]-c[1], cw[2]-c[2]
        Fy = (ry*Fz-M[0])/rz; Fx = (M[1]+rx*Fz)/rz
        f = math.hypot(Fx, Fy); m = P['mu']*Fz
        if f > m: Fx *= m/f; Fy *= m/f
        fsx = -(2.49*s.ddq[2]+1.05*(s.ddq[2]+s.ddq[3]))
        mz = clamp(-sgn*P['yff']*fsx, -40, 40)+clamp(250*wrap(hd-yaw)-25*(w[2]-hr), -60, 60)-(rx*Fy-ry*Fx)
        mz = clamp(mz, -P['mzmax'], P['mzmax'])
        ta = ls.tau((Fx, Fy, Fz), cw, mz); o = 6*s.st
        for i in range(6):
            x = ta[i]*(s.kg[s.st] if i == 3 else 1.)+1.8*dq[o+i]
            if i == 3 and q[o+3] < .06: x += 600*(.06-q[o+3])-8*min(dq[o+3], 0)
            cmd[o+i] = clamp(x/TM[i], -1, 1)
        s.note = [round(a, 3) for a in (s.st, tau, sp, hd, xi[0]-sf[0], xi[1]-sf[1], cop_l[0], cop_l[1], rl[0], rl[1], Fx, Fy, Fz, Mx, My, lw.ank[0]+st['x']-fx, lw.ank[1]+st['y']-fy, lw.ank[2]+st['z']-.06-fz, vx, vy, s.iz, s.im[0], s.im[1], s.bo, s.vf, want, s.kg[0], s.kg[1], s.vio, s.dis, s.cb, s.br, s.bp)]
        return cmd
