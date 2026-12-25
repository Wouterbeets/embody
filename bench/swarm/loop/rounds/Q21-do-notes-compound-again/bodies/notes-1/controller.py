import os, ctypes, subprocess, math, tempfile
HERE=os.path.dirname(os.path.abspath(__file__))
def build():
    src=os.path.join(HERE,'wbc.c'); err=None
    for d in (HERE,tempfile.gettempdir()):
        so=os.path.join(d,'wbc_%d.so'%os.getpid())
        try:
            subprocess.run(['cc','-O3','-march=native','-ffp-contract=off','-shared','-fPIC','-o',so,src,'-lm'],check=True)
            L=ctypes.CDLL(so)
            try: os.remove(so)
            except OSError: pass
            return L
        except Exception as e: err=e
    raise err
JN=[s+n for s in('l_','r_') for n in('hip_yaw','hip_roll','hip_pitch','knee','ankle_pitch','ankle_roll')]
D2R=math.pi/180
def g(d,path):
    """dotted path; accept nested or flat keys"""
    if path in d: return d[path]
    for k in path.split('.'): d=d[k]
    return d
def decode(s):
    if 'q' in s and 'x' in s:
        return s['t'],s['status'].lower()=='ok',[s['x'],s['y'],s['z'],s['vx'],s['vy'],s['vz'],s['roll'],s['pitch'],s['yaw'],s['wx'],s['wy'],s['wz'],*s['q'],*s['dq'],*s['contact'],*s['goal'][:2]]
    ok=str(s.get('state','ok')).lower()=='ok'
    if 'base' in s or 'base.pos' in s:
        return s['seq'],ok,[*g(s,'base.pos'),*g(s,'base.vel'),*g(s,'base.rpy'),*g(s,'base.gyro'),*g(s,'joints.pos'),*g(s,'joints.vel'),g(s,'feet.L'),g(s,'feet.R'),*g(s,'nav.goal')[:2]]
    j=[g(s,'joints.'+n) if 'joints' in s else {'pos_deg':s['joints.%s.pos_deg'%n],'vel_dps':s['joints.%s.vel_dps'%n]} for n in JN]
    return s['seq'],ok,[g(s,'odom.x_m'),g(s,'odom.y_m'),g(s,'odom.z_m'),*g(s,'odom.v_mps'),
      g(s,'imu.roll_deg')*D2R,g(s,'imu.pitch_deg')*D2R,g(s,'imu.yaw_deg')*D2R,*[a*D2R for a in g(s,'imu.gyro_dps')],
      *[a['pos_deg']*D2R for a in j],*[a['vel_dps']*D2R for a in j],float(g(s,'feet.left')),float(g(s,'feet.right')),*g(s,'nav.waypoint')[:2]]
class Controller:
    PAR={0:1.7,5:.7,1:.30,2:.835,3:.05,4:.13,26:.07,27:.35,31:1,32:.05,33:3}
    def __init__(self):
        self.L=build(); self.L.ereset(); self.L.creset()
        self.P=(ctypes.c_double*40).in_dll(self.L,'P')
        for k,v in self.PAR.items(): self.P[k]=v
        self.L.setS.argtypes=[ctypes.c_int,ctypes.c_double]
        self.S=(ctypes.c_double*40)(); self.C=(ctypes.c_double*12)(); self.D=(ctypes.c_double*40)()
        self.note=''; self.dn=False; self.k=0; self.buf=[]; self.last=[0.0]*12; self.err=''
    def act(self,state):
        try:
            t,ok,s=decode(state)
            if not ok:
                if not self.dn: self.L.efall()
                self.dn=True
                self.L.creset(); self.last=[0.0]*12; return self.last
            self.dn=False
            self.S[:40]=[float(a) for a in s]
            if self.L.cstep(self.S,self.C,self.D): self.last=list(self.C)
            self.log(t)
        except Exception as e:
            self.err=repr(e)[:80]; self.note='ERR '+self.err
        return self.last
    def log(self,t):
        # one compact line every 10 ticks
        if t%10==0:
            D=self.D
            self.buf.append(' '.join('%.3g'%D[i] for i in range(38)))
            self.buf=self.buf[-5:]
            self.note='|'.join(self.buf)
