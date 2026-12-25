"""Reads the robot's state when its layout or units change: known layouts directly, unknown ones by names and by
continuity with the last state that was understood."""
import math
import re

D = math.pi / 180
JN = ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')
SCAL = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz')
KIND = dict(zip(SCAL, ['pos'] * 3 + ['vel'] * 3 + ['ang'] * 3 + ['gyr'] * 3))
TOL = dict(pos=0.03, vel=0.25, ang=0.04, gyr=0.6, q=0.04, dq=1.2, goal=0.02, con=0.4)
SC = dict(pos=(1, .001, .01), vel=(1, .001, .01), ang=(1, D, .001), gyr=(1, D, .001), q=(1, D, .001), dq=(1, D, .001),
          goal=(1, .001, .01), con=(1,))
RATE = {'vel', 'velocity', 'v', 'dq', 'qd', 'speed', 'speeds', 'rate', 'rates', 'gyro', 'omega', 'w', 'dps', 'mps', 'twist',
        'vx', 'vy', 'vz', 'wx', 'wy', 'wz', 'angvel', 'linvel', 'qdot', 'rps', 'velocities', 'ang_vel'}
LEGW = {'q', 'dq', 'qd', 'joint', 'joints', 'hip', 'knee', 'ankle', 'leg', 'legs', 'motor', 'motors', 'encoders', 'enc'}
FEET = {'feet', 'foot', 'contact', 'contacts', 'touch', 'ground', 'sole'}
GOAL = {'goal', 'waypoint', 'target', 'wp', 'nav', 'next'}


def known(m):
    if 'q' in m and 'status' in m and 'yaw' in m:
        return m
    if 'base' in m and 'pos' in m['joints']:
        b, j = m['base'], m['joints']
        return _mk(m['seq'], b['pos'], b['vel'], b['rpy'], b['gyro'], j['pos'], j['vel'], [m['feet']['L'], m['feet']['R']],
                   m['nav']['goal'], m['state'])
    i, o, n = m['imu'], m['odom'], m['joints']
    js = [n[a + '_' + b] for a in 'lr' for b in JN]
    return _mk(m['seq'], [o['x_m'], o['y_m'], o['z_m']], o['v_mps'], [i[k] * D for k in ('roll_deg', 'pitch_deg', 'yaw_deg')],
               [g * D for g in i['gyro_dps']], [j['pos_deg'] * D for j in js], [j['vel_dps'] * D for j in js],
               [m['feet']['left'], m['feet']['right']], m['nav']['waypoint'], m['state'])


def _mk(t, p, v, r, w, q, dq, c, goal, st):
    s = dict(zip(SCAL, list(p) + list(v) + list(r) + list(w)))
    s.update(t=int(t), q=list(q), dq=list(dq), contact=[int(c[0]), int(c[1])], goal=list(goal), status=str(st).lower())
    if not all(isinstance(s[k], (int, float)) for k in SCAL) or len(s['q']) != 12 or len(s['dq']) != 12:
        raise ValueError('layout')
    return s


def flat(m, path=()):
    out = {}
    it = m.items() if isinstance(m, dict) else enumerate(m)
    for k, v in it:
        p = path + (k,)
        if isinstance(v, (dict, list, tuple)):
            if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(a, float) for a in v) \
                    and abs(sum(a * a for a in v) - 1) < 0.02:
                for tag, (w, x, y, z) in (('wxyz', v), ('xyzw', (v[3], v[0], v[1], v[2]))):
                    out[p + (tag, 'roll')] = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
                    out[p + (tag, 'pitch')] = math.asin(max(-1, min(1, 2 * (w * y - z * x))))
                    out[p + (tag, 'yaw')] = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
            else:
                out.update(flat(v, p))
        elif isinstance(v, bool):
            out[p] = int(v)
        else:
            out[p] = v
    return out


def words(p):
    w = []
    for k in p:
        if isinstance(k, str):
            w += [a.lower() for a in re.findall(r'[A-Z]?[a-z]+|[A-Z]+', k)] + [k.lower()]
    return set(w)


def side(w):
    return 0 if w & {'l', 'left'} else 1 if w & {'r', 'right'} else None


