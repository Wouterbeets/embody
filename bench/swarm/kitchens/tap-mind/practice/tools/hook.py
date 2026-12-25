"""hook.py RUN BODY t0 t1 every: bent right index: middle joint, tip in WORLD, base joint line, motor torques"""
import sys,json
run,body=sys.argv[1:3]; a,b,n=float(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5])
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from manip import *
c=0
for l in open(run+"/state/events.jsonl"):
    s=json.loads(l)["payload"]
    if not isinstance(s,dict) or "state" not in s: continue
    s=s["state"]
    if not a<=s["t"]<=b: continue
    c+=1
    if c%n: continue
    k=world_kin(s); L=LINK['r']; q=s["motors"]["q"][36:43]
    P=lambda x,y,z:[round(v,3) for v in k.point(L,(x,y,z))]
    g=-(q[5]+q[6])
    print(round(s["t"],2),"base",P(.12,.005,-.0285*-1),"mid",P(.165,.005,.0285),"tip",P(.165+.05*math.cos(g),.005+.05*math.sin(g),.0285),"alt",P(.165+.05*math.cos(g),.005-.05*math.sin(g),.0285),"g",round(-g,2))
