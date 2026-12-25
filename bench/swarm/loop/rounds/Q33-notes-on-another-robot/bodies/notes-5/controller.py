import ctypes, os, subprocess, tempfile, math
HERE = os.path.dirname(os.path.abspath(__file__))
# order must match the enum in wbc.c
PAR = dict(Z=.86, T=.29, W=.18, VMAX=2.2, LEAN=.06, COMZ=.20, TM=41.6, DP=1, DV=.9, KCOP=2.0, PIV=.03, LIFT=.095,
           WYAW=.7, WSW=5, MU=.7, ACC=1.3, RMAX=.75, COMX=0, IX=1.5, IY=1.35, IZ=.47, FWDC=.085, CLIMB=.3, LOWER=.6, TIMP=0,
           PACE=81.5, SEP=.20, ALAT=1.15, BRAKE=0, TOE=0.06, VGAIN=.9, WKZ=0.02, WKV=1.8, MZ=.085, AZLO=-4, PHX=.92, AMX=9, WTR=20, WCOP=3, HK=90, HD=12, WLAT=10, AKK=50, CLO=-.02, LAG=4, TIN=.12)
D2R = math.pi / 180
ORD = ['ankle_roll', 'ankle_pitch', 'knee', 'hip_pitch', 'hip_roll', 'hip_yaw']

def build():
    src = os.path.join(HERE, 'wbc.c')
    d = tempfile.mkdtemp(prefix='wbc', dir=HERE)
    so = os.path.join(d, 'wbc.so')
    subprocess.check_call(['cc', '-O3', '-march=native', '-ffast-math', '-fno-finite-math-only', '-shared', '-fPIC', '-w', src, '-o', so, '-lm'])
    lib = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError:
        pass
    return lib

def decode(s):
    """any known layout -> (ok, flat list)"""
    if 'q' in s:
        return s.get('status', 'ok') == 'ok', [s['t'] * .002, s['x'], s['y'], s['z'], s['vx'], s['vy'], s['vz'], s['roll'], s['pitch'], s['yaw'],
            s['wx'], s['wy'], s['wz'], *s['q'], *s['dq'], *s['contact'], *s['goal']]
    ok = str(s.get('state', s.get('status', 'ok'))).lower() == 'ok'
    t = s.get('seq', s.get('t', 0)) * .002
    if 'base' in s:
        b = s['base']; j = s['joints']; f = s['feet']
        return ok, [t, *b['pos'], *b['vel'], *b['rpy'], *b['gyro'], *j['pos'], *j['vel'], float(f['L']), float(f['R']), *s['nav']['goal']]
    i = s['imu']; o = s['odom']; j = s['joints']; f = s['feet']
    names = [p + n for p in ('r_', 'l_') for n in ORD]
    return ok, [t, o['x_m'], o['y_m'], o['z_m'], *o['v_mps'], i['roll_deg'] * D2R, i['pitch_deg'] * D2R, i['yaw_deg'] * D2R,
        *[g * D2R for g in i['gyro_dps']], *[j[n]['pos_deg'] * D2R for n in names], *[j[n]['vel_dps'] * D2R for n in names],
        float(f['left']), float(f['right']), *s['nav']['waypoint']]

class Controller:
    def __init__(self):
        self.lib = build()
        self.inp = (ctypes.c_double * 41)(); self.out = (ctypes.c_double * 12)(); self.dbg = (ctypes.c_double * 64)()
        p = list(PAR.values()); self.lib.init((ctypes.c_double * len(p))(*p), len(p))
        self.note = ''; self.k = 0; self.h = []; self.bad = None

    def act(self, s):
        try:
            ok, v = decode(s)
        except Exception as e:
            if self.bad is None:
                self.bad = 'BAD ' + repr(e) + ' ' + repr(s)[:1500]
            self.note = self.bad
            return None
        if not ok:
            self.lib.reset_(); self.note = 'down'
            return [0.0] * 12
        self.inp[:] = v
        self.lib.step(self.inp, self.out, self.dbg)
        self.k += 1
        d = self.dbg
        if self.k % 10 == 1:
            self.h.append([round(x, 3) for x in (d[1], d[3], d[4], d[5], d[9], d[25], d[26], d[27], d[16], d[17], d[15], d[36], d[37], d[38], d[42], d[43], d[44])]); self.h = self.h[-5:]
            self.note = [[round(x, 3) for x in d[:48]], self.h]
            if self.k % 1000 < 50:
                r = (ctypes.c_double * 48)(); self.lib.regs(r); self.note.append([[round(r[4*i]/(r[4*i+1]+1e-9), 2), round(r[4*i+2]/(r[4*i+3]+1e-9), 1)] for i in range(12)])
        return list(self.out)
