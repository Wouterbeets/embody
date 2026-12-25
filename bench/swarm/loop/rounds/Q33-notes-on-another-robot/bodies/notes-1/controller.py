import base64, os, ctypes, subprocess, tempfile, math, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PAR = dict(V=2.25, T=0.28, W=0.175, Z=0.87, H=0.075, PIV=0.02, CB=0.06, CF=0.065, CS=0.035, KCP=2.0, ACC=1.2, TD=0.009,
           MT=41.6, ZT=0.20, MU=0.6, LEAN=0.0, RMAX=0.7, ALAT=0.9, WSW=2.5, WYAW=0.6, VZUP=0.3, IFF=0.12,
           IXX=1.5, IYY=1.35, IZZ=0.47, ADAPT=1.0, KNEEMIN=0.08, LAUNCH=0.35, TDV=0.004, VMINF=0.45, ZS=0.07, XT=0.0, HZ=0.05, L1=0.48, L2=0.36, M1=6.1, M2=4.1, MF=1.6, C1=0.5, C2=0.5, XF=0.0235, ZF=0.035, DMP=1.8, WSL=4.0, PASS=0.18, WSY=2.0, ILO=-0.08, VWK=1.95, ZEND=0.035, CMIN=0.95, SLOW=0.92, VICE=1.95, MUICE=0.4, KACC=0.5, VPUSH=1.7)
DUMP = False
SC = np.array([10000] + [3000] * 3 + [10000] * 3 + [1000] * 3 + [10000] * 12 + [1000] * 12)
NAMES = [s + n for s in ('r_', 'l_') for n in ('ankle_roll', 'ankle_pitch', 'knee', 'hip_pitch', 'hip_roll', 'hip_yaw')]
D2R = math.pi / 180


def build():
    fd, tmp = tempfile.mkstemp(suffix='.so', dir=HERE)
    os.close(fd)
    subprocess.check_call(['cc', '-O3', '-march=native', '-ffast-math', '-fno-finite-math-only', '-shared', '-fPIC', '-o', tmp,
                           os.path.join(HERE, 'wbc.c'), '-lm'])
    lib = ctypes.CDLL(tmp)
    os.unlink(tmp)
    return lib


class Controller:
    def __init__(self):
        self.lib = build()
        p = np.array(list(PAR.values()), float)
        self.lib.setp(p.ctypes.data_as(ctypes.c_void_p), len(p))
        self.inp = np.zeros(41)
        self.out = np.zeros(12)
        self.dbg = np.zeros(40)
        self.pi, self.po, self.pd = [a.ctypes.data_as(ctypes.c_void_p) for a in (self.inp, self.out, self.dbg)]
        self.lib.reset(1)
        self.down = False
        self.n = 0
        self.off = [0.0, 0.0]
        self.win = collections.deque(maxlen=24)
        self.integ = [0.0, 0.0]
        self.cnt = 0
        self.note = ''
        self.layout = None
        self.msg = ''
        self.hist = collections.deque(maxlen=5)

    def parse(self, s):
        a = self.inp
        if 'q' in s and 'roll' in s:
            a[0] = s['t'] * 0.002
            a[1:4] = s['x'], s['y'], s['z']
            a[4:7] = s['vx'], s['vy'], s['vz']
            a[7:10] = s['roll'], s['pitch'], s['yaw']
            a[10:13] = s['wx'], s['wy'], s['wz']
            a[13:25] = s['q']
            a[25:37] = s['dq']
            a[37:39] = s['contact']
            a[39:41] = s['goal']
            return s.get('status', 'ok'), 1
        if 'base' in s:
            b = s['base']
            a[0] = s['seq'] * 0.002
            a[1:4] = b['pos']; a[4:7] = b['vel']; a[7:10] = b['rpy']; a[10:13] = b['gyro']
            a[13:25] = s['joints']['pos']; a[25:37] = s['joints']['vel']
            a[37] = s['feet']['L']; a[38] = s['feet']['R']
            a[39:41] = s['nav']['goal']
            return s['state'], 2
        i, o, j = s['imu'], s['odom'], s['joints']
        a[0] = s['seq'] * 0.002
        a[1:4] = o['x_m'], o['y_m'], o['z_m']
        a[4:7] = o['v_mps']
        a[7:10] = i['roll_deg'] * D2R, i['pitch_deg'] * D2R, i['yaw_deg'] * D2R
        a[10:13] = [g * D2R for g in i['gyro_dps']]
        a[13:25] = [j[n]['pos_deg'] * D2R for n in NAMES]
        a[25:37] = [j[n]['vel_dps'] * D2R for n in NAMES]
        a[37] = s['feet']['left']; a[38] = s['feet']['right']
        a[39:41] = s['nav']['waypoint']
        return s['state'], 3

    def tilt(self):
        a = self.inp
        r, p = a[7] - self.off[0], a[8] - self.off[1]
        k = a[11] * math.sin(r) + a[12] * math.cos(r)
        self.integ[0] += 0.002 * (a[10] + math.tan(p) * k)
        self.integ[1] += 0.002 * (a[11] * math.cos(r) - a[12] * math.sin(r))
        w = self.win
        w.append((a[7] - self.integ[0], a[8] - self.integ[1]))
        if len(w) == 24:
            l = list(w)
            d = [sum(x[i] for x in l[16:]) / 8 - sum(x[i] for x in l[:8]) / 8 for i in (0, 1)]
            if max(abs(d[0]), abs(d[1])) > 0.02:
                self.cnt += 1
                if self.cnt >= 9:
                    self.off[0] += d[0]; self.off[1] += d[1]
                    w.clear(); self.cnt = 0
            else:
                self.cnt = 0
        a[7] -= self.off[0]
        a[8] -= self.off[1]

    def act(self, state):
        self.n += 1
        try:
            status, lay = self.parse(state)
        except Exception as e:
            self.note = 'PARSE %r %r' % (e, state)
            return None
        if lay != self.layout:
            self.layout = lay
            if lay != 1:
                self.msg = repr(state)[:1500]
        if str(status).lower() != 'ok':
            self.down = True
            self.note = 'down'
            return [0.0] * 12
        if self.down:
            self.down = False
            self.win.clear(); self.cnt = 0
            self.lib.reset(0)
        self.tilt()
        raw = self.inp.copy()
        self.lib.step(self.pi, self.po, self.pd)
        if DUMP:
            self.cs = self.cs + self.out / 4
            if self.n % 4 == 0:
                r = np.concatenate([raw[3:37] * SC, self.cs * 20000, [(self.dbg[1] + 2 * raw[37] + 4 * raw[38] + 8 * self.dbg[0]), self.dbg[2] * 10000]])
                self.raw.append(np.clip(r, -32000, 32000).astype(np.int16)); self.cs = 0
            if self.n % 50 == 0:
                self.note = 'D' + base64.b85encode(np.array(self.raw).tobytes()).decode(); self.raw = []
            return self.out.tolist()
        d = self.dbg
        self.hist.append([round(float(v), 3) for v in d[:39]])
        if self.n % 10 == 0 or self.msg:
            if self.n % 50 == 0:
                self.note = repr([self.msg, [round(float(o), 3) for o in self.off], list(self.hist)[-1:] + self.sub])
                self.msg = ''; self.sub = []
            elif self.n % 10 == 0:
                self.sub.append(self.hist[-1])
        return self.out.tolist()

    sub = []
    raw = []
    cs = 0
