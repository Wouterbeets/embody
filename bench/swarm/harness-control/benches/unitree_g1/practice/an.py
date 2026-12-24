import sys; exec(open('dry.py').read().split("echo")[0].rsplit("import json; json.dump",1)[0])
import numpy as np
def rel(q0,q1):
    w,x,y,z=q0[0],-q0[1],-q0[2],-q0[3];W,X,Y,Z=q1
    v=np.array((w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W)); return 2*v*np.sign(w*W-x*X-y*Y-z*Z)
for j,(f,sd) in P.S["map"].items():
    k=P.S["rec"][j]; a,b=k["s0"],k["s1"]; q=b["motors"]["q"][j]-a["motors"]["q"][j]
    M={"L":dict(knee=11,foot=0,elb=8,hand=5),"R":dict(knee=10,foot=13,elb=3,hand=6)}.get(sd,{})
    D={n:(np.array(b["body"]["cam_p"][i])-np.array(a["body"]["cam_p"][i])).round(3).tolist() for n,i in M.items()}
    D={n:D[n] for n in (("elb","hand") if f[:3] in("sho","elb","wri") else ("knee","foot")) if n in D}
    A,B=a["body"]["imu"],b["body"]["imu"]
    t=(rel(B["pelvis_q"],B["torso_q"])-rel(A["pelvis_q"],A["torso_q"])).round(3).tolist() if f[:3]=="wai" else ""
    print(j,f,sd,"e",np.round(k["e"],3).tolist(),"u",round(k["u"],2),"dq%.2f"%q,D,t)
print({k:v for k,v in L.score.items()})
