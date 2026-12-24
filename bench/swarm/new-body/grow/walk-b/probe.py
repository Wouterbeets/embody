import sys,time
from env import *
CM=np.array([(.5,0,0),(1.,0,0),(-.4,0,0),(0,.3,0),(0,-.3,0),(0,0,.8),(0,0,-.8),(.4,0,.5),(0,0,0),(0.15,0,0)])
def probe(k=8,T=300,pushN=0,**par):
    """zero corrections: per command, survival and speeds"""
    n=len(CM)*k; e=Env(n,vary=1,noise=0.3,train=False,**par); e.cmd=np.repeat(CM,k,0)
    alive=np.ones(n,bool); life=np.full(n,T); acc=np.zeros((n,3)); 
    for t in range(T):
        e.obs(); _,f,_=e.step(np.zeros((n,NA)))
        life[alive&f]=t; alive&=~f
        if t>=T//2: acc+=e.err+np.where(e.s.side[:,None]>0,e.s.c,e.s.c*(1,-1,-1))
    return life.reshape(-1,k).mean(1)/50, (acc/(T-T//2)).reshape(-1,k,3).mean(1)
if __name__=='__main__':
    par=eval('dict(%s)'%(sys.argv[1] if len(sys.argv)>1 else ''))
    t=time.time();l,v=probe(**par);print(time.time()-t)
    for c,a,b in zip(CM,l,v):print(c,a.round(2),b.round(2))
