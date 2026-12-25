import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PLAIN = {'t', 'x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz', 'q', 'dq', 'contact', 'goal', 'status'}
TMAX = np.array([90., 140, 180, 180, 110, 80] * 2)
P = dict(v=1.85, leak=0.1, T=0.35, z=0.785, h=0.08, width=0.07, kx=0.36, ky=0.36, ki=0.10, pitch=0.05,
         kpt=160., kdt=22., kpz=120., kdz=18., kpf=600., kdf=46., ramp=0.9, ramp2=0.3, copx=0.033, yawrate=0.7, tadj=.25, vtr=.4, ank=.62, ank0=.3, zweak=.08, vweak=.6, kg=120., turn=0.9, side=0.3, cgx=.15, cgy=.12, HT=0.2)


def build():
    fd, so = tempfile.mkstemp(suffix='.so', dir=HERE)
    os.close(fd)
    subprocess.run(['cc', '-O2', '-w', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'wbc.c'), '-lm'], check=True)
    lib = ctypes.CDLL(so)
    try:
        os.unlink(so)
    except OSError:
        pass
    return lib


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def clip(x, a, b):
    return a if x < a else b if x > b else x


JN = ['hipyaw', 'hiproll', 'hippitch', 'knee', 'anklepitch', 'ankleroll']
D2R = math.pi / 180


def norm(s):
    return ''.join(ch for ch in str(s).lower() if ch.isalnum())


def leaves(d, path=()):
    """all scalar leaves as (path, value); lists are walked too"""
    if isinstance(d, dict):
        for k in d:
            yield from leaves(d[k], path + (k,))
    elif isinstance(d, (list, tuple)):
        for i, v in enumerate(d):
            yield from leaves(v, path + (i,))
    else:
        yield path, d


def fetch(d, path):
    for k in path:
        d = d[k]
    return d


def quat_rpy(w, x, y, z):
    return [math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
            math.asin(clip(2 * (w * y - z * x), -1., 1.)),
            math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))]


