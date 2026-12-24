import sys,numpy as np,subprocess
from model import lib,params,H
from scipy.linalg import solve_discrete_are
def export(n):
    p=params(n);l=lib(n);z=np.load(H/'offline'/f'plan{n}.npz');m=2*n+2;T=len(z['U'])
    A=np.zeros((m,m));B=np.zeros(m);x=np.r_[0,np.full(n,np.pi),np.zeros(n+1)];l.dyn_lin(x,0.,A,B);B=B[:,None]
    Q=np.diag(np.r_[20.,np.ones(n)*20,1,np.ones(n)*2]);R=np.array([[1.]]);S=solve_discrete_are(A,B,Q,R);Kd=np.linalg.solve(R+B.T@S@B,B.T@S@A)[0]
    X=z['X'][:T].copy()
    with open(H/'body'/f'plan{n}.bin','wb') as f:
        for a in ([n,T,.001,2,p['F'],p['d0'],p['dj'],p['Mt'],0],p['a'],p['b'],p['L'],X,z['U'],z['K'],z['Kf'],Kd):f.write(np.asarray(a,float).tobytes())
(H/'body').mkdir(exist_ok=True)
if not (H/'body/ctl.so').exists() or (H/'body/ctl.so').stat().st_mtime<(H/'body_src/ctl.c').stat().st_mtime: subprocess.check_call(['gcc','-O3','-march=x86-64-v2','-shared','-fPIC',str(H/'body_src/ctl.c'),'-o',str(H/'body/ctl.so'),'-lm'])
for n in map(int,sys.argv[1:]):export(n)
