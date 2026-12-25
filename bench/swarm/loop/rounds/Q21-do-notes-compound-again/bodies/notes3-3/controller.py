import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = dict(V=2.3, T=.28, W=.18, H=.805, PIV=.0, BUMP=.075, KC=2.0, TOE=.09, ACC=1.5, TRIM=0, LEAN=0.0,
              WCOP=2.0, WTR=4.5, WYAW=0.7, WSH=1.4, WZ=10.0, MU=.6, BOWSEP=.18, RMAX=.55, CLIMB=.3, RATIO=.9,
              TSTR=.66, WSR=30.0, SHOVE=0, PACE=1, HEEL=.06, VWEAK=1.85, TR=.91, WLAT=4.0, PIVW=.04, HWEAK=.03, ANKC=80, LATM=.52, VDIST=.8)
NAMES = [a + b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
D = math.pi / 180


def build():
    src = os.path.join(HERE, 'wb.c')
    d = tempfile.mkdtemp()
    out = os.path.join(d, 'wb.so')
    subprocess.check_call(['cc', '-O3', '-march=native', '-ffast-math', '-fno-finite-math-only', '-shared', '-fPIC', '-o', out, src, '-lm'])
    return ctypes.CDLL(out)


class Controller:
    def __init__(self):
        self.lib = build()
        p = np.array(list(PARAMS.values()), float)
        self.lib.setp(p.ctypes.data_as(ctypes.c_void_p), len(p))
        self.i = np.zeros(42)
        self.o = np.zeros(12)
        self.n = np.zeros(64)
        self.a = [x.ctypes.data_as(ctypes.c_void_p) for x in (self.i, self.o, self.n)]
        self.hist = []
        self.note = []

    def read(self, s):
        if 'imu' in s:
            im, od, j, f = s['imu'], s['odom'], s['joints'], s['feet']
            return ([s['seq'] * .002, od['x_m'], od['y_m'], od['z_m'], *od['v_mps'], im['roll_deg'] * D, im['pitch_deg'] * D, im['yaw_deg'] * D]
                    + [g * D for g in im['gyro_dps']] + [j[k]['pos_deg'] * D for k in NAMES] + [j[k]['vel_dps'] * D for k in NAMES]
                    + [f['left'], f['right'], *s['nav']['waypoint'], str(s['state']).lower() == 'ok'])
        if 'base' in s:
            b, j, f = s['base'], s['joints'], s['feet']
            return [s['seq'] * .002, *b['pos'], *b['vel'], *b['rpy'], *b['gyro'], *j['pos'], *j['vel'], f['L'], f['R'], *s['nav']['goal'], str(s['state']).lower() == 'ok']
        return [s['t'] * .002, s['x'], s['y'], s['z'], s['vx'], s['vy'], s['vz'], s['roll'], s['pitch'], s['yaw'], s['wx'], s['wy'], s['wz'],
                *s['q'], *s['dq'], *s['contact'], *s['goal'], s.get('status', 'ok') == 'ok']

    def act(self, s):
        try:
            self.i[:] = self.read(s)
        except (KeyError, TypeError, ValueError):
            self.note = 'badstate ' + str(s)[:300]
            return [float(x) for x in self.o]
        k = self.lib.act(*self.a)
        if s.get('t', s.get('seq', 0)) % 10 == 0:
            self.hist.append([round(float(x), 3) for x in self.n[:k]])
            self.hist = self.hist[-5:]
            self.note = list(self.hist)
        return [float(x) for x in self.o]
