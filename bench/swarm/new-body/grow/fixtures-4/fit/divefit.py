"""Left arm for a low door: can it go back, down, in under the leaf, up behind it and round with it? By stance, finger pitch and turn."""
import sys, math; sys.path[:0]=["/root/w/body","/root/w/fx"]
import numpy as np
from multiprocessing import Pool
from arms import *
from scipy.optimize import least_squares
import microwave as mw
from lowfit import hand
T=Tree(); A=mw.Steady(T); lo,hi=A.lo.copy(),A.hi.copy(); ids=ARM["l"]; L,U=lo[ids]+1e-3,hi[ids]-1e-3; tool=np.array(A.tool("l",mw.MIDDLE)); mid,half=(L+U)/2,(U-L)/2
Y=np.array(((0,1.,0),(-1.,0,0),(0,0,1.))).T; H0=mw.Microwave.HINGE
def leaf(r,a,out): return H0+r*np.array((math.cos(a),-math.sin(a)))+out*np.array((-math.sin(a),-math.cos(a)))
def job(a):
    z,D,right,H,p,under=a; pel=np.array((right,-D,H)); c=leaf(.38,.40,-.14); c[1]=min(c[1],-.03)
    way=[(-.12,-.32,z-.10,0,0),(-.10,-.28,z+under,0,0),(*c,z+under,0,0),(*c,z-.12,0,0)]
    for u in (.25,.5,.75,1.): ang=.5+(1.72-.5)*u; way.append((*leaf(.38+(.30-.38)*u,ang,-.14+.14*min(3*u,1)),z-.12,.5*u,.35*u))
    best=None
    for x0 in (mw.UP["l"],mw.NEAR,mw.BELOW,mw.RAISED,mw.PRE_LOW["l"],np.array(REST["l"])):
        v=np.clip(np.array(x0,float),L+.01,U-.01); tot=0; miss=[]; poses=[]; turn=[]
        for x,y,zz,tn,tw in way:
            g=np.array((x,y,zz)); G=hand("l",p,tn,0,.5)
            def fk(v):
                q=np.zeros(29); q[12]=tw; q[ids]=v; S=T.solve(q,pel,Y); k=ids[-1]; return S.O[k]+S.R[k]@tool,S.R[k]
            def res(v_):
                t,R=fk(v_); return np.r_[30*(t-g),.35*rot_log(G@R.T),.08*(v_-v),.25*np.maximum(0,np.abs((v_-mid)/half)-.85)*6]
            r=least_squares(res,np.clip(v,L+.002,U-.002),bounds=(L,U),max_nfev=50); t,R=fk(r.x); tot+=r.cost; miss.append(100*np.linalg.norm(t-g)); turn.append(np.linalg.norm(rot_log(G@R.T))); v=r.x; poses.append(v.round(2).tolist())
        if best is None or tot<best[0]: best=(tot,a,np.round(miss,1).tolist(),np.round(turn,1).tolist(),poses[:4])
    return best
if __name__=="__main__":
    z=float(sys.argv[1]); jobs=[(z,D,r,H,p,un) for D in (.40,.43,.47) for r in (.03,.07) for H in (.70,.74) for p in (.7,1.0,1.3) for un in (-.34,-.28)]
    with Pool(4) as P: R=sorted(P.map(job,jobs),key=lambda r:r[0])
    for r in R[:6]+[r for r in R if r[1][1:]==(.43,.07,.70,1.3,-.34)]: print("%.2f"%r[0],"D right H pitch under",r[1][1:],"miss cm",r[2],"turn",r[3],"\n     ",r[4])