class Adapter:
    """Reads a renamed / nested / other-unit state message. Every field is located by its
    name and checked against the last known good state (one tick older)."""
    G = {'pos': (3, .04), 'vel': (3, .3), 'rpy': (3, .06), 'gyro': (3, 1.), 'q': (12, .06), 'dq': (12, 2.5)}
    HINT = {'pos': ('pos', 'odom', 'xyz', 'base', 'trans'), 'vel': ('vel', 'odom', 'vmps', 'lin'),
            'rpy': ('rpy', 'imu', 'euler', 'att', 'orient', 'quat', 'roll', 'ang'), 'gyro': ('gyro', 'omega', 'angvel', 'rate', 'imu', 'angular'),
            'q': ('pos', 'q', 'ang', 'joint'), 'dq': ('vel', 'dq', 'speed', 'rate', 'dps')}
    ANTI = {'pos': ('joint', 'nav', 'goal'), 'vel': ('joint', 'ang', 'gyro'), 'rpy': ('joint', 'gyro', 'rate', 'vel'), 'gyro': ('joint', 'rpy', 'euler', 'quat'),
            'q': ('vel', 'dps', 'dq', 'speed', 'torque', 'effort'), 'dq': ('posdeg', 'torque')}

    def __init__(self):
        self.sig = None

    @staticmethod
    def unit_hint(path):
        s = '_'.join(str(p).lower() for p in path if not isinstance(p, int))
        if 'deg' in s or 'dps' in s: return D2R
        if 'mrad' in s or s.endswith('_mm') or 'mm_s' in s or 'mmps' in s: return 1e-3
        if s.endswith('_cm') or 'cm_s' in s or 'cmps' in s: return 1e-2
        if 'mps' in s or s.endswith(('_m', '_rad', '_rads', '_rps')): return 1.
        return None

    def candidates(self, g, n, lv):
        num = [(p, v) for p, v in lv if isinstance(v, (int, float)) and not isinstance(v, bool)]
        out = []
        par = {}
        for p, v in num:
            if isinstance(p[-1], int):
                par.setdefault(p[:-1], []).append(p)
        for a, ps in par.items():
            if len(ps) == n: out.append((ps, None))
            if g == 'rpy' and len(ps) == 4: out += [(ps, 'wxyz'), (ps, 'xyzw')]
        if n == 12:
            six = [ps for ps in par.values() if len(ps) == 6]
            for a in six:
                for b in six:
                    if a is not b: out.append((a + b, None))
            # by joint name
            cl = {}
            for p, v in num:
                s = norm('/'.join(map(str, p)))
                j = [i for i, nm in enumerate(JN) if nm in s or (nm != 'knee' and ''.join((nm[-5:] if nm.endswith('pitch') else nm.replace('hip', '').replace('ankle', ''), 'hip' if 'hip' in nm else 'ankle')) in s)]
                toks = [t for q_ in p for t in str(q_).lower().replace('-', '_').replace('.', '_').split('_')]
                sd = 0 if ('l' in toks or 'left' in toks) else 1 if ('r' in toks or 'right' in toks) else None
                if j and sd is not None:
                    leaf = '' if isinstance(p[-1], int) or any(nm in norm(p[-1]) for nm in JN) else norm(p[-1])
                    top = tuple(x for x in p[:1])
                    ix = p[-1] if isinstance(p[-1], int) else None
                    cl.setdefault((leaf, ix, top), {})[6 * sd + j[0]] = p
                    cl.setdefault((leaf, ix, 0), {})[6 * sd + j[0]] = p
                    cl.setdefault(('', ix, p[:-1]), {})[6 * sd + j[0]] = p
            for c in cl.values():
                if len(c) == 12: out.append(([c[i] for i in range(12)], None))
            # lists of per-joint records
            rec = {}
            for p, v in num:
                if len(p) >= 2 and isinstance(p[-2], int):
                    rec.setdefault((p[:-2], p[-1]), []).append(p)
            out += [(ps, None) for ps in rec.values() if len(ps) == 12]
        else:
            nm = [('roll', 'pitch', 'yaw')] if g == 'rpy' else [('x', 'y', 'z')] + ([('roll', 'pitch', 'yaw')] if g == 'gyro' else [])
            sets = []
            for names in nm:
                by = {}
                for p, v in num:
                    if isinstance(p[-1], int): continue
                    s = str(p[-1]).lower()
                    for i, a in enumerate(names):
                        forms = [a] if len(a) > 1 else [a, 'v' + a, 'w' + a, 'p' + a]
                        for f in forms:
                            tk = s.split('_')
                            if f in tk:
                                rest = '_'.join('*' if t == f else t for t in tk) + '|' + (f.replace(a, '') if len(a) == 1 else '')
                                by.setdefault((p[:-1], rest), {})[i] = p
                sets += [c for c in by.values() if len(c) == 3]
            out += [([c[i] for i in range(3)], None) for c in sets]
        return out

    def build(self, st, ref):
        lv = list(leaves(st))
        self.m = {}
        used = set()
        for g, (n, tol) in self.G.items():
            best = None
            r = ref[g]
            for ps, kind in self.candidates(g, n, lv):
                if used.intersection(ps): continue
                raw = [float(fetch(st, p)) for p in ps]
                s = norm('/'.join(str(x) for x in ps[0] if not isinstance(x, int)))
                pen = (0. if any(h in s for h in self.HINT[g]) else 1.5) + (1.5 if any(h in s for h in self.ANTI[g]) else 0.)
                h = self.unit_hint(ps[0])
                perms = [list(range(n))]
                if n == 12: perms += [list(range(6, 12)) + list(range(6)), [2 * i for i in range(6)] + [2 * i + 1 for i in range(6)], [2 * i + 1 for i in range(6)] + [2 * i for i in range(6)]]
                us = [1.] if kind else [1., 1e-2, 1e-3] if g in ('pos', 'vel') else [1., D2R, 1e-3]
                for ip, pm in enumerate(perms):
                    for u in us:
                        for sg in ((1.,) if kind else (1., -1.)):
                            if kind: v = quat_rpy(*raw) if kind == 'wxyz' else quat_rpy(raw[3], *raw[:3])
                            else: v = [raw[i] * u * sg for i in pm]
                            e = 0.
                            for a, b in zip(v, r):
                                d = wrap(a - b) if g == 'rpy' else a - b
                                e += min((d / tol) ** 2, 1e4)
                            e = math.sqrt(e / n) + pen + (.7 if ip else 0) + (1.8 if sg < 0 else 0) + (0 if (h or 1.) == u else 1.2 if h is None else 3.)
                            if best is None or e < best[0]: best = (e, [ps[i] for i in pm] if not kind else ps, u * sg, kind)
            self.m[g] = best
            if best: used.update(best[1])
        # contacts
        c = {}
        for p, v in lv:
            s = norm('/'.join(map(str, p)))
            if any(a in s for a in ('contact', 'feet', 'foot', 'touch')) and isinstance(v, (bool, int, float)):
                t = str(p[-1]).lower().replace('-', '_').split('_')
                w = [x for q_ in p for x in str(q_).lower().split('_')]
                i = p[-1] if isinstance(p[-1], int) else 0 if ('l' in w or 'left' in w) else 1 if ('r' in w or 'right' in w) else None
                if i in (0, 1): c.setdefault(i, p)
        self.m['c'] = [c.get(0), c.get(1)]
        # goal
        gl = [(p, v) for p, v in lv if any(a in norm('/'.join(map(str, p))) for a in ('goal', 'waypoint', 'target', 'wp', 'nav')) and isinstance(v, (int, float)) and not isinstance(v, bool)]
        pick = [None, None]
        for p, v in gl:
            t = str(p[-1]).lower().split('_')
            i = p[-1] if isinstance(p[-1], int) else 0 if ('x' in t) else 1 if ('y' in t) else None
            if i in (0, 1) and pick[i] is None: pick[i] = p
        u = (self.unit_hint(pick[0]) if pick[0] else None) or 1.
        if pick[0] and pick[1]:
            v = [float(fetch(st, p)) for p in pick]
            if u == 1. and math.hypot(v[0] - ref['pos'][0], v[1] - ref['pos'][1]) > 12.:
                u = min((1., .1, 1e-2, 1e-3), key=lambda a: math.hypot(v[0] * a - ref['goal'][0], v[1] * a - ref['goal'][1]))
        self.m['g'] = (pick, u)
        # status
        self.m['s'] = None
        for p, v in lv:
            s = norm(p[-1])
            if isinstance(v, str) and s in ('status', 'state', 'mode', 'health'): self.m['s'] = p; break
            if isinstance(v, bool) and s in ('fallen', 'down', 'isdown'): self.m['s'] = p
        self.sig = self.signature(st)

    @staticmethod
    def signature(st):
        return (tuple(st), st.get('fw'))

    def __call__(self, st, ref, t):
        if self.sig != self.signature(st):
            self.build(st, ref)
        try:
            return self.read(st, ref, t)
        except (KeyError, IndexError, TypeError):
            self.build(st, ref)
            return self.read(st, ref, t)

    def read(self, st, ref, t):
        r = {}
        for g in self.G:
            b = self.m[g]
            if b is None:
                r[g] = ref[g]
                continue
            raw = [float(fetch(st, p)) for p in b[1]]
            r[g] = [a * b[2] for a in raw] if not b[3] else quat_rpy(*raw) if b[3] == 'wxyz' else quat_rpy(raw[3], *raw[:3])
        o = {'t': t, 'q': r['q'], 'dq': r['dq']}
        o['x'], o['y'], o['z'] = r['pos']; o['vx'], o['vy'], o['vz'] = r['vel']
        o['roll'], o['pitch'], o['yaw'] = r['rpy']; o['wx'], o['wy'], o['wz'] = r['gyro']
        o['contact'] = [int(float(fetch(st, p)) > .5) if p else 1 for p in self.m['c']]
        pk, u = self.m['g']
        o['goal'] = [float(fetch(st, p)) * u for p in pk] if pk[0] and pk[1] else ref['goal']
        v = fetch(st, self.m['s']) if self.m['s'] else None
        if isinstance(v, str): dn = any(a in v.lower() for a in ('down', 'fall', 'fell'))
        elif isinstance(v, bool): dn = v
        else: dn = o['z'] < .52 or abs(o['roll']) > 1.05 or abs(o['pitch']) > 1.05
        o['status'] = 'down' if dn else 'ok'
        return o


