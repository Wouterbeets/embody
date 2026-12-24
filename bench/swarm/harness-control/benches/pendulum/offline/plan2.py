"""Multi-start multiple-shooting DDP in C. plan2.py N T_s budget_s [ulim]"""
import sys,time,ctypes as C,subprocess,numpy as np
import model;from model import params,P,H
from plan import lqr,tv
so=H/'offline'/'libfddp.so';subprocess.check_call(['gcc','-O3','-ffast-math','-fno-finite-math-only','-march=native','-shared','-fPIC',str(H/'offline/fddp.c'),'-o',str(so),'-lm'])
def mk(n,dt,sub):
    l=C.CDLL(str(so));d=C.c_double;i=C.c_int
    l.dyn_init.argtypes=[i,d,i,d,d,d,d,P,P,P];l.dyn_step.argtypes=[P,d,P];l.dyn_linall.argtypes=[i,P,P,P,P];l.dyn_roll.argtypes=[i,P,P,P,P,P,d,d,P,P];l.dyn_lin.argtypes=[P,d,P,P]
    l.fddp.argtypes=[i,P,P,P,d,P,P,d,d,d,i,d,C.POINTER(d),C.POINTER(d)]
    p=params(n);l.dyn_init(n,dt,sub,p['F'],p['d0'],p['dj'],p['Mt'],p['a'],np.ascontiguousarray(p['b']),np.ascontiguousarray(p['L']));return l
def go(l,X,U,Q,R,Qf,goal,ul,it,tol=1e-5,qx=20.):
    J=C.c_double();g=C.c_double();X=np.ascontiguousarray(X).copy();U=U.copy()
    k=l.fddp(len(U),X,U,Q,R,np.ascontiguousarray(Qf),goal,1.6,qx,ul,it,tol,C.byref(J),C.byref(g));return X,U,J.value,g.value,k
def main():
    n=int(sys.argv[1]);Ts=float(sys.argv[2]);bud=float(sys.argv[3]);ul=float(sys.argv[4]) if len(sys.argv)>4 else .75
    m=2*n+2;Q=np.r_[4.,np.ones(n)*20,.4,np.ones(n)*.4];R=2.;x0=np.r_[0,np.full(n,np.pi),np.zeros(n+1)]
    l=mk(n,.001,2);Kf,Sf=lqr(l,n,np.diag(Q),R);l=mk(n,.005,2);_,Sc=lqr(l,n,np.diag(Q),R);T=int(Ts/.01);t0=time.time();best=None;s=-1
    while time.time()-t0<bud:
        s+=1;rng=np.random.default_rng(s);goal=np.zeros(m);goal[1:n+1]=2*np.pi*rng.integers(0,2)
        c=np.clip((np.arange(T+1)/T-rng.uniform(.1,.6))/rng.uniform(.2,.6),0,1);c=c*c*(3-2*c);X=x0+(goal-x0)*c[:,None]
        for i in range(m):X[:,i]+=np.convolve(rng.normal(size=T+61),np.hanning(60)/10,'valid')[:T+1][:len(X)]*rng.uniform(0,.5)*(np.sin(np.pi*np.arange(T+1)/T)) if T+61-59>=T+1 else 0
        X[:,n+1:]=np.gradient(X[:,:n+1],.01,axis=0);X[0]=x0;X[-1]=goal
        U=np.zeros(T);Rn=np.r_[.02,np.zeros(n),np.ones(n+1)*1e-5]
        l=mk(n,.005,2)
        X,U,J,g,k=go(l,X,U,Rn,.02,np.diag(np.r_[20,np.ones(n)*200,5,np.ones(n)*5]),goal,ul,300,1e-4)
        if g>1e-3 or J>200:
            if s%20==0:print(s,'rej J %.3g gap %.2g it %d t %.0f'%(J,g,k,time.time()-t0),flush=True)
            continue
        X,U,J,g,k=go(l,X,U,Rn,.02,Sc,goal,ul,300)
        e=X[-1]-goal;term=e@Sc@e;ang=np.abs(e[1:n+1]).max();print(s,'J %.3f term %.3g ang %.3g gap %.2g maxx %.2f it %d t %.0f'%(J,term,ang,g,np.abs(X[:,0]).max(),k,time.time()-t0),flush=True)
        if g>1e-6 or ang>.1 or (best and J>=best):continue
        l=mk(n,.001,2);T5=T*5;X5=np.array([np.interp(np.arange(T5+1)/5,np.arange(T+1),X[:,i]) for i in range(m)]).T
        X,U,Jf,g,k=go(l,X5,np.repeat(U,5),Rn/5,.004,Sf,goal,ul+.05,200,1e-5,4.)
        e=X[-1]-goal;print('   fine J %.3f gap %.2g ang %.3g'%(Jf,g,np.abs(e[1:n+1]).max()),flush=True)
        if g>1e-6 or np.abs(e[1:n+1]).max()>.05:continue
        A,B,K=tv(l,X,U,Sf,Q,R);best=J;np.savez(H/'offline'/f'plan{n}.npz',X=X,U=U,K=K,Kf=Kf,goal=goal)
        from body_eval import evaluate
        if sum(r['solved'] for r in evaluate(n))==6:break
        best=None
main()
