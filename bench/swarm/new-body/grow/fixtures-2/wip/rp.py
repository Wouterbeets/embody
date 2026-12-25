"""How far forward the hand swings on joint-space ways from UP to PRE: furthest reach of any hand point, by height (m, before the pelvis)"""
import numpy as np, overhead as o, arms
a=o.Steady(); T=a.tree; S=o.UP["r"]*(1,-1,-1,1,-1,1,-1); P=o.PRE["l"]; 
def path(vs):
    q=o.UP["l"].copy(); out=[]
    for v in vs:
        v=np.array(v,float)
        while abs(v-q).max()>1e-6:
            q=q+np.clip(v-q,-.02,.02); f=np.zeros(29); f[o.ARM["l"]]=q
            s=T.solve(f,np.array((0,0,.75)),np.eye(3)); k=o.ARM["l"][-1]
            pts=[s.O[k]+s.R[k]@np.array(t) for t in (o.INDEX,o.MIDDLE,(.1,0,.03),(.1,0,-.03),(0,0,0))]+[s.O[o.ARM["l"][3]]]
            out+=[(p[2],p[0],p[1]) for p in pts]
    A=np.array(out); return [round(A[(A[:,0]>=z)&(A[:,0]<z+.08),1].max(),2) if ((A[:,0]>=z)&(A[:,0]<z+.08)).any() else None for z in np.arange(.92,1.56,.08)], round(A[:,2].max(),2)
print("z from",np.arange(.92,1.56,.08).round(2))
U=o.UP["l"]
W={"now":[P],"fold":[np.r_[P[:3],-1,P[4:]],P],"fold+wrist":[np.r_[P[:3],-1,P[4:5],-1.2,P[6]],P],"roll out":[np.r_[-.2,1.4,0,-1,0,-1.2,0],np.r_[-1.53,1.4,-.66,-1,-1.13,.24,1.17],P],
"shoulder back":[np.r_[-.2,1.06,-.66,-1,-1.13,-.9,1.17],np.r_[P[:3],-1,P[4:]],P],"wrist first":[np.r_[-.2,.6,0,-1,0,-1.5,0],np.r_[-1.2,1.06,-.66,-1,-1.13,-1.0,1.17],P]}
for n,v in W.items(): print(n,path(v))
