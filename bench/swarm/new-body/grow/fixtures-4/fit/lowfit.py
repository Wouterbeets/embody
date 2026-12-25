"""How well both arms can stand at the bar through the pull, by handle height, pelvis distance/height, finger pitch. Least squares per point, warm start."""
import sys, math, itertools; sys.path.insert(0,"/root/w/body")
import numpy as np
from multiprocessing import Pool
from arms import *
from scipy.optimize import least_squares
import microwave as mw
T=Tree(); A=mw.Steady(T); lo,hi=A.lo.copy(),A.hi.copy(); W=mw.MIDDLE; H0=mw.Microwave.HINGE
def hand(side,up,turn,close,face=.5):
    s,c,n=SIGN[side],math.cos(up),math.sin(up); f=np.array((0,1.,0)); r=np.array((1.,0,0))
    ah,ri=math.cos(turn)*f-math.sin(turn)*r, math.cos(turn)*r+math.sin(turn)*f
    x,y,k=c*ah+np.array((0,0,n)),-ri,s*close
    x,y=math.cos(k)*x+math.sin(k)*y,math.cos(k)*y-math.sin(k)*x
    z=np.cross(x,y); y=math.cos(face)*y-s*math.sin(face)*z; return np.stack((x,y,np.cross(x,y)),1)
def job(a):
    z,D,H,p,bow,bend,right=a; Y=np.array(((0,1.,0),(-1.,0,0),(0,0,1.))).T    # robot x -> plan y
    R=Y@pitch_mat(bow); pel=np.array((right,-D,H)); tot=0; worst=0; out={}
    for side in "lr":
        ids=ARM[side]; v=mw.PRE[side].copy() if z>1.45 else np.array(REST[side]); best=None
        for ang,off,wide in ((0,-.10,.065),(0,.0,.02),(.3,.0,.02),(.6,0,.02)):
            c,s=math.cos(ang),math.sin(ang); rr=.565+SIGN[side]*wide; g=H0+rr*np.array((c,-s))+(.045-off)*np.array((-s,-c)); g=np.r_[g,z-.085]; G=hand(side,p,.8*ang,.4)
            def res(v):
                q=np.zeros(29); q[14]=bend; q[ids]=v; S=T.solve(q,pel,R); k=ids[-1]; t=S.O[k]+S.R[k]@(np.array(W)*(1,SIGN[side] if 0 else 1,1)); t=S.O[k]+S.R[k]@A.tool(side,W)
                el=S.O[ids[3]]; return np.r_[20*(t-g),.35*.3*5*rot_log(G@S.R[k].T),.05*(v-v0), 3*max(0,.17-abs(el[0]-right))]
            v0=v; L,U=lo[ids]+1e-3,hi[ids]-1e-3; r=None
            for x0 in ([v] if best is not None else [v,np.array(REST[side]),mw.PRE[side],mw.UP[side]]):
                q=least_squares(res,np.clip(x0,L+1e-3,U-1e-3),bounds=(L,U),max_nfev=80)
                if r is None or q.cost<r.cost: r=q
            v=r.x; best=1; e=res(v); m=np.linalg.norm(e[:3])/20; worst=max(worst,m); tot+=r.cost
            if off<0: out[side]=v.round(2).tolist()
    return tot,worst,a,out
if __name__=="__main__":
    z=float(sys.argv[1]); jobs=[(z,D,H,p,b,w,.05) for D in (.36,.42,.48) for H in (.60,.68,.75) for p in (.2,.6,1.0) for b,w in ((0,0),(.1,.1))]+[(z,.355,.735,1.0,.15,.2,.05)]
    with Pool(4) as P:
        R=sorted(P.map(job,jobs),key=lambda r:r[0])
    for r in R[:10]+[r for r in R if r[2][1]==.355]: print(round(r[0],3),"miss cm",round(100*r[1],1),"D H pitch bow bend",r[2][1:6],r[3])
