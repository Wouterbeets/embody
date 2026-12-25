"""Turns any telemetry layout into the original flat one: by names and units first, by continuity with the last good state second."""
import re
from math import pi, sin, cos, atan2, asin

D2R = pi/180
VEL = {'vel', 'velocity', 'velocities', 'speed', 'speeds', 'dq', 'qd', 'qdot', 'rate', 'rates', 'dps', 'degps', 'radps', 'rps', 'omega', 'gyro', 'mps',
       'v', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz', 'angvel', 'linvel', 'twist', 'w'}
GYR = {'gyro', 'omega', 'angvel', 'angular', 'ang', 'wx', 'wy', 'wz', 'dps', 'rates', 'rate', 'w', 'radps', 'degps'}
SIDE = {'l': 0, 'left': 0, 'lft': 0, 'r': 1, 'right': 1, 'rgt': 1}
FOOT = {'feet', 'foot', 'contact', 'contacts', 'touch', 'ground', 'grf', 'sole', 'soles', 'footswitch'}
GOAL = {'goal', 'waypoint', 'target', 'wp', 'nav', 'next', 'route', 'dest', 'destination'}
RAW = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz')
cache = {}


def toks(k):
    r = cache.get(k)
    if r is None:
        s = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', str(k)).lower()
        r = cache[k] = tuple(p for p in re.split(r'[^a-z0-9]+', s) if p)
    return r


def leaves(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            leaves(v, path+toks(k), out)
    elif isinstance(o, (list, tuple)) or hasattr(o, 'tolist'):
        o = list(o)
        if o and isinstance(o[0], (dict, list, tuple)):
            for i, v in enumerate(o):
                leaves(v, path+(('left', 'right')[i],) if len(o) == 2 else path+('i%d' % i,), out)
        else:
            out.append((path, o))
    else:
        out.append((path, o))


def scale(T):
    if 'deg' in T or 'dps' in T or 'degps' in T or 'degrees' in T:
        return D2R
    if 'mm' in T or 'mmps' in T or 'mrad' in T:
        return 1e-3
    if 'cm' in T or 'cmps' in T:
        return 1e-2
    return 1.


def joint(T):
    if 'knee' in T:
        return 3
    if 'hip' in T:
        return 0 if 'yaw' in T else 1 if 'roll' in T else 2 if 'pitch' in T else None
    if 'ankle' in T or 'ank' in T:
        return 4 if 'pitch' in T else 5 if 'roll' in T else None
    return None


def parse(S):
    L = []
    leaves(S, (), L)
    D = {}
    q = [None]*12; dq = [None]*12; con = [None, None]; goal = [None, None]
    for P, v in L:
        T = set(P)
        if isinstance(v, str):
            u = v.lower()
            if any(k in u for k in ('down', 'fall', 'fell', 'limp')):
                D['status'] = 'down'
            elif u in ('ok', 'up', 'upright', 'run', 'running', 'normal', 'active', 'walking', 'standing', 'good', 'ready'):
                D.setdefault('status', 'ok')
            continue
        if v is None:
            continue
        side = next((SIDE[p] for p in P if p in SIDE), None)
        n = len(v) if isinstance(v, list) else 0
        j = joint(T)
        if T & {'fallen', 'down', 'fall', 'fell'} and n == 0:
            D['status'] = 'down' if v else 'ok'
            continue
        if T & {'upright', 'ok'} and n == 0:
            D['status'] = 'ok' if v else 'down'
            continue
        k = scale(T)
        vel = bool(T & VEL)
        if n in (6, 12) and all(isinstance(a, (int, float)) for a in v):
            o = (side or 0)*6
            (dq if vel else q)[o:o+n] = [a*k for a in v]
        elif j is not None and side is not None and n == 0:
            (dq if vel else q)[6*side+j] = v*k
        elif j is not None and side is None and n == 2:
            for s in (0, 1):
                (dq if vel else q)[6*s+j] = v[s]*k
        elif T & FOOT and side is not None and n == 0:
            con[side] = 1 if v > 0.5 else 0
        elif T & FOOT and n == 2:
            con = [1 if a > 0.5 else 0 for a in v]
        elif T & GOAL:
            if n >= 2:
                goal = [v[0]*k, v[1]*k]
            elif 'x' in T:
                goal[0] = v*k
            elif 'y' in T:
                goal[1] = v*k
        elif T & {'t', 'tick', 'ticks', 'seq', 'step', 'count', 'frame', 'stamp', 'time'} and n == 0:
            D.setdefault('t', v)
        elif n == 4:
            D['quat'] = v
        elif n == 3:
            if T & {'rpy', 'euler', 'attitude', 'orientation', 'ori', 'orient', 'tilt'} and not vel:
                D['roll'], D['pitch'], D['yaw'] = [a*k for a in v]
            elif T & GYR:
                D['wx'], D['wy'], D['wz'] = [a*k for a in v]
            elif vel:
                D['vx'], D['vy'], D['vz'] = [a*k for a in v]
            elif not T & {'acc', 'accel', 'mag'}:
                D['x'], D['y'], D['z'] = [a*k for a in v]
        elif n == 0:
            for ax, nm in (('roll', 'wx'), ('pitch', 'wy'), ('yaw', 'wz'), ('heading', 'wz')):
                if ax in T:
                    D[nm if vel else 'yaw' if ax == 'heading' else ax] = v*k
                    break
            else:
                for i, ax in enumerate('xyz'):
                    if ax in T or 'v'+ax in T or 'w'+ax in T:
                        D[('w' if T & GYR else 'v' if vel else '')+ax] = v*k
                        break
                else:
                    if T & {'height', 'alt'}:
                        D['z'] = v*k
    D['q'], D['dq'], D['contact'], D['goal'] = q, dq, con, goal
    return D, L


def quat(w, x, y, z):
    return (atan2(2*(w*x+y*z), 1-2*(x*x+y*y)), asin(max(-1., min(1., 2*(w*y-z*x)))), atan2(2*(w*z+x*y), 1-2*(y*y+z*z)))


class Reader:
    def __init__(self):
        self.last = None
        self.keys = None

    def __call__(self, S):
        if 'status' in S and 'q' in S and 'vx' in S and 'roll' in S and 'contact' in S and 'goal' in S:
            self.last = S
            return S
        D, L = parse(S)
        old = self.last
        new = self.keys != tuple(S)
        if new:
            self.keys = tuple(S)
            self.qf = [1.]*12; self.body = False; self.xyzw = False; self.rf = {'roll': 1., 'pitch': 1., 'yaw': 1.}
        if 'quat' in D and 'roll' not in D:
            c = D['quat']
            A, B = quat(*c), quat(c[3], c[0], c[1], c[2])
            if new and old:
                o = (old['roll'], old['pitch'], old['yaw'])
                er = lambda U: sum(abs((a-b+pi) % (2*pi)-pi) for a, b in zip(U, o))
                self.xyzw = er(B) < er(A)
            D['roll'], D['pitch'], D['yaw'] = B if self.xyzw else A
        if old:
            flat = None
            for nm in ('q', 'dq'):
                for i in range(12):
                    if D[nm][i] is None:
                        D[nm][i] = old[nm][i]
            for nm in RAW:
                if nm not in D:
                    D[nm] = old[nm]
            for i in (0, 1):
                if D['contact'][i] is None:
                    D['contact'][i] = old['contact'][i]
                if D['goal'][i] is None:
                    D['goal'][i] = old['goal'][i]
            D.setdefault('status', 'ok')
            D.setdefault('t', old['t']+1)
            if new:
                for i in range(12):
                    a, b = D['q'][i], old['q'][i]
                    if abs(a-b) > 0.2 and abs(a+b) < 0.08:
                        self.qf[i] = -1.
                for nm in self.rf:
                    a, b = D[nm], old[nm]
                    if abs(a-b) > 0.1 and abs(a+b) < 0.05:
                        self.rf[nm] = -1.
                c, s = cos(old['yaw']), sin(old['yaw'])
                vx, vy = D['vx'], D['vy']
                e0 = abs(vx-old['vx'])+abs(vy-old['vy'])
                e1 = abs(c*vx-s*vy-old['vx'])+abs(s*vx+c*vy-old['vy'])
                self.body = e1 < 0.2 and e0 > 0.4
            if self.body:
                c, s = cos(D['yaw']), sin(D['yaw'])
                D['vx'], D['vy'] = c*D['vx']-s*D['vy'], s*D['vx']+c*D['vy']
            D['q'] = [a*f for a, f in zip(D['q'], self.qf)]
            D['dq'] = [a*f for a, f in zip(D['dq'], self.qf)]
            for nm, w in (('roll', 'wx'), ('pitch', 'wy'), ('yaw', 'wz')):
                D[nm] *= self.rf[nm]; D[w] *= self.rf[nm]
        self.last = D
        return D
