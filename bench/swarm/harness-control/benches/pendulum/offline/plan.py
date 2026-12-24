"""Offline swing-up (iLQR on the public MJCF's model) + TVLQR + LQR. Usage: plan.py N [T_s] [nstarts]"""
import sys,time,numpy as np
from scipy.linalg import solve_discrete_are
from model import lib,H
def lqr(l,n,Q,R):
    m=2*n+2;A=np.zeros((m,m));B=np.zeros(m);l.dyn_lin(np.zeros(m),0.,A,B);B=B[:,None]
    S=solve_discrete_are(A,B,Q,np.array([[R]]));return np.linalg.solve(R+B.T@S@B,B.T@S@A)[0],S
def solve(l,n,T,x0,U,Q,R,Qf,xlim,iters,ulim,tol=1e-5,goal=None,verbose=0,qx=0.):
    m=2*n+2;K0=np.zeros((T,m));k0=np.zeros(T);X=np.zeros((T+1,m));Un=np.zeros(T);l.dyn_roll(T,x0,X,U,k0,K0,0.,ulim,X,Un) if 0 else None
    Xz=np.zeros((T+1,m));l.dyn_roll(T,x0,Xz,U,k0,K0,0.,ulim,X,Un);U=Un.copy()
    def cost(X,U):
        e=X[-1]-goal;xb=np.maximum(0,np.abs(X[:,0])-xlim)
        c=R*(U@U)+np.einsum('ti,i,ti',X[:-1]-goal,Q,X[:-1]-goal)+e@Qf@e+qx*(xb@xb); return c if np.isfinite(c) else 1e18
    J=cost(X,U);mu=1e-6;A=np.zeros((T,m,m));B=np.zeros((T,m));new=True
    for it in range(iters):
        if new:l.dyn_linall(T,X[:-1].copy(),U,A,B)
        ok=True;Vx=2*Qf@(X[-1]-goal);Vxx=2*Qf.copy();k=np.zeros(T);K=np.zeros((T,m));dJ=0
        for t in range(T-1,-1,-1):
            At,Bt=A[t],B[t];lx=2*Q*(X[t]-goal);xx=X[t,0];ov=max(0,abs(xx)-xlim);lx[0]+=2*qx*ov*np.sign(xx)
            VA=Vxx@At;VB=Vxx@Bt
            Qu=2*R*U[t]+Bt@Vx;Quu=2*R+Bt@VB;Qux=Bt@VA;Quu_=Quu+mu
            if Quu_<=0 or not np.isfinite(Quu_): ok=False;break
            kt=-Qu/Quu_;Kt=-Qux/Quu_
            lo,hi=-ulim-U[t],ulim-U[t]
            if kt<lo:kt=lo;Kt=Kt*0
            elif kt>hi:kt=hi;Kt=Kt*0
            k[t]=kt;K[t]=Kt;dJ+=kt*Qu
            Qx=lx+At.T@Vx;Qxx=At.T@VA;Qxx[np.arange(m),np.arange(m)]+=2*Q
            if ov>0:Qxx[0,0]+=2*qx
            Vx=Qx+Kt*Quu*kt+Kt*Qu+Qux*kt;Vxx=Qxx+Quu*np.outer(Kt,Kt)+np.outer(Kt,Qux)+np.outer(Qux,Kt);Vxx=.5*(Vxx+Vxx.T)
        acc=False
        if ok:
            for al in .5**np.arange(0,12):
                Xn=np.zeros_like(X);Un=np.zeros(T);l.dyn_roll(T,x0,X,U,k,K,al,ulim,Xn,Un);Jn=cost(Xn,Un)
                if Jn<J:acc=True;break
        if acc:
            d=(J-Jn)/J;X,U,J=Xn,Un,Jn;mu=max(mu/4,1e-9) if al>.2 else mu;new=True
            if d<tol:break
        else:
            mu=max(mu*8,1e-6);new=False
            if mu>1e8:break
    return X,U,J,it