def reference(s):
    return {'pos': [s['x'], s['y'], s['z']], 'vel': [s['vx'], s['vy'], s['vz']], 'rpy': [s['roll'], s['pitch'], s['yaw']],
            'gyro': [s['wx'], s['wy'], s['wz']], 'q': list(s['q']), 'dq': list(s['dq']), 'goal': list(s['goal'])}


class Controller:
    def __init__(self):
        self.lib = build()
        D = ctypes.c_double
        self.s = (D * 36)()
        self.par = (D * 3)(0., P['HT'], 0.)
        self.k = (D * 34)()
        self.c = (D * 54)()
        self.o = (D * 27)()
        self.note = []
        self.dead = True
        self.t0 = 0
        self.intx = self.inty = 0.
        self.falls = 0
        self.bias = [0., 0.]
        self.last = np.zeros(12)
        self.E = [0., 0.]
        self.gs = [1., 1.]
        self.dm = 0.
        self.dd = [0., 0.]
        self.kn = None
        self.zerr = 0.
        self.psi = 0.
        self.gst = 0.
        self.imu_t = 0
        self.geff = np.ones(12)

    def reset(self, st, k):
        self.dead = False
        if self.gst < 4.:
            self.gs = [1., 1.]
        self.gst = 0.
        self.dd = [0., 0.]
        self.E = [0., 0.]
        self.zerr = 0.
        self.dm *= .5
        self.t0 = st['t']
        self.mode = 0
        self.vc = 0.
        self.yr = self.ef = 0.
        self.yref = st['yaw']
        self.st = 0
        self.ts = 0.
        self.intz = 0.
        self.avx = self.avy = 0.
        self.steps = 0
        self.T = P['T']
        self.tro = 0.

    def liftoff(self, sw):
        k = self.k
        self.st = 1 - sw
        self.T = P['T']
        self.ts = 0.
        self.p = [k[6 * sw], k[6 * sw + 1]]
        self.v = [0.5 * k[6 * sw + 3], 0.5 * k[6 * sw + 4]]
        self.z0 = k[6 * sw + 2] - k[6 * (1 - sw) + 2]
        self.a = [0., 0.]
        self.steps += 1

    def act(self, st):
        try:
            if not PLAIN.issubset(st):
                if not hasattr(self, 'ad'):
                    self.ad = Adapter()
                st = self.ad(st, reference(self.prev), self.prev['t'] + 1)
            self.prev = st
            return self.act_(st)
        except Exception as ex:
            self.err = getattr(self, 'err', 0) + 1
            if isinstance(st, dict):
                self.note = 'ERR %r %s' % (ex, str({k: (v if not isinstance(v, (list, tuple)) or len(v) < 5 else [round(float(a), 3) for a in v]) for k, v in st.items()}))
            else:
                self.note = 'ERR %r %s' % (ex, str(st)[:900])
            return [0.] * 12

    def act_(self, st):
        if st['status'] != 'ok':
            self.dead = True
            return [0.] * 12
        s, k, c = self.s, self.k, self.c
        s[0] = st['x']; s[1] = st['y']; s[2] = st['z']; s[3] = st['vx']; s[4] = st['vy']; s[5] = st['vz']
        s[6] = st['roll'] - self.bias[0]; s[7] = st['pitch'] - self.bias[1]; s[8] = st['yaw']
        s[9] = st['wx']; s[10] = st['wy']; s[11] = st['wz']
        q = st['q']; dq = st['dq']
        for i in range(12):
            s[12 + i] = q[i]; s[24 + i] = dq[i]
        self.lib.kin(s, self.par, k)
        if self.dead:
            self.reset(st, k)
        dt = 0.002
        for L in (0, 1):
            if st['contact'][L] and ((self.mode == 0 and st['contact'][1 - L]) or (self.mode and L == self.st and .1 < self.ts < .33)):
                fr, fp, fy = k[18 + 3 * L], k[19 + 3 * L], k[20 + 3 * L] - s[8]
                if abs(fr) < .3 and abs(fp) < .3:
                    br = math.cos(fy) * fr - math.sin(fy) * fp; bp = math.sin(fy) * fr + math.cos(fy) * fp
                    r = dt / (.15 if self.mode == 0 else .4)
                    self.bias[0] = clip(self.bias[0] + r * clip(br, -.1, .1), -.35, .35)
                    self.bias[1] = clip(self.bias[1] + r * clip(bp, -.1, .1), -.35, .35)
                v2 = s[3] ** 2 + s[4] ** 2
                if self.mode and v2 > .6:
                    d = -(s[3] * k[6 * L + 4] - s[4] * k[6 * L + 3]) / v2
                    self.psi += dt / 1.5 * (clip(d, -.5, .5) - self.psi)
        T = self.T
        con = st['contact']
        tt = (st['t'] - self.t0) * dt
        gx = st['goal'][0] - k[12]; gy = st['goal'][1] - k[13]
        gd = math.hypot(gx, gy) + 1e-6
        yg = math.atan2(gy, gx)
        ey = wrap(yg - self.yref)
        yaw = st['yaw']
        if tt > 0.3:
            self.yr += clip(clip(2.2 * ey, -P['yawrate'], P['yawrate']) - self.yr, -2.5 * dt, 2.5 * dt)
            self.yref += self.yr * dt
            lead = wrap(self.yref - yaw)
            if abs(lead) > 0.5:
                self.yref = yaw + clip(lead, -.5, .5)
        self.gst = self.gst + dt if max(self.gs) > 1.6 else 0.
        vt = (P['v'] - .1 * clip(self.dm / 2., 0., 1.) - P['vweak'] * clip((max(self.gs) - 1.15) / .8, 0, 1)) * clip(1.25 - 0.7 * abs(ey), 0.35, 1.) * (1 - P['vtr'] * self.tro * (1 - .4 * clip((max(self.gs) - 1.15) / .8, 0, 1)))
        self.vc += clip(vt - self.vc, -2.0 * dt, (P['ramp'] if self.vc < 1.3 else P['ramp2']) * dt) if tt > 0.3 else 0.
        cy, sy = math.cos(self.yref), math.sin(self.yref)
        self.ef += dt / .25 * (P['side'] * clip(ey, -.5, .5) - self.ef)
        e = self.ef
        vdx, vdy = self.vc * math.cos(e), self.vc * math.sin(e)      # in heading frame
        mz = k[33] * max(.5, k[14] - min(k[2], k[8]))
        wx, wy = k[15] + k[31] / mz, k[16] - k[30] / mz
        vx, vy = cy * wx + sy * wy, -sy * wx + cy * wy
        a = dt / 0.6
        self.avx += a * (vx - self.avx); self.avy += a * (vy - self.avy)
        if tt > 1.0:
            self.intx = clip(self.intx + dt * (self.avx - vdx) * P['ki'], -.12, .12)
            self.inty = clip(self.inty + dt * (self.avy - vdy) * P['ki'], -.05, .05)

        if self.mode == 0 and tt > 0.25:
            self.mode = 1
            self.liftoff(0 if vy < 0 else 1)
        if self.mode:
            self.ts += dt
            sw = 1 - self.st
            if (con[sw] and self.ts > 0.62 * T):
                self.liftoff(self.st)
        stf = self.st; sw = 1 - stf
        cpx, cpy = P['copx'], 0.
        pd0 = P['pitch']
        self.tro *= 1 - dt / 1.2
        zlim = 9.
        if self.mode:
            zf = k[6 * stf + 2]
            tr = max(T - self.ts, 0.0)
            w = math.sqrt(9.81 / max(.6, k[14] - zf))
            dx, dy = k[12] - k[6 * stf], k[13] - k[6 * stf + 1]
            rx, ry = cy * dx + sy * dy - P['copx'], -sy * dx + cy * dy
            C, S = math.cosh(w * tr), math.sinh(w * tr)
            sg = 1. if stf == 1 else -1.
            vper = P['width'] * w * math.tanh(w * P['T'] / 2)
            cpx += clip(P['cgx'] * (w * S * rx + C * vx - vdx * 1.08), -.025, .025)
            cpy = clip(P['cgy'] * (w * S * ry + C * vy - sg * vper - vdy), -.008, .008)
            rx -= cpx - P['copx']; ry -= cpy
            px, py = C * rx + S / w * vx + cpx, C * ry + S / w * vy + cpy
            ux, uy = w * S * rx + C * vx, w * S * ry + C * vy
            exc = sg * (uy - vdy) - vper
            if self.steps > 3:
                bad = clip((abs(exc) - .3) / .4, 0., 1.) + clip((abs(s[6]) - .1) / .15, 0., 1.) + clip((abs(s[7] - pd0) - .12) / .15, 0., 1.)
                self.tro = max(self.tro, min(bad, 1.))
                if self.ts < .7 * T:
                    Tw = P['T'] - clip(P['tadj'] * (exc - .3), 0., .08)
                    self.T += clip(Tw - self.T, -.8 * dt, .3 * dt)
            if self.steps > 3 and self.zerr > .025 and self.ts > .35 * P['T']:
                self.T = max(self.T - 4. * dt, min(self.T, max(self.ts + .04, .24)))
            h2 = (rx + cpx) ** 2 + (ry + cpy - (-.105 * sg)) ** 2 * .5
            zlim = math.sqrt(max(.79 ** 2 - h2, .3)) + .121
        # ---- tasks
        rd, pd = 0., P['pitch'] * clip(self.vc / 1.5, 0, 1)
        er, ep, eyw = -(s[6] - rd), -(s[7] - pd), wrap(self.yref - yaw)
        cw, sw_ = math.cos(yaw), math.sin(yaw)
        # body rate -> heading frame approx equal body frame
        kp, kd = P['kpt'], P['kdt']
        ax = kp * er - kd * s[9]; ay = kp * ep - kd * s[10]; az = 60 * eyw - 18 * (s[11] - self.yr)
        c[0] = cw * ax - sw_ * ay; c[1] = sw_ * ax + cw * ay; c[2] = az; c[3] = 1.5
        zf = k[6 * stf + 2] if self.mode else 0.5 * (k[2] + k[8])
        z = s[2] - zf
        zd = P['z']
        if self.mode == 0:
            zd = 0.915 + (P['z'] - .915) * min(1, tt / .3)
        weak = clip((max(self.gs) - 1.15) / .8, 0, 1)
        if self.mode:
            zd += P['zweak'] * weak
        zd = min(zd, zlim)
        if self.mode and self.steps > 3 and self.ts > .08:
            E = self.E
            self.zerr = zd - z
            E[stf] += dt / .25 * (clip(zd - z, -.03, .06) - E[stf])
            self.dm = clip(self.dm + dt * 400 * (min(E) - .002), 0., 25.)
            self.par[0] = self.dm
        for i in range(12):
            c[42 + i] = TMAX[i] * .97
        c[45] /= self.gs[0]; c[51] /= self.gs[1]
        self.intz = clip(self.intz + dt * (zd - z) * 40, -3, 5)
        c[4] = clip(P['kpz'] * (zd - z) - P['kdz'] * s[5] + self.intz, -7, 9); c[5] = 25.
        c[6] = c[7] = c[8] = 0.
        c[41] = 0.45
        c[37] = c[38] = 0.; c[39] = c[40] = 0.
        for L in (0, 1):
            o = 9 + 14 * L
            stance = self.mode == 0 or L == stf
            c[o] = 1. if stance else 0.
            fr, fp, fy = k[18 + 3 * L], k[19 + 3 * L], k[20 + 3 * L]
            if stance:
                for i in range(6):
                    c[o + 1 + i] = -20. * k[6 * L + 3 + i] if i < 3 else 0.
                cf, sf = math.cos(fy), math.sin(fy)
                c[o + 4] = -80 * (cf * fr - sf * fp) - 12 * k[24 + 3 * L]
                c[o + 5] = -80 * (sf * fr + cf * fp) - 12 * k[25 + 3 * L]
                c[o + 6] = -18 * k[26 + 3 * L]
                c[o + 7] = 20.; c[o + 8] = 3.
                c[o + 9] = cpx; c[o + 10] = cpy; c[o + 11] = .3; c[o + 12] = .0005
                if self.mode == 0:
                    c[8] = 2.; c[6] = -3 * wx; c[7] = -3 * wy
        tx = ty = 0.
        if self.mode:
            sx, sy_ = k[6 * stf], k[6 * stf + 1]
            ta = math.tanh(w * P['T'] / 2) / w
            wid = P['width']
            offx = ta * vdx + P['kx'] * (ux - vdx) + self.intx - P['copx']
            offy = sg * wid + ta * vdy * 1. + P['ky'] * (uy - (sg * vper + vdy)) + self.inty - P['turn'] * vdx * self.yr * T / (w * math.sinh(w * P['T']))
            offx = clip(offx, -.45, .55)
            fx_, fy_ = px + offx, py + offy
            # keep feet from crossing
            lat = sg * fy_
            if lat < .135:
                fy_ = sg * .135
            elif lat > .5:
                fy_ = sg * .5
            tx, ty = sx + cy * fx_ - sy * fy_, sy_ + sy * fx_ + cy * fy_
            L = sw; o = 9 + 14 * L
            trr = max(tr, 0.04)
            for i, tg in ((0, tx), (1, ty)):
                if tr > 0.03:
                    d = tg - self.p[i]
                    j = 60 * d / tr ** 3 - 36 * self.v[i] / tr ** 2 - 9 * self.a[i] / tr
                    self.a[i] = acc = clip(self.a[i] + j * dt, -80, 80)
                else:
                    acc = self.a[i] = -self.v[i] / .03
                self.v[i] += acc * dt; self.p[i] += self.v[i] * dt
                self.p[i] += dt / P['leak'] * (k[6 * L + i] - self.p[i])
                c[o + 1 + i] = acc + P['kpf'] * (self.p[i] - k[6 * L + i]) + P['kdf'] * (self.v[i] - k[6 * L + 3 + i])
            u = min(self.ts / T, 1.)
            H = P['h']
            r5 = math.sqrt(max(u, .02)); w1 = 1 - u
            zz = 10.9 * H * u * r5 * w1 * w1 + self.z0 * w1 * w1
            zv = (10.9 * H * (1.5 * r5 * w1 * w1 - 2 * u * r5 * w1) - 2 * self.z0 * w1) / T
            za = clip(10.9 * H * (.75 / r5 * w1 * w1 - 6 * r5 * w1 + 2 * u * r5) / T / T, -30, 45) if u < .85 else 0.
            if u > .85:
                zv -= .25
                zz -= .25 * (self.ts - .85 * T)
            fpd = clip(q[6 * L + 2] + q[6 * L + 3] + s[7] - (P['ank0'] + (P['ank'] - P['ank0']) * clip((u - .35) / .35, 0., 1.)), 0., .6)
            zz += .13 * math.sin(fpd)
            c[o + 3] = za + P['kpf'] * (zf + zz - k[6 * L + 2]) + P['kdf'] * (zv - k[6 * L + 5])
            fr, fp, fy = k[18 + 3 * L], k[19 + 3 * L], k[20 + 3 * L]
            cf, sf = math.cos(fy), math.sin(fy)
            c[o + 4] = 400 * -(cf * fr - sf * (fp - fpd)) - 35 * k[24 + 3 * L]
            c[o + 5] = 400 * -(sf * fr + cf * (fp - fpd)) - 35 * k[25 + 3 * L]
            c[o + 6] = 250 * wrap(yaw + clip(wrap(self.yref - yaw), -.3, .3) - fy) - 28 * k[26 + 3 * L]
            c[o + 7] = 3.; c[o + 8] = 1.
        for L in (0, 1):
            kn = q[6 * L + 3]
            if self.mode and L == sw and self.ts < .35 * T and kn < .6:
                c[37 + L] = 300 * (.6 - kn) - 20 * dq[6 * L + 3]; c[39 + L] = 2.5
            elif kn < .12:
                c[37 + L] = 400 * (.12 - kn) - 25 * dq[6 * L + 3]; c[39 + L] = 3.
        if self.lib.solve(s, c, self.o):
            return (self.last / TMAX).tolist()
        tau = np.array(self.o[:12])
        self.last = tau
        if self.mode and self.ts > .06 and self.steps > 2 and abs(s[6]) < .25 and abs(s[7]) < .3:
            kn = self.kn
            if kn is None or kn[0] != self.steps:
                kn = self.kn = [self.steps, s[5], 0., 0., 0., 0, False]
            j = 6 * stf + 3
            ta = abs(tau[j]) if tau[j] < 0 else 0.
            ta = min(ta, 180. / self.gs[stf])
            kn[2] += self.o[24] * dt; kn[3] += ta * dt; kn[4] += abs(self.o[25 + stf]); kn[5] += 1
            Tw = kn[5] * dt
            if (Tw > .11 and not kn[6]) or (Tw > .2 and kn[6] is True):
                d = (kn[2] - (s[5] - kn[1])) * k[33] * (kn[4] / kn[5]) / max(kn[3], 3.)
                d = clip(d, -.6, .8)
                rel = d - self.dd[sw]
                first = kn[6] is False
                kn[6] = True if first else 2
                if not first:
                    self.dd[stf] += .5 * (d - self.dd[stf])
                if tt > 3 and self.gs[sw] < 1.2 and ((rel > .25 if first else rel > .2) and self.zerr > .008 or (self.gs[stf] > 1 and not first and abs(rel) > .06)):
                    self.gs[stf] = clip(self.gs[stf] / clip(1 - .6 * rel, .4, 1.25), 1., 3.)
        self.geff[3] = self.gs[0]; self.geff[9] = self.gs[1]
        u = np.clip(tau / TMAX * self.geff, -1, 1)
        if not np.all(np.isfinite(u)):
            u = np.zeros(12)
        self.note = [round(float(x), 3) for x in (stf if self.mode else -1, self.ts, vx, vy, self.vc, self.yref, z, k[12], k[13],
                     *k[0:3], *k[6:9], *k[18:24], tx, ty, self.intx, self.inty, self.intz, *self.o[12:24], *u, k[20], k[23], *self.gs, self.dm, *self.E, *self.dd, *self.bias, self.psi, self.tro, self.T)]
        return u.tolist()
