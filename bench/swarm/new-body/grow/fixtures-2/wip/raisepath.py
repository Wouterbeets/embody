import numpy as np, itertools
from arms import *
import overhead as o
T=Tree(); P=[(0,0,0),(.105,.0,0),(.217,-.005,.0285),(.217,-.005,-.0285),(.1,.05,0)]
def ext(q,bend=0):
    x=np.zeros(29); x[14]=bend; x[22:29]=q; s=T.solve(x,np.array((0,0,.76)),np.eye(3)); k=28
    return np.array([s.O[k]+s.R[k]@np.array(p) for p in P]+[s.O[25]])
def path(poses,rate=2.0):
    w=-9; out=[]
    q=np.array(poses[0],float)
    for t in poses[1:]:
        t=np.array(t,float)
        n=int(np.abs(t-q).max()/.05)+1
        q0=q.copy()
        for k in range(n+1):
            q=q0+np.clip(t-q0,-.05*k,.05*k); E=ext(q); low=E[E[:,2]<.96]
            if len(low): out.append((low[:,0].max(), low[low[:,0].argmax(),2], np.abs(E[:,1]).max(), E[:,1].max()))
    out=np.array(out); i=out[:,0].argmax(); return out[i,0],out[i,1],out[:,2].max(),out[:,3].max()
S=np.array((.45,-.16,0,1.15,0,0,0)); W=np.array((.6,-.5,0,.95,0,0,0))
B,U=o.BACK["r"],o.UP["r"]
print("old stand",path([S,B,U])); print("old walk",path([W,B,U])); print("behind",path([W,o.BEHIND["r"],B,U]))
best=[]
for p1,e1,w1 in itertools.product((1.0,1.2,1.5,1.8),(1.15,.9,.5),(0,-.8,-1.45)):
  for p2 in (1.05,1.3,1.6,1.9):
    A=np.array((p1,-.35,0,e1,0,w1,0)); C=np.array((p2,-.35,0,-1.0,0,-1.45,0))
    r=[path([X,A,C,U]) for X in (S,W)]; best.append((max(x[0] for x in r),max(x[2] for x in r),p1,e1,w1,p2))
best.sort(); print(*[np.round(b,3) for b in best[:8]],sep="\n")
print("p2 trade"); 
for p2 in (1.4,1.5,1.6,1.7,1.9): print(p2,[np.round(path([X,(1.2,-.35,0,.5,0,-1.45,0),(p2,-.35,0,-1.0,0,-1.45,0),U])[:2],3) for X in (S,W)])
