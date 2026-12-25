"""Reads the robot state whatever the firmware calls things, into the plain format."""
from math import pi

DEG = pi/180.
JN = [a+b for a in ('l', 'r') for b in ('hipyaw', 'hiproll', 'hippitch', 'knee', 'anklepitch', 'ankleroll')]


def unit(key):
    k = key.lower()
    if 'rad' in k:
        return 1.
    if 'dps' in k or 'deg' in k:
        return DEG
    if k.endswith('_mm') or 'mmps' in k or 'mm_s' in k:
        return 0.001
    if k.endswith('_cm') or 'cmps' in k or 'cm_s' in k:
        return 0.01
    return 1.


def norm(k):
    k = k.lower().replace('left', 'l').replace('right', 'r')
    return ''.join(c for c in k if c.isalnum())


def flat(d, path, out):
    if isinstance(d, dict):
        for k, v in d.items():
            flat(v, path+[str(k)], out)
    else:
        out.append((path, d))


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def seq(v, n):
    return isinstance(v, (list, tuple)) and len(v) == n


def parse(st, last):
    if 'status' in st and 'q' in st and 'roll' in st:
        return st
    o = dict(last)
    o['q'], o['dq'] = list(last['q']), list(last['dq'])
    o['contact'] = list(last['contact'])
    o['t'] = last['t']+1
    items = []
    flat(st, [], items)
    for path, v in items:
        try:
            k = path[-1].lower()
            full = '/'.join(path).lower()
            u = unit(k) if unit(k) != 1. else unit(full)
            par = norm(path[-2]) if len(path) > 1 else ''
            if isinstance(v, str):
                if any(w in k for w in ('stat', 'mode', 'health')):
                    w = v.lower()
                    o['status'] = 'ok' if w in ('ok', 'up', 'run', 'running', 'upright', 'nominal', 'active', 'walking', 'normal') else 'down'
                continue
            if k in ('t', 'seq', 'tick', 'ticks') and num(v):
                o['t'] = int(v)
                continue
            # joints by name
            hit = None
            for i, n in enumerate(JN):
                if par.startswith(n) or norm(k).startswith(n):
                    hit = i
            if hit is not None and num(v):
                vel = any(w in k for w in ('vel', 'dps', 'dq', 'speed', 'rate', 'rad_s', 'rads'))
                o['dq' if vel else 'q'][hit] = v*u
                continue
            if hit is not None and seq(v, 2):
                o['q'][hit], o['dq'][hit] = v[0]*u, v[1]*u
                continue
            if seq(v, 12):
                vel = any(w in k for w in ('vel', 'dps', 'dq', 'speed', 'rate'))
                o['dq' if vel else 'q'] = [x*u for x in v]
                continue
            if any(w in full for w in ('feet', 'foot', 'contact', 'touch')):
                if seq(v, 2):
                    o['contact'] = [1 if x else 0 for x in v]
                elif not isinstance(v, (list, tuple)):
                    side = norm(k)
                    o['contact'][0 if side.startswith('l') else 1] = 1 if v else 0
                continue
            if any(w in full for w in ('waypoint', 'goal', 'target', 'nav')):
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    o['goal'] = [v[0]*u, v[1]*u]
                elif num(v) and k[0] in 'xy':
                    o['goal'] = list(o['goal'])
                    o['goal']['xy'.index(k[0])] = v*u
                continue
            if isinstance(v, (list, tuple)) and len(v) == 3:
                if any(w in k for w in ('gyro', 'omega', 'ang', 'dps')):
                    ks = ('wx', 'wy', 'wz')
                elif any(w in k for w in ('rpy', 'euler', 'att', 'orient')):
                    ks = ('roll', 'pitch', 'yaw')
                elif k.startswith('v') or 'vel' in k or 'mps' in k:
                    ks = ('vx', 'vy', 'vz')
                elif 'pos' in k or 'xyz' in k or k.startswith('p'):
                    ks = ('x', 'y', 'z')
                else:
                    continue
                for a, x in zip(ks, v):
                    o[a] = x*u
                continue
            if num(v):
                b = k.split('_')[0]
                if b in ('x', 'y', 'z', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz', 'roll', 'pitch', 'yaw'):
                    o[b] = v*u
        except Exception:
            pass
    return o
