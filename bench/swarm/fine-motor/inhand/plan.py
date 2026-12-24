"""Practice teacher for the block: search with simulator resets, offline only. Never part of a body.

  python plan.py FIRST_SEED MINUTES OUT_FOLDER       about 1,300 episodes an hour on 4 cores, 38% won
"""
import os,sys,time,numpy as np,mujoco
from multiprocessing import Pool
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','HandManipulatePenRotate','practice'))
import feel
from sim import *
SP=mujoco.mjtState.mjSTATE_INTEGRATION; S=None
def episode(a,keep=False):
    global S
    seed,K,H,E,it,dt=a; S=S or Sim('HandManipulateBlockRotateXYZ-v1'); m,d=S.m,S.d; rng=np.random.default_rng(seed); m.opt.timestep=.002
    while not S._reset(rng): pass
    g=S.env._sample_goal()[3:].astype('f8'); n=round(.04/dt); m.opt.timestep=dt
    sz=mujoco.mj_stateSize(m,SP); st=np.empty(sz); O=[];U=[]
    def look(): return np.concatenate([d.qpos[:24],d.qvel[:24],d.qvel[S.v:S.v+6],d.qpos[S.q:S.q+7]]).astype('f4')
    O.append(look())
    def ang(): return float(feel.gaps(np.r_[S.pos,S.quat],np.r_[S.pos,g])[1])
    mean=np.zeros((2,20)); t=0; cur=np.zeros(20); tr=[ang()]
    while t<100:
        mujoco.mj_getState(m,d,st,SP); mu=np.stack([cur,mean[1]]) if t else mean; sd=np.full((2,20),.6)
        rem=min(H,max(100-t,E))
        for i in range(it):
            C=np.clip(mu+rng.normal(size=(K,2,20))*sd*(rng.random((K,1,20))<.6),-1,1); C[0]=mu; J=np.empty(K)
            for k in range(K):
                mujoco.mj_setState(m,d,st,SP); c=0
                for h in range(rem):
                    f=min(1,(h+1)/(H/2)); f2=max(0,(h+1-H/2)/(H/2)); u=cur+(C[k,0]-cur)*f if h<H/2 else C[k,0]+(C[k,1]-C[k,0])*f2
                    d.ctrl[:]=np.clip(S.c+u*S.h,S.lo,S.hi); mujoco.mj_step(m,d,nstep=n)
                    if h>=rem//2 and h%2: c+=.3*ang()/(rem/4)
                p=S.pos; w=np.linalg.norm(d.qvel[S.v+3:S.v+6]); aa=ang()
                J[k]=aa+c+.02*w*(aa<.6)+20*(p[2]<.1)+30*np.linalg.norm(p[:2]-[1.0,.88])*(np.linalg.norm(p[:2]-[1.,.88])>.04)
            el=C[np.argsort(J)[:max(4,K//10)]]; mu=el.mean(0); sd=el.std(0)+.05; best=C[J.argmin()]
        mujoco.mj_setState(m,d,st,SP); c0=cur.copy()
        for h in range(min(E,100-t)):
            f=min(1,(h+1)/(H/2)); f2=max(0,(h+1-H/2)/(H/2)); cur=c0+(best[0]-c0)*f if h<H/2 else best[0]+(best[1]-best[0])*f2
            d.ctrl[:]=np.clip(S.c+cur*S.h,S.lo,S.hi); mujoco.mj_step(m,d,nstep=n); t+=1; tr.append(ang()); O.append(look()); U.append(np.clip(cur,-1,1).astype('f4'))
        mean=np.stack([best[1],best[1]])
        if S.pos[2]<.05: break
    if keep: return seed,np.array(O),np.array(U),g.astype('f4'),tr
    return tr
def gen(a): return episode(a,True)
if __name__=='__main__':
    import os,pickle; base,mins,out=int(sys.argv[1]),float(sys.argv[2]),sys.argv[3]; os.makedirs(out,exist_ok=True); t0=time.time(); B=[]; n=w=0
    def jobs():
        s=base
        while time.time()-t0<mins*60: yield (s,48,12,6,2,.004); s+=1
    from threading import Semaphore; sem=Semaphore(8)
    def feed():
        for j in jobs(): sem.acquire(); yield j
    with Pool(4) as p:
        for r in p.imap_unordered(gen,feed()):
            sem.release(); B.append(r); n+=1; w+=r[4][-1]<.1
            if len(B)==40: pickle.dump(B,open(f'{out}/{base}_{n}.pkl','wb')); print(f'{(time.time()-t0)/60:.1f}m episodes={n} win={w/n:.2f}',flush=True); B=[]
