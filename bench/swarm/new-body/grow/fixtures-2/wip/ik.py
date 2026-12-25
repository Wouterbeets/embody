"""Which way should the hand point? Static reach over candidate hand angles, right arm, waist nearly still."""
import numpy as np, arms, itertools
T=arms.Tree(); r,f,u=np.array([0,-1.,0]),np.array([1.,0,0]),np.array([0,0,1.])
lo,hi=T.lo+.03,T.hi-.03; lo[12:15],hi[12:15]=(-.6,-.1,-.1),(.6,.1,.35); hi[25]=1.28; lo[23]=-1.75
ids=np.r_[12:15,22:29]; rng=np.random.default_rng(0)
def solve(p,R,tool,rw=.35,n=8):
    best=(9,None)
    for k in range(n):
        q=np.zeros(29); q[:12]=(-.3,0,0,.62,-.32,0)*2
        if k: q[22:29]=rng.uniform(lo[22:29],hi[22:29])
        else: q[22:29]=arms.REST['r']
        for it in range(120):
            s=T.solve(q,np.array([0,0,.76]),np.eye(3)); O,W=s.O[28],s.R[28]; tip=O+W@tool
            e=np.r_[p-tip, rw*arms.rot_log(R@W.T)]; J=T.jac(s,ids,tip); J[3:]*=rw; C=np.r_[4,4,4,np.ones(7)]
            JW=J/C; dq=JW.T@np.linalg.solve(JW@J.T+1e-3*np.eye(6),np.clip(e,-.1,.1)); q[ids]=np.clip(q[ids]+np.clip(dq,-.2,.2),lo[ids],hi[ids])
        c=np.linalg.norm(p-tip)*10+np.linalg.norm(arms.rot_log(R@W.T))*.3
        if c<best[0]: best=(c,(np.linalg.norm(p-tip)*1000,np.degrees(np.linalg.norm(arms.rot_log(R@W.T))),q[ids].round(2),s.O[25].round(2)))
    return best[1]
def rot(x,y): x=x/np.linalg.norm(x); y=y-x*(x@y); y/=np.linalg.norm(y); return np.stack([x,y,np.cross(x,y)],1)
if __name__=="__main__":
    np.set_printoptions(suppress=True)
    for name,p in (("seam",.50*f+.08*r+1.39*u),("ajar",.30*f+.20*r+1.42*u),("wide",.22*f+.46*r+1.44*u),("deep",.45*f+.10*r+1.45*u)):
        for lean in (20,45,70):
            a=np.radians(lean); x=np.cos(a)*f+np.sin(a)*u
            for pn,y in (("palm up-back",-np.sin(a)*f+np.cos(a)*u),("palm down-fwd",np.sin(a)*f-np.cos(a)*u),("palm left",-r)):
                e=solve(p,rot(x,y),np.array([.205,0,0])); print(name,lean,pn,"mm %.0f deg %.0f"%e[:2],e[2],"elbow",e[3])
