"""where.py RUN BODY side t1 t2 ... : which contact point explains the arm's torques? Tries points along hand, wrist, forearm, elbow (own frame of each link); prints force in WORLD and the unexplained torque.
With DYAW: subtracts the waist? no - arm joints only."""
import sys,json,math
import numpy as np
run,body,side=sys.argv[1:4]; T=[float(v) for v in sys.argv[4:]]
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from manip import *
import robot_core as rc
buf={t:[] for t in T}
for l in open(run+"/state/events.jsonl"):
    s=json.loads(l)["payload"]
    if not isinstance(s,dict) or "state" not in s: continue
    s=s["state"]
    for t in T:
        if t-.05<=s["t"]<=t: buf[t].append(s)
        if abs(s["t"]-t)<.0009:
            k=world_kin(s); ids=ARM[side]; g=np.array(k.gravity(ids)); tau=np.mean([[x["motors"]["tau"][j] for j in ids] for x in buf[t]],0); r=g-tau
            print("t",t,"arm residual torque",r.round(1),"q",[round(s["motors"]["q"][j],2) for j in ids])
            L=LINK[side]; out=[]
            for name,p in [("tip",(.205,.005*SIGN[side],.0285)),("indexmid",(.16,.005*SIGN[side],.0285)),("midknuckle",(.14,.005*SIGN[side],-.0285)),("palm",(.08,0,0)),("wrist",(0,0,0)),("wrist-10",(-.10,0,0)),("wrist-20",(-.2,0,0))]:
                J=np.array(k.jac(L,ids,p)[0]); 
                n=7 if p[0]>=0 else (4 if p[0]<-.05 else 7)
                A=J.T.copy(); 
                if p[0]<-.05: A[n:]=0
                f,*_=np.linalg.lstsq(A,r,rcond=None); res=r-A@f; print("   %-10s at %s force on hand %s |f| %.0f unexplained %s = %.2f"%(name,np.round(k.point(L,p),3),f.round(1),np.linalg.norm(f),res.round(1),np.linalg.norm(res)))
