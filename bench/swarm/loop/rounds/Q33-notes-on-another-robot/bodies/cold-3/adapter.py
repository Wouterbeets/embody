"""Turns any telemetry layout into the documented state dict. The layout is worked out once, from names and
units first, and checked against the last known state; after that the slots are just read."""
import math

RAD = math.pi/180
JN = ('ankle_roll', 'ankle_pitch', 'knee', 'hip_pitch', 'hip_roll', 'hip_yaw')
BAD = ('down', 'fall', 'fault', 'limp', 'lying', 'error')


def flat(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            flat(v, path+(k,), out)
    elif isinstance(o, (list, tuple)):
        for k, v in enumerate(o):
            flat(v, path+(k,), out)
    else:
        out.append((path, o))


def toks(path):
    s = '_'.join(str(p) for p in path if not isinstance(p, int))
    t = ''
    for i, ch in enumerate(s):
        if ch.isupper() and i and s[i-1].islower():
            t += '_'
        t += ch.lower() if ch.isalnum() else '_'
    return [a for a in t.split('_') if a]


def unit(tk):
    f = 1.0
    for a in tk:
        if a in ('deg', 'dps', 'degs', 'degree', 'degrees', 'degps'):
            f = RAD
        elif a in ('mm', 'mmps', 'mrad', 'mradps'):
            f = 0.001
        elif a in ('cm', 'cmps'):
            f = 0.01
        elif a in ('rpm',):
            f = 2*math.pi/60
        elif a in ('km',):
            f = 1000.0
    return f


def has(tk, *w):
    return any(a in w for a in tk)


VEL = ('vel', 'velocity', 'velocities', 'v', 'speed', 'speeds', 'rate', 'rates', 'dps', 'dq', 'qd', 'qdot', 'mps', 'cmps', 'mmps', 'rads', 'radps', 'degps', 'dpos', 'twist')
GYR = ('gyro', 'omega', 'angvel', 'w', 'angular', 'gyr')
RPY = ('rpy', 'euler', 'attitude', 'orientation', 'ori', 'angles', 'att')
QUA = ('quat', 'quaternion')
GOAL = ('goal', 'waypoint', 'wp', 'target', 'waypoints', 'next', 'dest', 'destination')
FEET = ('feet', 'foot', 'contact', 'contacts', 'touch', 'ground')
JOI = ('joint', 'joints', 'motor', 'motors', 'q', 'dq', 'qd', 'servo', 'servos', 'encoder', 'encoders', 'legs', 'actuators')


class Adapter:
    def __init__(self):
        self.map = None
        self.last = None
        self.lp = None
        self.info = ''

    def plan(self, s):
        fl = []
        flat(s, (), fl)
        vec = {}
        m = {'st': None, 't': None, 'slots': {}, 'quat': None, 'goalrel': False}
        slots = m['slots']
        jl = {}
        for path, v in fl:
            tk = toks(path)
            f = unit(tk)
            idx = [p for p in path if isinstance(p, int)]
            i = idx[-1] if idx else None
            if isinstance(v, str):
                if has(tk, 'state', 'status', 'mode', 'health') or v.lower() in ('ok', 'down', 'up'):
                    if m['st'] is None or has(tk, 'status', 'state'):
                        m['st'] = path
                continue
            if v is None:
                continue
            side = 0 if has(tk, 'l', 'left', 'lf', 'lft') else 1 if has(tk, 'r', 'right', 'rt', 'rgt') else None
            jn = None
            if has(tk, 'ankle', 'ank'):
                jn = 0 if has(tk, 'roll', 'x') else 1
            elif has(tk, 'knee', 'kn'):
                jn = 2
            elif has(tk, 'hip'):
                jn = 4 if has(tk, 'roll', 'x') else 5 if has(tk, 'yaw', 'z') else 3
            if jn is not None and side is not None:
                isv = has(tk, *VEL)
                if i is not None and not isv and not has(tk, 'pos', 'position', 'angle', 'q', 'ang', 'deg', 'rad'):
                    isv = i == 1      # [pos, vel] pairs
                slots[('dq' if isv else 'q', jn+(0 if side == 1 else 6))] = (path, f)
                continue
            if has(tk, *GOAL):
                j = i if i is not None else 0 if has(tk, 'x', 'e', 'east') else 1
                if j < 2:
                    slots[('goal', j)] = (path, f)
                continue
            if has(tk, *FEET) and (isinstance(v, bool) or v in (0, 1) or side is not None):
                j = side if side is not None else i
                if j is not None and j < 2 and ('contact', j) not in slots:
                    slots[('contact', j)] = (path, 1.0)
                continue
            if has(tk, *JOI):
                if i is not None:
                    jl.setdefault((path[:-1]), []).append((i, path, f, v, has(tk, *VEL), tk))
                continue
            if has(tk, *QUA):
                m['quat'] = m['quat'] or {}
                k = 'wxyz'[i] if i is not None else tk[-1][-1]
                if i is not None and has(tk, 'xyzw'):
                    k = 'xyzw'[i]
                m['quat'][k] = path
                continue
            ax = i if i is not None else 0 if tk[-1] in ('x', 'wx', 'vx', 'gx') or has(tk, 'x') else 1 if tk[-1] in ('y', 'wy', 'vy', 'gy') or has(tk, 'y') else 2 if tk[-1] in ('z', 'wz', 'vz', 'gz') or has(tk, 'z', 'height') else None
            l = tk[-1]
            if has(tk, *GYR) or l in ('wx', 'wy', 'wz', 'gx', 'gy', 'gz', 'p', 'r') or (has(tk, 'roll', 'pitch', 'yaw') and has(tk, *VEL)):
                if i is None:
                    ax = 0 if has(tk, 'roll', 'p') else 1 if has(tk, 'pitch') else 2 if has(tk, 'yaw', 'r') else ax
                if ax is not None and ax < 3:
                    slots[(('wx', 'wy', 'wz')[ax], None)] = (path, f)
                continue
            if has(tk, 'roll', 'pitch', 'yaw', 'heading'):
                slots[('roll' if has(tk, 'roll') else 'pitch' if has(tk, 'pitch') else 'yaw', None)] = (path, f)
                continue
            if has(tk, *RPY):
                if i is not None and i < 3:
                    slots[(('roll', 'pitch', 'yaw')[i], None)] = (path, f)
                continue
            if has(tk, 'vx', 'vy', 'vz'):
                slots[('vx' if has(tk, 'vx') else 'vy' if has(tk, 'vy') else 'vz', None)] = (path, f)
                continue
            if has(tk, *VEL) and ax is not None and ax < 3:
                slots[(('vx', 'vy', 'vz')[ax], None)] = (path, f)
                continue
            if has(tk, 'pos', 'position', 'xyz', 'odom', 'base', 'pelvis', 'body', 'x', 'y', 'z', 'height', 'loc', 'location', 'pose') and ax is not None and ax < 3:
                slots.setdefault((('x', 'y', 'z')[ax], None), (path, f))
                continue
            if l in ('t', 'tick', 'seq', 'step', 'ticks') and m['t'] is None:
                m['t'] = path
        self.lists(jl, slots)
        self.check(s, slots, fl)
        m['n'] = len(slots)
        self.map = m
        need = [(k, None) for k in ('x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz')]+[('q', i) for i in range(12)]+[('dq', i) for i in range(12)]+[('goal', 0), ('goal', 1), ('contact', 0), ('contact', 1)]
        self.info = 'missing '+str([n for n in need if n not in slots])+' '+repr(s)[:900] if any(n not in slots for n in need) else 'mapped %s' % s.get('fw', '')

    def lists(self, jl, slots):
        """joint lists without names: order and side found by comparing with the last known joints"""
        P = []
        for base in (list(range(12)), [5, 4, 3, 2, 1, 0, 11, 10, 9, 8, 7, 6]):
            P += [base, base[6:]+base[:6]]
        inter = []
        for a in (list(range(6)), [5, 4, 3, 2, 1, 0]):
            inter += [[x for j in a for x in (j, j+6)], [x for j in a for x in (j+6, j)]]
        P += inter
        got = None
        for base, it in sorted(jl.items(), key=lambda b: b[1][0][4]):
            if len(it) != 12:
                continue
            it.sort()
            name = 'dq' if it[0][4] else 'q'
            f0 = it[0][2]
            best = None
            for pi, p in enumerate(P):
                for f in ((f0,) if f0 != 1.0 else (1.0, RAD)):
                    e = 0.0
                    if self.last:
                        e = sum(abs(it[i][3]*f-self.last[name][p[i]]) for i in range(12))
                    e += (0.3 if pi else 0)+0.01*pi+(0.2 if f != f0 else 0)
                    if best is None or e < best[0]:
                        best = (e, p, f)
            if name == 'q':
                got = best
            elif got:
                best = (0, got[1], f0 if f0 != 1.0 else got[2])
            for i in range(12):
                slots[(name, best[1][i])] = (it[i][1], best[2])

    def check(self, s, slots, fl):
        """units that were not named: angles that jumped by a factor of 57"""
        if not self.last:
            return
        rf = 1.0
        for grp in (('roll', 'pitch', 'yaw'), ('wx', 'wy', 'wz'), ('x', 'y', 'z'), ('vx', 'vy', 'vz')):
            if any((g, None) not in slots for g in grp):
                continue
            raw = [self.get(s, slots[(g, None)]) for g in grp]
            old = [self.last[g] for g in grp]
            fs = (1.0, RAD) if grp[0] in ('roll', 'wx') else (1.0, 0.001, 0.01)
            e = [sum(abs(r*f-o) for r, o in zip(raw, old))+(0.1 if f != 1 else 0) for f in fs]
            f = fs[e.index(min(e))]
            if min(e) > 0.25*e[0] and grp[0] != 'wx':
                f = 1.0
            if grp[0] == 'roll':
                rf = f
            elif grp[0] == 'wx' and unit(toks(slots[('wx', None)][0])) != 1.0:
                f = 1.0
            if f != 1.0:
                for g in grp:
                    p, ff = slots[(g, None)]
                    slots[(g, None)] = (p, ff*f)
        if ('goal', 0) in slots and ('goal', 1) in slots:
            raw = [self.get(s, slots[('goal', i)]) for i in (0, 1)]
            x, y = self.last['x'], self.last['y']
            for f in (1.0, 0.01, 0.001):
                if math.hypot(raw[0]*f-x, raw[1]*f-y) < 9:
                    if f != 1.0:
                        for i in (0, 1):
                            p, ff = slots[('goal', i)]
                            slots[('goal', i)] = (p, ff*f)
                    break

    @staticmethod
    def get(s, sl):
        o = s
        for k in sl[0]:
            o = o[k]
        return float(o)*sl[1]

    def read(self, s, tick):
        if self.map is None:
            self.plan(s)
        try:
            return self.read1(s, tick)
        except (KeyError, IndexError, TypeError):
            self.plan(s)
            return self.read1(s, tick)

    def read1(self, s, tick):
        m = self.map
        L = self.last or dict(x=0., y=0., z=.95, vx=0., vy=0., vz=0., roll=0., pitch=0., yaw=0., wx=0., wy=0., wz=0., q=[0., -.12, .24, -.12, 0., 0.]*2, dq=[0.]*12, contact=[1, 1], goal=[5., 0.])
        r = {k: (list(v) if isinstance(v, list) else v) for k, v in L.items()}
        for (k, i), sl in m['slots'].items():
            v = self.get(s, sl)
            if i is None:
                r[k] = v
            else:
                r[k][i] = v
        r['contact'] = [1 if c > 0.5 else 0 for c in r['contact']]
        q = m['quat']
        if q and len(q) == 4:
            w, x, y, z = (self.get(s, (q[k], 1.0)) for k in 'wxyz')
            r['roll'] = math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y))
            r['pitch'] = math.asin(max(-1., min(1., 2*(w*y-z*x))))
            r['yaw'] = math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))
        st = 'ok'
        if m['st'] is not None:
            o = s
            for k in m['st']:
                o = o[k]
            if any(b in str(o).lower() for b in BAD):
                st = 'down'
        elif r['z'] < 0.52 or abs(r['roll']) > 1.05 or abs(r['pitch']) > 1.05:
            st = 'down'
        r['status'] = st
        r['t'] = tick
        return r
