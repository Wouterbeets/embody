"""Practice bench: raw MuJoCo copy of the env dynamics, for offline practice only."""
import os
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'): os.environ.setdefault(v,'1')
import numpy as np, mujoco, gymnasium, gymnasium_robotics
gymnasium.register_envs(gymnasium_robotics)
class Sim:
    def __init__(s,task):
        s.env=gymnasium.make(task).unwrapped; s.env.reset(seed=0)
        s.m,s.d=s.env.model,s.env.data
        lo,hi=s.m.actuator_ctrlrange.T; s.c,s.h=(lo+hi)/2,(hi-lo)/2; s.lo,s.hi=lo,hi
        j=s.m.joint('object:joint'); s.q=int(j.qposadr[0]); s.v=int(j.dofadr[0])
    def reset(s,rng):
        while not s.env._reset_sim_seeded(rng) if hasattr(s.env,'_reset_sim_seeded') else not s._reset(rng): pass
    def _reset(s,rng):
        s.env._np_random=rng; return s.env._reset_sim()
    def step(s,a):
        s.d.ctrl[:]=np.clip(s.c+a*s.h,s.lo,s.hi); mujoco.mj_step(s.m,s.d,nstep=20)
    @property
    def pos(s): return s.d.qpos[s.q:s.q+3].copy()
    @property
    def quat(s): return s.d.qpos[s.q+3:s.q+7].copy()
def axis(q): w,x,y,z=q; return np.array([2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y)])
