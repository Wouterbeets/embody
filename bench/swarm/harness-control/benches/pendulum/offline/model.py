"""Analytic model with parameters read from the bench's public MJCF; checked against MuJoCo."""
import sys, ctypes as C, subprocess, numpy as np
from pathlib import Path
sys.path.insert(0,'/home/user/embody/bench/pendulum')
import world, mujoco
H=Path(__file__).resolve().parent.parent
def params(n):
    m=mujoco.MjModel.from_xml_string(world.build_mjcf(n))
    ms=m.body_mass[2:]; c=m.body_ipos[2:,2]; I=[]
    for i in range(2,2+n):
        R=np.zeros(9); mujoco.mju_quat2Mat(R,m.body_iquat[i]); R=R.reshape(3,3); I.append((R@np.diag(m.body_inertia[i])@R.T)[1,1])
    L=np.r_[m.body_pos[3:,2],m.site_pos[0,2]]
    above=np.array([ms[i+1:].sum() for i in range(n)])
    a=ms*c+L*above; b=np.zeros((n,n))
    for i in range(n):
        b[i,i]=I[i]+ms[i]*c[i]**2+L[i]**2*above[i]
        for j in range(i+1,n): b[i,j]=b[j,i]=L[i]*a[j]
    return dict(F=m.actuator_gear[0,0],d0=m.dof_damping[0],dj=m.dof_damping[1],Mt=m.body_mass[1:].sum(),a=a,b=b,L=L)
P=np.ctypeslib.ndpointer(dtype=np.float64,flags='C')
def lib(n,dt=.001,sub=2):
    so=H/'offline'/'libdyn.so'
    if not so.exists() or so.stat().st_mtime<(H/'body_src/dyn.c').stat().st_mtime:
        subprocess.check_call(['gcc','-O3','-ffast-math','-march=x86-64-v2','-shared','-fPIC',str(H/'body_src/dyn.c'),'-o',str(so),'-lm'])
    l=C.CDLL(str(so)); d=C.c_double;i=C.c_int
    l.dyn_init.argtypes=[i,d,i,d,d,d,d,P,P,P]; l.dyn_step.argtypes=[P,d,P]; l.dyn_linall.argtypes=[i,P,P,P,P]; l.dyn_roll.argtypes=[i,P,P,P,P,P,d,d,P,P]; l.dyn_lin.argtypes=[P,d,P,P]
    p=params(n); l.dyn_init(n,dt,sub,p['F'],p['d0'],p['dj'],p['Mt'],p['a'],np.ascontiguousarray(p['b']),np.ascontiguousarray(p['L']))
    return l
if __name__=='__main__':
    for n in range(2,8):
        l=lib(n); w=world.PendulumWorld(n,1); d=w.data; rng=np.random.default_rng(0); 
        s=np.r_[d.qpos[0],np.cumsum(d.qpos[1:]),d.qvel[0],np.cumsum(d.qvel[1:])].copy()
        for t in range(200):
            u=.5*np.sin(t*.03); w.step(u); o=np.empty_like(s); l.dyn_step(s,u,o); s=o
        r=np.r_[d.qpos[0],np.cumsum(d.qpos[1:]),d.qvel[0],np.cumsum(d.qvel[1:])]
        print(n,np.abs(r-s).max())