class Reader:
    N = 12

    def __init__(self):
        self.last = None
        self.map = None
        self.keys = None
        self.buf = []
        self.count = 0

    def read(self, m):
        """The state in the usual layout, or None while still working it out."""
        if self.map is None:
            try:
                s = known(m)
                self.last = s
                self.buf = []
                self.count = 0
                return s
            except Exception:
                pass
        self.count += 1
        f = flat(m)
        ks = tuple(f)
        if self.map is None or any(p not in f for p in self.need):
            self.map = None
            if self.last is None:
                return None
            if self.buf and self.buf[0].keys() != f.keys():
                self.buf = []
            self.buf.append(f)
            if len(self.buf) < self.N:
                return None
            self.learn()
            self.buf = []
        s = self.decode(f)
        self.last = s
        self.count = 0
        return s

    def ref(self, k):
        s, dt = self.last, 0.002 * k
        r = {}
        for a, b in zip(SCAL[:3], SCAL[3:6]):
            r[a], r[b] = s[a] + s[b] * dt, s[b]
        for a, b in zip(SCAL[6:9], SCAL[9:]):
            r[a], r[b] = s[a] + s[b] * dt, s[b]
        for j in range(12):
            r['q', j], r['dq', j] = s['q'][j] + dt * s['dq'][j], s['dq'][j]
        for j in range(2):
            r['goal', j], r['con', j] = s['goal'][j], s['contact'][j]
        return r

    def learn(self):
        n0 = self.count - len(self.buf)
        refs = [self.ref(n0 + i + 1) for i in range(len(self.buf))]
        num = [p for p, v in self.buf[0].items() if isinstance(v, (int, float))]
        cand = []
        for f in refs[0]:
            kind = f[0] if isinstance(f, tuple) else KIND[f]
            for p in num:
                w = words(p)
                idx = p[-1] if isinstance(p[-1], int) else None
                pen = 0.
                leg = bool(w & LEGW) and not w & {'base', 'imu', 'body', 'odom', 'torso', 'pelvis'}
                rate = bool(w & RATE)
                if (kind in ('q', 'dq')) != leg:
                    pen += 3
                if (kind in ('vel', 'gyr', 'dq')) != rate:
                    pen += 2
                if (kind == 'con') != bool(w & FEET):
                    pen += 6
                if (kind == 'goal') != bool(w & GOAL):
                    pen += 6
                if kind in ('q', 'dq'):
                    j, sd = f[1] % 6, side(w)
                    if sd is not None and sd != f[1] // 6:
                        pen += 8
                    for part in ('hip', 'knee', 'ankle'):
                        if part in w and part not in JN[j]:
                            pen += 8
                    for part in ('yaw', 'roll', 'pitch'):
                        if part in w and part not in JN[j] and j != 3:
                            pen += 8
                    if idx is not None and idx != f[1] and idx != j:
                        pen += 0.7
                elif kind in ('con', 'goal'):
                    sd = side(w) if kind == 'con' else None
                    if sd is not None and sd != f[1]:
                        pen += 8
                    if idx is not None and idx != f[1]:
                        pen += 0.7
                    if kind == 'goal' and w & {'x', 'y'} and 'xy'[f[1]] not in w:
                        pen += 8
                else:
                    if idx is not None and idx != SCAL.index(f) % 3:
                        pen += 1.5
                    if w & {'roll', 'pitch', 'yaw'} and f not in w and kind != 'gyr':
                        pen += 5
                for sc in SC[kind]:
                    for sg in (1, -1) if kind != 'con' else (1,):
                        e = 0.
                        for b, r in zip(self.buf, refs):
                            d = b[p] * sc * sg - r[f]
                            if f == 'yaw':
                                d = (d + math.pi) % (2 * math.pi) - math.pi
                            e += min(abs(d) / TOL[kind], 20)
                        hint = 0.
                        if sc == D and kind in ('ang', 'gyr', 'q', 'dq') and w & {'deg', 'dps', 'degrees'}:
                            hint = -1.
                        cand.append((e / len(refs) + pen + (0.3 if sc != 1 else 0) + hint + (1.0 if sg < 0 else 0), str(f), f, p, sc * sg))
        cand.sort(key=lambda c: c[:2])
        mp, used = {}, set()
        # twelve numbers in a row: try the usual orders for angles and speeds together
        groups = {}
        for p in num:
            ii = [i for i, k in enumerate(p) if isinstance(k, int)]
            if len(ii) == 1:
                groups.setdefault(p[:ii[0]] + ('*',) + p[ii[0] + 1:], []).append(p)
        groups = {k: v for k, v in groups.items() if len(v) == 12}
        inter = [j + 6 * k for j in range(6) for k in (0, 1)]
        order = [list(range(12)), list(range(6, 12)) + list(range(6)), inter, [(i + 6) % 12 for i in inter],
                 list(range(11, -1, -1)), list(range(5, -1, -1)) + list(range(11, 5, -1))]
        best = None
        for o in order:                       # o[i]: which joint stands at place i
            tot, sel = 0., {}
            for kind in ('q', 'dq'):
                bk = None
                for g, ps in groups.items():
                    rate = bool(words(g) & RATE)
                    for sc in SC[kind]:
                        e = sum(min(abs(b[ps[i]] * sc - r[kind, o[i]]) / TOL[kind], 20) for b, r in zip(self.buf, refs)
                                for i in range(12)) / 12 / len(refs) + (0.5 if rate != (kind == 'dq') else 0)
                        if bk is None or e < bk[0]:
                            bk = (e, {(kind, o[i]): (ps[i], sc) for i in range(12)})
                if bk:
                    tot += bk[0]
                    sel.update(bk[1])
            if len(sel) == 24 and (best is None or tot < best[0]):
                best = (tot, sel)
        if best and best[0] < 4:
            mp.update(best[1])
            used.update(p for p, _ in best[1].values())
        for c, _, f, p, sc in cand:
            if f not in mp and p not in used:
                mp[f] = (p, sc)
                used.add(p)
        # one unit for all joints of a kind
        for kind in ('q', 'dq'):
            a = [abs(mp[kind, j][1]) for j in range(12)]
            u = max(set(a), key=a.count)
            for j in range(12):
                p, sc = mp[kind, j]
                mp[kind, j] = (p, math.copysign(u, sc))
        st = [p for p, v in self.buf[0].items() if words(p) & {'state', 'status', 'mode', 'fallen', 'down', 'upright', 'health'} and p not in used]
        st.sort(key=lambda p: not isinstance(self.buf[0][p], str))
        self.stp = st[0] if st else None
        self.okv = self.buf[0][self.stp] if st else None
        self.map = mp
        self.need = [p for p, _ in mp.values()]

    def decode(self, f):
        g = {k: f[p] * sc for k, (p, sc) in self.map.items()}
        s = {k: g[k] for k in SCAL}
        s['t'] = self.last['t'] + self.count
        s['q'] = [g['q', j] for j in range(12)]
        s['dq'] = [g['dq', j] for j in range(12)]
        s['contact'] = [int(g['con', 0] > 0.5), int(g['con', 1] > 0.5)]
        s['goal'] = [g['goal', 0], g['goal', 1]]
        s['status'] = 'ok' if self.stp is None or f.get(self.stp) == self.okv else 'down'
        return s
