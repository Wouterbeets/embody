import os, math, ctypes, subprocess, tempfile, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def _build():
    src = os.path.join(HERE, 'wbc.c')
    for d in (None, HERE):
        try:
            t = tempfile.mkdtemp(dir=d)
            so = os.path.join(t, 'wbc.so')
            subprocess.run(['cc', '-O3', '-march=native', '-ffast-math', '-shared', '-fPIC', '-o', so, src, '-lm'], check=True, capture_output=True)
            return ctypes.CDLL(so)
        except Exception as e:
            err = e
    raise err
DP = ctypes.POINTER(ctypes.c_double)
ptr = lambda a: a.ctypes.data_as(DP)
LIM = np.array([90, 140, 180, 180, 110, 80] * 2, float)
clamp = lambda x, a, b: a if x < a else b if x > b else x
wrap = lambda a: (a + math.pi) % (2 * math.pi) - math.pi
def mj(s):
    if s <= 0: return 0., 0., 0.
    if s >= 1: return 1., 0., 0.
    return s**3 * (10 - 15 * s + 6 * s * s), 30 * s * s * (1 - s)**2, 60 * s * (1 - s) * (1 - 2 * s)

def flat(d, p=''):
    o = {}
    for k, v in d.items():
        q = (p + '.' + str(k)).lower().strip('.')
        if isinstance(v, dict): o.update(flat(v, q))
        else: o[q] = v
    return o
JN = ['hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll']
def translate(d, last):
    f = flat(d); D2R = math.pi / 180
    def get(*names):
        for n in names:
            for k, v in f.items():
                if k == n or k.endswith('.' + n) or k.split('.')[-1].startswith(n + '_'): return k, v
        raise KeyError(names[0])
    def unit(k, v):
        t = k.split('_')[-1]
        m = {'deg': D2R, 'dps': D2R, 'cm': .01, 'mm': .001, 'cmps': .01, 'mmps': .001, 'cms': .01}.get(t, 1.)
        return [float(z) * m for z in v] if isinstance(v, (list, tuple)) else float(v) * m
    g = lambda *n: unit(*get(*n))
    e = {}
    e['t'] = int(get('seq', 't', 'tick')[1])
    imu = d['imu']; e['roll'] = g('roll'); e['pitch'] = g('pitch'); e['yaw'] = g('yaw')
    e['roll'] = unit(*[(k, v) for k, v in f.items() if k.startswith('imu.roll')][0])
    e['pitch'] = unit(*[(k, v) for k, v in f.items() if k.startswith('imu.pitch')][0])
    e['yaw'] = unit(*[(k, v) for k, v in f.items() if k.startswith('imu.yaw')][0])
    e['wx'], e['wy'], e['wz'] = g('gyro')
    for a in 'xyz': e[a] = unit(*[(k, v) for k, v in f.items() if k.startswith('odom.' + a)][0])
    e['vx'], e['vy'], e['vz'] = unit(*[(k, v) for k, v in f.items() if k.startswith('odom.v')][0])
    q = []; w = []
    for side in ('l_', 'r_'):
        for j in JN:
            it = [(k, v) for k, v in f.items() if k.startswith('joints.' + side + j + '.')]
            q += [unit(k, v) for k, v in it if '.pos' in k]; w += [unit(k, v) for k, v in it if '.vel' in k]
    if len(q) != 12 or len(w) != 12: raise KeyError('joints')
    e['q'] = q; e['dq'] = w
    e['contact'] = [int(bool(d['feet']['left'])), int(bool(d['feet']['right']))]
    e['goal'] = g('waypoint')
    e['status'] = 'ok' if str(d.get('state', 'OK')).lower() in ('ok', 'up', 'ready') else 'down'
    return e

KEYS = {'t', 'x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz', 'q', 'dq', 'contact', 'goal', 'status'}