def tv(l,X,U,Sf,Q,R):
    T,m=len(U),X.shape[1];A=np.zeros((T,m,m));B=np.zeros((T,m));l.dyn_linall(T,X[:-1].copy(),U,A,B);S=Sf.copy();K=np.zeros((T,m));Qd=np.diag(Q)
    for t in range(T-1,-1,-1):
        SB=S@B[t];K[t]=(SB@A[t])/(R+B[t]@SB);S=Qd+A[t].T@S@(A[t]-np.outer(B[t],K[t]));S=.5*(S+S.T)
    return A,B,K
def main():
    n=int(sys.argv[1]);Ts=float(sys.argv[2]) if len(sys.argv)>2 else 2.5;ns=int(sys.argv[3]) if len(sys.argv)>3 else 20
    m=2*n+2;l=lib(n);Q=np.r_[4.,np.ones(n)*20,.4,np.ones(n)*.4];R=2.
    Kf,Sf=lqr(l,n,np.diag(Q),R)
    lc=lib(n,.005,2);Rn=np.r_[.02,np.zeros(n),np.zeros(n+1)]
    _,Sc=lqr(lc,n,np.diag(Q),R);T=int(Ts/.01);x0=np.r_[0,np.full(n,np.pi),np.zeros(n+1)];best=None;t0=time.time()
    for s in range(ns):
        rng=np.random.default_rng(s);U=np.convolve(rng.normal(size=T+60),np.hanning(40)/8,'same')[:T]*.6
        goal=np.zeros(m);goal[1:n+1]=2*np.pi*rng.integers(0,2)
        Qp=np.diag(np.r_[2,np.ones(n)*5,.5,np.ones(n)*.5])
        X,U,J,it=solve(lc,n,T,x0,U,Rn,.02,Qp*2,1.6,250,.75,1e-4,goal,qx=20.)
        X,U,J,it=solve(lc,n,T,x0,U,Rn,.02,Sc,1.6,250,.75,1e-5,goal,qx=20.)
        e=X[-1]-goal;tc=e@Sc@e
        print(s,'J %.3f term %.3g ang %.3g maxx %.2f it %d t %.0f'%(J,tc,np.abs(e[1:n+1]).max(),np.abs(X[:,0]).max(),it,time.time()-t0),flush=True)
        if np.abs(e[1:n+1]).max()<.12 and (best is None or J<best[0]):best=(J,X,U,goal);good=globals().get("good",0)+1;globals()["good"]=good
        if globals().get("good",0)>=1:break
    if best is None:print('NO PLAN');return 1
    J,X,U,goal=best;lc=lib(n,.005,2);A,B,Kc=tv(lc,X,U,Sc,Q,R);l=lib(n);T5=T*5;U5=np.repeat(U,5)
    X5=np.array([np.interp(np.arange(T5+1)/5,np.arange(T+1),X[:,i]) for i in range(m)]).T.copy();K5=-np.repeat(Kc,5,0)
    Xo=np.zeros((T5+1,m));Uo=np.zeros(T5);l.dyn_roll(T5,x0,X5,U5,np.zeros(T5),K5.copy(),0.,1.,Xo,Uo);U5=Uo;print('transfer ang',np.abs((Xo[-1]-goal)[1:n+1]).max())
    X,U=Xo,Uo
    e=X[-1]-goal;print('fine J %.4f ang %.3g maxx %.2f maxu %.2f'%(J,np.abs(e).max(),np.abs(X[:,0]).max(),np.abs(U).max()))
    # TVLQR
    A,B,K=tv(l,X,U,Sf,Q,R)
    np.savez(H/'offline'/f'plan{n}.npz',X=X,U=U,K=K,Kf=Kf,goal=goal)
    from body_eval import evaluate;evaluate(n)
if __name__=='__main__':main()
