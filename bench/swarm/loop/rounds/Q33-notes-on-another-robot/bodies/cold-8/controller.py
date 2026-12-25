import ctypes, os, subprocess, tempfile, json, math
HERE = os.path.dirname(os.path.abspath(__file__))
P = dict(T=.28, Z0=.85, V=1.5, WID=.13, HC=.09, COMZ=.2, COMX=0., KPZ=120., KDZ=18., KPT=500., KDT=50., KPS=500., KDS=38.,
         PRED=.007, PITCH=.03, KCOP=.1, ACC=1.0, KI=.5, KPY=100., KDY=12., MU=.7, OM=3.3, KTI=300., YR=.65, BIAS=9., KF=.9, KL=.8, TF=.02, YFF=1., MZM=42., KSL=0., PFF=.25, V1=.4, YA=.18, IZ=.8, YAM=.28,
         VR=1.5, CR=.08, GT=.7, GK=2.5, G0=.15, DEC=1.5, KG=40., VF=.95, TS=.5, YJ=3., SEP=.15, CLR=.155, LM=.805)
def build():
    d = tempfile.mkdtemp(dir=HERE)
    so = os.path.join(d, 'ctl.so')
    subprocess.run(['cc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'ctl.c'), '-lm'], check=True)
    lib = ctypes.CDLL(so)
    os.remove(so); os.rmdir(d)
    return lib
class Controller:
    def __init__(self):
        self.lib = build()
        p = (ctypes.c_double * len(P))(*P.values())
        self.s = ctypes.create_string_buffer(self.lib.st_size() + 64)
        self.lib.st_init(self.s, p)
        self.out = (ctypes.c_double * 12)()
        self.note_c = (ctypes.c_double * 24)()
        self.note = []
        self.n = 0
        f = os.path.join(HERE, 'sched.json')
        self.sched = json.load(open(f)) if os.path.exists(f) else None
        self.slot = -1
        self.hist = []
        self.I = ctypes.c_double * 42
    def act(self, s):
        try:
            return self.act_(s)
        except Exception as e:
            self.note = repr(e) + json.dumps(s, default=str)
            return None
    def conv(self, s):
        D = math.pi/180
        if 'base' in s:
            b, J, f = s['base'], s['joints'], s['feet']
            (x, y, z), (vx, vy, vz), (r, p, w), (wx, wy, wz) = b['pos'], b['vel'], b['rpy'], b['gyro']
            return dict(t=s['seq'], x=x, y=y, z=z, vx=vx, vy=vy, vz=vz, roll=r, pitch=p, yaw=w, wx=wx, wy=wy, wz=wz,
                        q=J['pos'], dq=J['vel'], contact=[f['L'], f['R']], goal=s['nav']['goal'], status=s['state'].lower())
        i, o, J, f = s['imu'], s['odom'], s['joints'], s['feet']
        n = [a+b for a in ('r', 'l') for b in ('_ankle_roll', '_ankle_pitch', '_knee', '_hip_pitch', '_hip_roll', '_hip_yaw')]
        return dict(t=s['seq'], x=o['x_m'], y=o['y_m'], z=o['z_m'], vx=o['v_mps'][0], vy=o['v_mps'][1], vz=o['v_mps'][2],
                    roll=i['roll_deg']*D, pitch=i['pitch_deg']*D, yaw=i['yaw_deg']*D, wx=i['gyro_dps'][0]*D, wy=i['gyro_dps'][1]*D, wz=i['gyro_dps'][2]*D,
                    q=[J[k]['pos_deg']*D for k in n], dq=[J[k]['vel_dps']*D for k in n], contact=[f['left'], f['right']],
                    goal=s['nav']['waypoint'], status=s['state'].lower())
    def act_(self, s):
        if 'fw' in s:
            s = self.conv(s)
        if self.sched:
            k = int(s['t']/500./self.sched[0])
            if k != self.slot and k < len(self.sched)-1:
                self.slot = k
                self.lib.st_par(self.s, (ctypes.c_double * len(P))(*{**P, **self.sched[1:][k]}.values()))
        g = s['goal']; c = s['contact']
        a = self.I(s['t'], s['x'], s['y'], s['z'], s['vx'], s['vy'], s['vz'], s['roll'], s['pitch'], s['yaw'],
                   s['wx'], s['wy'], s['wz'], *s['q'], *s['dq'], c[0], c[1], g[0], g[1], 1. if s['status'] == 'ok' else 0.)
        self.lib.step(self.s, a, self.out, self.note_c)
        self.n += 1
        if self.n % 10 == 0:
            n = self.note_c
            self.hist = (self.hist + [[round(x, 3) for x in (s['t']/500., n[0], n[1], s['x'], s['y'], s['z'], s['roll'], s['pitch'], s['yaw'], n[3], n[4], n[5], n[6], n[7], n[8], n[10], n[11], n[12], n[16], n[17], n[22], n[23], c[0], c[1], n[18], n[2],n[19],n[20], n[21])]])[-5:]
            self.note = json.dumps(self.hist)
        return list(self.out)
