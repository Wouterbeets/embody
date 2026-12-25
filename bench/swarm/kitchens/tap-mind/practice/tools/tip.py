"""tip.py RUN BODY side A B every_s [tool]: tool point and contact force in WORLD axes straight from the log (no replay): t, point, force on hand, fingers"""
import sys,json,math
run,body,side,a,b,ev=sys.argv[1:7]; a,b,ev=float(a),float(b),float(ev); tool=sys.argv[7] if len(sys.argv)>7 else 'index'
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from manip import *
F=[0,0,0]; last=-9; ids=ARM[side]; L=LINK[side]; off=tool_offset(tool,side)
for l in open(run+"/state/events.jsonl"):
    p=json.loads(l)["payload"]
    if not isinstance(p,dict) or "state" not in p: continue
    s=p["state"]
    if s["t"]<a-.3: continue
    if s["t"]>b: break
    if s["tick"]%5: continue
    k=world_kin(s); J,_=k.jac(L,ids,off); g=k.gravity(ids); r=[g[i]-s["motors"]["tau"][j] for i,j in enumerate(ids)]
    A=[[sum(x*y for x,y in zip(J[i],J[m]))+(.0008 if i==m else 0) for m in (0,1,2)] for i in (0,1,2)]
    f=solve_spd(A,[sum(x*y for x,y in zip(J[i],r)) for i in (0,1,2)]); F=[u+.3*(v-u) for u,v in zip(F,f)]
    if s["t"]>=a and s["t"]-last>=ev:
        last=s["t"]; h=s["motors"]["q"][HAND[side][0]:HAND[side][0]+7]
        print("%.2f"%s["t"],[round(v,3) for v in k.point(L,off)],"F",[round(v) for v in F],"idx",round(h[5],2),round(h[6],2),"pel",[round(v,3) for v in s["body"]["pelvis_pos"]])
