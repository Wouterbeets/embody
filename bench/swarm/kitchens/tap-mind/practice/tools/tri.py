"""tri.py RUN BODY < lines 'name t u v' : least-squares 3D point per name with leave-one-out spread"""
import sys,json
import numpy as np
run,body=sys.argv[1:3]; sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from vision import Camera; from robot_core import Kin
R={}
for l in sys.stdin:
    if l.strip(): n,t,u,v=l.split(); R.setdefault(n,[]).append((float(t),float(u),float(v)))
T={t for r in R.values() for t,_,_ in r}; C={}
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    for t in T:
        if abs(s["t"]-t)<.006: b=s["body"]; C[t]=Camera(Kin(s["motors"]["q"],b["pelvis_quat"],b["pelvis_pos"]))
def solve(o):
    A=np.zeros((3,3));q=np.zeros(3)
    for t,u,v in o:
        d,_=C[t].ray(u,v); d=np.array(d); M=np.eye(3)-np.outer(d,d); A+=M; q+=M@np.array(C[t].C)
    return np.linalg.solve(A,q)
for n,o in R.items():
    p=solve(o); L=[solve(o[:i]+o[i+1:]) for i in range(len(o))]
    print(n,p.round(3),"+-",(np.std(L,0)*len(o)**.5).round(3),"resid px",[tuple(round(a-b,1) for a,b in zip(C[t].project(p)[:2],(u,v))) for t,u,v in o])
