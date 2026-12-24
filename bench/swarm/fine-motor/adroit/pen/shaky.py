"""Not a score: the same frozen body with the pen's start or the motor commands disturbed a little, 100 development seeds each."""
import os
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / 'kit')]
os.environ['MUJOCO_GL'] = 'egl'
import numpy as np, mujoco; from multiprocessing import get_context; from types import SimpleNamespace
def ep(j):
    kind,amt,seed=j; from run import load,plain; from embody import Loop; from worlds import make
    w=make('AdroitHandPenSparse-v2'); o=w.reset(seed); m,d=w.sim(); r=np.random.default_rng([seed,5]); 
    if kind=='start':
        d.qpos[-6:-3]+=r.normal(0,amt[0],3); d.qpos[-3:]+=r.normal(0,np.radians(amt[1]),3); mujoco.mj_forward(m,d); o['raw']=w.env.unwrapped._get_obs()
    B=load(HERE / 'body.py')(); B.reset(o,SimpleNamespace(dt=w.dt,limit=200,task='x')); L=Loop(); done=False
    while not done:
        s=plain(B.sense(o)); L.tick(s,B.propose); a=B.move(o,L.pending.get('pen'))
        if kind=='motor': a=np.clip(a+r.normal(0,amt,24),-1,1)
        o,done,_=w.step(a)
    return w.info['first_win']>0,w.info['goal_steps']>20
if __name__=='__main__':
    C=[('none',0),('motor',.01),('motor',.05),('start',(.0005,.5)),('start',(.002,2))]
    with get_context('spawn').Pool(4) as p:
        for k,a in C: x=np.mean(p.map(ep,[(k,a,s) for s in range(100)],chunksize=5),0); print(k,a,'any %.0f held %.0f'%tuple(100*x),flush=True)