class Controller:
    V = 1.35; TS = 0.24; Z = 0.87; WID = 0.25; CLR = 0.05; ACC = 0.7; MU = 0.6
    def __init__(s):
        s.L = _build(); s.L.rst()
        # torso mass, com x, com z, Ixx Iyy Izz, com y
        s.P = np.array([31., 0.0, 0.20, 1.3, 1.2, 0.4, 0.0])
        s.S = np.zeros(36); s.K = np.zeros(46); s.T = np.zeros(37); s.O = np.zeros(42)
        s.G = np.array([3e-3, 200, 25, 100, 18, 40., 180, 24, 800., 4., 20, 900, 55, 1e3, 14., 900, 55, 100, .108, -.058, .038, 1e-6, 3e-2])
        s.pS, s.pK, s.pT, s.pO, s.pG, s.pP = map(ptr, (s.S, s.K, s.T, s.O, s.G, s.P))
        s.br = s.bp = s.er = s.ep = 0.; s.note = ''; s.last = None; s.n = 0; s.buf = []; s.reset(None)
    def reset(s, st):
        s.L.rst(); s.st = 0; s.tp = 0.; s.t0 = None; s.lift = None; s.tgt = None; s.TSe = .25; s.pf = None; s.v = 0.; s.va = 0.; s.vya = 0.; s.hd = None; s.prev = None; s.rel = 0.; s.steps = 0
    def act(s, d):
        if set(d) != KEYS: return s.probe(d)
        s.last = d
        return s.act0(d)
    def probe(s, d):
        """Newer firmware reports the same quantities under other names and units."""
        try:
            e = translate(d, s.last)
        except Exception as ex:
            s.note = (repr(ex) + repr(d))[:1900]
            return None
        s.last = e
        return s.act0(e)
    def act0(s, d):
        if d['status'] != 'ok':
            s.reset(d); return [0.] * 12
        dt = .002; S = s.S
        S[0] = d['x']; S[1] = d['y']; S[2] = d['z']; S[3] = d['vx']; S[4] = d['vy']; S[5] = d['vz']
        S[6] = d['roll'] - s.br; S[7] = d['pitch'] - s.bp; S[8] = d['yaw']; S[9] = d['wx']; S[10] = d['wy']; S[11] = d['wz']
        S[12:24] = d['q']; S[24:36] = d['dq']
        s.L.kin(s.pS, s.pP, s.pK); K = s.K.tolist(); con = d['contact']
        c = K[0:3]; vc = K[3:6]; fp = [K[6:9], K[24:27]]; fv = [K[9:12], K[27:30]]
        gx, gy = d['goal']; x, y = S[0], S[1]
        want = math.atan2(gy - y, gx - x)
        if s.hd is None: s.hd = d['yaw']; s.t0 = d['t']; s.lift = None
        err = wrap(want - s.hd); rl = min(1.2, .5 / max(.3, s.v)); rate = clamp(2. * err, -rl, rl); s.hd += rate * dt
        age = (d['t'] - s.t0) * dt
        vd = s.V * clamp(1.25 - abs(err) * 0.9, .35, 1.)
        s.v += clamp(min(vd, s.va + .3) - s.v, -1.5 * dt, s.ACC * dt)
        v = s.v
        om = math.sqrt(9.81 / max(.6, c[2])); TL = s.TS - .01 * v + .03; TS = s.TSe
        ch, sh = math.cos(s.hd), math.sin(s.hd)
        fr = lambda a, b: (a * ch + b * sh, -a * sh + b * ch)
        wl = lambda a, b: (a * ch - b * sh, a * sh + b * ch)
        # phase
        if age < .25: s.tp = 0.
        else: s.tp += dt
        st = s.st; sw = 1 - st
        if s.tp > .65 * TL and con[sw] and s.tgt is not None and fp[sw][2] < .10 and math.hypot(fp[sw][0] - s.tgt[0], fp[sw][1] - s.tgt[1]) < (.11 if s.tp < TL - .015 else .4) or s.tp > TL + .1:
            s.st = st = sw; sw = 1 - st; s.rel = s.tp; s.TSe += .25 * (clamp(s.rel, .2, .36) - s.TSe); s.tp = 0.; s.lift = None; s.tgt = None; s.pf = None; s.steps += 1
        if d['t'] > 4700 and .06 < s.tp < .17 and con[st]:  # a flat stance foot must look flat: what is left is attitude bias
            Rf = K[12 + 18 * st:21 + 18 * st]; pp = -Rf[6]; rr = Rf[7]
            if abs(pp) < .25 and abs(rr) < .25:
                s.ep += (pp - s.ep) * dt / .2; s.er += (rr - s.er) * dt / .2
                if abs(s.ep) > .025: s.bp = clamp(s.bp + s.ep * dt / .5, -.2, .2)
                if abs(s.er) > .025: s.br = clamp(s.br + s.er * dt / .5, -.2, .2)
        side = 1 if sw == 0 else -1  # side of the swing foot
        E = math.exp(om * TS); bx = v * TS / (E - 1); by = s.WID / (E + 1)
        mz = K[45] * c[2]; vex = vc[0] + K[43] / mz; vey = vc[1] - K[42] / mz
        xi = (c[0] + vex / om, c[1] + vey / om)
        fv_ = fr(vex, vey); s.va += (fv_[0] - s.va) * dt / .3; s.vya += (fv_[1] - s.vya) * dt / .4
        pst = fp[st]; o = wl(.03, 0.); cp0 = (pst[0] + o[0], pst[1] + o[1])
        r = fr(xi[0] - cp0[0], xi[1] - cp0[1])
        el = math.exp(om * min(s.tp, TS))
        ex = r[0] - bx * el; ey = r[1] - side * by * el
        if age < .25:
            mid = [(fp[0][i] + fp[1][i]) / 2 for i in (0, 1)]
            cop = (mid[0] + o[0], mid[1] + o[1]); dc = (0, 0)
            m = fr(xi[0] - cop[0], xi[1] - cop[1]); q = wl(2 * m[0], 2 * m[1] + .03); cop = (cop[0] + q[0], cop[1] + q[1])
        else:
            dc = (clamp(1.5 * ex, -.07, .08), clamp(1.5 * ey, -.035, .035))
            q = wl(*dc); cop = (cp0[0] + q[0], cp0[1] + q[1])
        T = s.T
        T[0] = 0.; T[1] = .03 + .03 * v; T[2] = s.hd; T[3] = s.Z - .018 * v; T[4] = cop[0]; T[5] = cop[1]; T[6] = 0.; T[7] = rate; T[36] = s.MU
        # stance
        b = 8 + 14 * st; T[b] = 1; T[b + 1] = 3000.; T[b + 11] = s.hd; T[b + 12] = 0.
        b = 8 + 14 * sw
        ds = .25 if s.steps == 0 and age < .25 else .03
        px = py = 0.
        if age < .25 or (s.tp < .03 and s.steps > 0):
            T[b] = 1; T[b + 1] = 3000. if age < .25 else 500. * (1 - s.tp / .03); T[b + 11] = s.hd; T[b + 12] = 0.
        else:
            t0 = .03 if s.steps else 0.
            if s.lift is None: s.lift = list(fp[sw]); s.lv = fv[sw]
            rem = max(0., TS - s.tp); er = math.exp(om * rem)
            q = wl(*dc)
            px = r[0] - dc[0]; py = r[1] - dc[1]
            an = rate * (rem + .5 * TS); ca, sa = math.cos(an), math.sin(an)
            px = dc[0] + px * er - bx * ca - side * by * sa; py = dc[1] + py * er - bx * sa + side * by * ca   # rel. to stance foot CoP point
            px += .12 * clamp(s.va - v, 0., .5); py += .15 * clamp(s.vya, -.4, .4)
            # reach limits about the predicted com
            px = clamp(px, -.55, .78); py = side * clamp(side * py, .125 if px < .28 else .07, .55)
            tg = wl(px, py); tg = (pst[0] + tg[0], pst[1] + tg[1])
            if s.tgt is None: s.tgt = tg
            else:
                a = .15; s.tgt = (s.tgt[0] + a * (tg[0] - s.tgt[0]), s.tgt[1] + a * (tg[1] - s.tgt[1]))
            D = min((TL - t0) * .93, max(TS, .18) - t0 + .005); u = (s.tp - t0) / D; m0, m1, m2 = mj(u)
            T[b] = 0; T[b + 1] = 0.
            for i in (0, 1):
                dl = s.tgt[i] - s.lift[i]
                T[b + 2 + i] = s.lift[i] + dl * m0; T[b + 5 + i] = dl * m1 / D; T[b + 8 + i] = dl * m2 / D / D
            z0 = s.lift[2]; D = TL - t0; u = (s.tp - t0) / D; up = .35; dn = .5
            if u < up:
                m0, m1, m2 = mj(u / up); hh = .06 + s.CLR - z0; Du = D * up
                zz = z0 + hh * m0, hh * m1 / Du, hh * m2 / Du / Du
            elif u < 1:
                m0, m1, m2 = mj((u - dn) / (1 - dn)); hh = -s.CLR - .004; Du = D * (1 - dn)
                zz = .06 + s.CLR + hh * m0, hh * m1 / Du, hh * m2 / Du / Du
            else: zz = .056 - .4 * (s.tp - TL), -.4, 0.
            # foot pitch forced by the ankle stop (shin of the wanted pose), toe clearance on top
            sd = .105 if sw == 0 else -.105
            hx = x - .06 * math.sin(S[7]) * ch - sd * sh; hy = y - .06 * math.sin(S[7]) * sh + sd * ch; hz = S[2] - .06
            dx, dy = fr(T[b + 2] - hx, T[b + 3] - hy); p = 0.
            for _ in (0, 1, 2):
                dz = hz - zz[0] - .15 * math.sin(p)
                l = clamp(math.sqrt(dx * dx + dy * dy + dz * dz), .3, .795)
                p = clamp(math.atan2(-dx, dz) + math.acos(l / .8) - .73, 0., .7)
            if s.pf is None: s.pf = [p, 0.]
            w = 110.; pa = w * w * (p - s.pf[0]) - 2 * w * s.pf[1]; s.pf[1] += pa * dt; s.pf[0] += s.pf[1] * dt; fpt = s.pf[0]
            T[b + 4] = zz[0] + .15 * fpt; T[b + 7] = zz[1] + .15 * s.pf[1]; T[b + 10] = zz[2] + .15 * clamp(pa, -300, 300)
            T[b + 11] = s.hd + rate * .1; j = 12 + 6 * sw; aw = -(S[7] + S[j + 2] + S[j + 3]); T[b + 12] = clamp(aw, -.73, .5); T[b + 13] = -(S[10] + S[24 + j - 12 + 2] + S[24 + j - 12 + 3]) if aw > -.73 else 0.
        pf = clamp(-K[18 + 18 * st], -.3, .3)
        s.G[18] = .108 - clamp(.8 * (pf - .03), 0., .09); s.G[19] = -.058 + clamp(.8 * (-pf - .03), 0., .05)
        s.L.wbc(s.pT, s.pG, s.pO)
        tau = s.O[:12] + 1.8 * S[24:36]
        u = np.clip(tau / LIM, -1, 1)
        s.n += 1
        if s.n % 10 == 0:
            f = fr(vex, vey)
            def rp(R): return [math.atan2(R[7], R[8]), -math.asin(clamp(R[6], -1, 1))]
            s.buf.append([st, s.steps] + [round(float(z), 3) for z in [s.tp, s.rel, v, f[0], f[1], S[2], S[6], S[7], wrap(s.hd - S[8]), ex, ey, px, py, c[2]] + rp(K[12:21]) + rp(K[30:39]) + [s.bp, s.br, s.O[14], s.O[17]]] + [round(float(z), 2) for z in u])
            s.buf = s.buf[-5:]; s.note = json.dumps(s.buf)
        return u.tolist()
