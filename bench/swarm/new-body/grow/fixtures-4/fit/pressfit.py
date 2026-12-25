"""How well the right index fingertip covers the search grid about a button at height z, by stance and finger pitch."""
import sys, math; sys.path[:0]=["/root/w/body","/root/w/fx"]
import numpy as np
from multiprocessing import Pool
from arms import *
from scipy.optimize import least_squares
import microwave as mw
from lowfit import hand
T=Tree(); A=mw.Steady(T); lo,hi=A.lo.copy(),A.hi.copy(); ids=ARM["r"]; L,U=lo[ids]+1e-3,hi[ids]-1e-3; tool=np.array(A.tool("r",mw.Microwave.INDEX))
Y=np.array(((0,1.,0),(-1.,0,0),(0,0,1.))).T
def job(a):
    z,D,right,p,H,bow,bend=a; pel=np.array((right,-D,H)); G=hand("r",p,0,0,.5)
    def fk(v):
        q=np.zeros(29); q[14]=bend; q[ids]=v; S=T.solve(q,pel,Y@pitch_mat(bow)); k=ids[-1]; return S.O[k]+S.R[k]@tool,S.R[k]
    best=None; mid,half=(L+U)/2,(U-L)/2
    pts=[(0,-.03,0)]+[(x,y,dz) for x in (-.055,.055) for dz in (-.05,.05) for y in (-.17,.05)]
    for x0 in (mw.UP["r"],mw.PRE["r"],mw.PRE_LOW["r"],np.array(REST["r"])):
        v=np.clip(np.array(x0,float),L+.01,U-.01); tot=worst=ang=0; near=9; home=None
        for g in pts:
            g=np.array(g)+(0,0,z); v0=v if home is None else home
            def res(v):
                t,R=fk(v); return np.r_[30*(t-g),.6*rot_log(G@R.T),.05*(v-v0),.25*np.maximum(0,np.abs((v-mid)/half)-.85)*6]
            r=least_squares(res,np.clip(v0,L+.002,U-.002),bounds=(L,U),max_nfev=60); t,R=fk(r.x)
            tot+=r.cost; worst=max(worst,np.linalg.norm(t-g)); ang=max(ang,np.linalg.norm(rot_log(G@R.T))); near=min(near,(half-np.abs(r.x-mid)).min())
            if home is None: home=r.x
        if best is None or tot<best[0]: best=(tot,worst,ang,near,a,home.round(2).tolist())
    return best
if __name__=="__main__":
    for z in map(float,sys.argv[1].split(",")):
        jobs=[(z,D,r,p,.735,b,w) for D in (.39,.43) for r in (-.18,-.12,-.06) for p in (.55,.9,1.1) for b,w in ((.15,.2),(.1,.35))]
        with Pool(4) as P: R=sorted(P.map(job,jobs),key=lambda r:r[0])
        for r in R[:7]: print(z,"cost %.2f miss %.1f cm turn %.2f margin %.2f"%(r[0],100*r[1],r[2],r[3]),"D right pitch",r[4][1:],r[5])
