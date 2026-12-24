"""Practice, goal by goal: keep a bank of moves; pick a goal no move reaches yet, change the moves that come nearest. Offline only."""
import sys,time,pickle,numpy as np
from collections import deque
from multiprocessing import Pool
from scipy.spatial.transform import Rotation as Ro
from sim import *
sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from body import lean
K=np.array([0,12,26,42,60,80,95]); T=100; S=None
def acts(g):
    k=np.vstack([np.zeros(20),g.reshape(6,20)]); t=np.minimum(np.arange(T)+1,95)
    return np.array([np.interp(t,K,k[:,j]) for j in range(20)]).T
def roll(g,rng):
    global S
    S=S or Sim('HandManipulatePenRotate-v1'); S.reset(rng); A=acts(g).astype('f4'); X=[]
    for t in range(T):
        S.step(A[t])
        if S.pos[2]<.05: return None
        if t>=T-6: X.append(axis(S.quat))
    X=np.array(X); return X[-1],np.degrees(np.arccos(np.clip(X@X[-1],-1,1)).max())
def job(a):
    g,seed,st=a; rng=np.random.default_rng(seed)
    if st==0: r=roll(g,rng); return g,0,(r if r and r[1]<15 else None)
    R=[roll(g,rng) for _ in range(5)]; ok=[x for x in R if x]
    if len(ok)<4: return g,1,None
    D=np.array([x[0] for x in ok]); m=D.mean(0); m/=np.linalg.norm(m); q=lean(D)@lean(m)
    return g,1,(m,float(np.degrees(np.sqrt(((2*np.arccos(np.clip(np.abs(q),0,1)))**2).mean()))+.2*np.mean([x[1] for x in ok])+4*(5-len(ok))))
def goals(rng,n):
    v=rng.uniform(-1,1,(n,3));v/=np.linalg.norm(v,axis=1)[:,None]; a=rng.uniform(-np.pi,np.pi,n)
    Q=np.c_[np.cos(a/2),np.sin(a/2)[:,None]*v]; Q*=1
    from gymnasium_robotics.utils import rotations as r
    ok=np.array([r.euler2quat(r.quat2euler(q))@q>0 for q in Q]); return axis_all(Q[ok])
def axis_all(Q): w,x,y,z=Q.T; return np.c_[2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y)]
def main(mins,src):
    rng=np.random.default_rng(int(time.time())); G=lean(goals(rng,4500)); nG=len(G)
    bank=[]; best=np.full(nG,999.); who=np.full(nG,-1)
    def dist(m): return np.degrees(2*np.arccos(np.clip(np.abs(G@lean(m)),0,1)))
    M=np.zeros((0,4))
    def add(g,m,f):
        nonlocal M
        d=dist(m)+f; b=d<best-.3
        if not (b&(best>3)).any(): return
        bank.append((g,m,f)); M=np.vstack([M,lean(m)]); best[b]=d[b]; who[b]=len(bank)-1
    s=pickle.load(open(src,'rb'))
    for x in (s.values() if isinstance(s,dict) else s): add(x[0] if len(x[0])==120 else np.r_[x[0],x[0][-20:]],x[1],x[2])
    t0=last=time.time(); n=0; conf=deque(); seed=int(time.time()*100); print('start',len(bank),(best<4.5).mean(),flush=True)
    def propose():
        U=np.flatnonzero(best>4.5); t=rng.choice(U); near=np.argsort(-np.abs(M@G[t]))[:16]; k=near[min(int(rng.exponential(3)),15)]; a=bank[k][0]; u=rng.random()
        if u<.25: b=bank[near[rng.integers(16)]][0]; g=a+rng.normal(.3,.6)*(b-a)+rng.normal(0,.02,120)
        elif u<.5: g=a+rng.normal(0,rng.choice([.05,.15,.4]),120)*(rng.random(120)<rng.choice([.05,.2,1]))
        elif u<.6: 
            b=bank[rng.integers(len(bank))][0].reshape(6,20); q=rng.integers(1,6); g=np.r_[a.reshape(6,20)[:q],b[q:]].ravel()
        else:
            g=a.reshape(6,20).copy(); q=rng.choice(6,p=[.08,.12,.15,.2,.25,.2]); g[q:]+=rng.normal(0,rng.choice([.1,.3,.8]),20)*(rng.random(20)<rng.choice([.1,.4])); g=g.ravel()
        return np.clip(g,-1,1)
    with Pool(4) as p:
        live=[]
        while time.time()-t0<mins*60:
            while len(live)<12: seed+=1; live.append(p.apply_async(job,((conf.popleft(),seed,1) if conf else (propose(),seed,0),)))
            done=[x for x in live if x.ready()]
            if not done: time.sleep(.002); continue
            live=[x for x in live if x not in done]
            for x in done:
                g,st,r=x.get(); n+=1
                if r is None: continue
                if st==0:
                    d=dist(r[0])+1
                    if ((d<best-1)&(best>4.5)).any(): conf.append(g)
                else: add(g,*r)
            if time.time()-last>60:
                last=time.time(); print(f'{(last-t0)/60:.0f}m n={n} bank={len(bank)} within 3/4.5/8/20/45: '+' '.join(f'{(best<k).mean():.3f}' for k in(3,4.5,8,20,45)),flush=True)
                keep=sorted(set(who[who>=0])); pickle.dump([bank[i] for i in keep],open('arch3.pkl','wb'))
if __name__=='__main__': main(float(sys.argv[1]),sys.argv[2])
