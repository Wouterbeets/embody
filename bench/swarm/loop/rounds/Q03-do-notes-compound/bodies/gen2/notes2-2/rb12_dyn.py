import ctypes, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def _build():
    d = tempfile.mkdtemp(prefix='so_', dir=HERE)
    so = os.path.join(d, 'dyn.so')
    subprocess.run(['cc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'dyn.c'), '-lm'], check=True)
    lib = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError: pass
    return lib
P = ctypes.c_void_p
class Model:
    def __init__(s):
        s.f = _build().dyn; s.f.argtypes = [P]*8; s.f.restype = None
        s.out = np.zeros(616); o = s.out
        s.par = np.array([31, 0, 0, .18, 1.2, 1.05, .45,
                          4.5, 0, 0, -.2, .07, .07, .012,
                          3.0, 0, 0, -.2, .045, .045, .006,
                          1.2, .035, 0, -.03, .002, .006, .007, .08], float)
        s.inp = np.zeros(36)
        base = s.inp.ctypes.data
        s.args = [base, base+24, base+48, base+72, base+96, base+192, s.par.ctypes.data, s.out.ctypes.data]
        s.M = o[:324].reshape(18, 18); s.h = o[324:342]
        s.p = []; s.R = []; s.J = []; s.b = []; s.v = []
        for L in range(2):
            f = o[342+132*L:]
            s.p.append(f[:3]); s.R.append(f[3:12].reshape(3, 3)); s.J.append(f[12:120].reshape(6, 18)); s.b.append(f[120:126]); s.v.append(f[126:132])
        s.com = o[606:609]; s.vcom = o[609:612]; s.Lc = o[612:615]
    def run(s, pos, rpy, vel, gyro, q, dq):
        i = s.inp; i[:3] = pos; i[3:6] = rpy; i[6:9] = vel; i[9:12] = gyro; i[12:24] = q; i[24:36] = dq
        s.f(*s.args); s.m = s.out[615]
