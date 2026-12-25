import ctypes, os, subprocess, tempfile, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
# order must match the enum in walk.c
PAR = dict(V=1.82, T=.29, Z=.81, LIFT=.075, W=.17, KPT=150, KDT=20, KPS=500, KDS=40, CZ=.17, IXX=1.3, IYY=1.2, IZZ=.35, MT=31,
           RATE=.7, PREF=.03, CX=.035, KPZ=120, KDZ=18, ACC=.8, KCOP=1.5, VWEAK=1.7, CTX=0., LATG=1.1, KI=.02, APEX=.47, VF=.4, REACH=.775, YKP=50, YKD=14, MZ=.075, KF=2, SMAX=.6, LT=.61, TMIN=.21, ZW=.815, REL=30, VT=1.7)
JN = [s + n for s in ('l_', 'r_') for n in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
D2R = math.pi / 180


def build():
    d = tempfile.mkdtemp(prefix='walk')
    so = os.path.join(d, 'walk.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'walk.c'), '-lm'])
    lib = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError:
        pass
    return lib


def f(x):
    return 1.0 if x else 0.0


def read(s):
    """any telemetry layout -> (ok, 41 numbers)"""
    if 'odom' in s:
        i, o, j, ft = s['imu'], s['odom'], s['joints'], s['feet']
        return str(s['state']).lower() == 'ok', [s['seq'], o['x_m'], o['y_m'], o['z_m'], *o['v_mps'], i['roll_deg'] * D2R, i['pitch_deg'] * D2R,
            i['yaw_deg'] * D2R, *[g * D2R for g in i['gyro_dps']], *[j[n]['pos_deg'] * D2R for n in JN], *[j[n]['vel_dps'] * D2R for n in JN],
            f(ft['left']), f(ft['right']), *s['nav']['waypoint']]
    if 'base' in s:
        b, j, ft = s['base'], s['joints'], s['feet']
        return str(s['state']).lower() == 'ok', [s['seq'], *b['pos'], *b['vel'], *b['rpy'], *b['gyro'], *j['pos'], *j['vel'], f(ft['L']), f(ft['R']), *s['nav']['goal']]
    return s.get('status', 'ok') == 'ok', [s['t'], s['x'], s['y'], s['z'], s['vx'], s['vy'], s['vz'], s['roll'], s['pitch'], s['yaw'], s['wx'], s['wy'], s['wz'],
            *s['q'], *s['dq'], f(s['contact'][0]), f(s['contact'][1]), *s['goal']]


class Controller:
    def __init__(self):
        self.lib = build()
        p = np.array(list(PAR.values()), float)
        P = ctypes.POINTER(ctypes.c_double)
        self.lib.setp(p.ctypes.data_as(P), ctypes.c_int(len(p)))
        self.i = np.zeros(41); self.o = np.zeros(12); self.d = np.zeros(40)
        self.a = [x.ctypes.data_as(P) for x in (self.i, self.o, self.d)]
        self.lib.reset(1)
        self.down = False
        self.note = []
        self.k = 0

    def act(self, state):
        ok, v = read(state)
        if not ok:
            self.down = True
            return [0.0] * 12
        if self.down:
            self.lib.reset(0); self.down = False
        self.i[:] = v
        self.lib.step(*self.a)
        self.k += 1
        if self.k % 10 == 0:
            self.note = (self.note + [[round(float(x), 3) for x in self.d[:39]]])[-5:]
        return self.o.tolist()
