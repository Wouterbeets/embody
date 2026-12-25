"""lines 'name t x y' in tile pixels of zoom.py (scale 8, centre 160) -> 'name t u v'. args X Y Z RUN BODY"""
import sys,json
P=[float(v) for v in sys.argv[1:4]]; run,body=sys.argv[4:6]; sc=int(sys.argv[6]) if len(sys.argv)>6 else 8; mid=int(sys.argv[7]) if len(sys.argv)>7 else 160
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from vision import Camera; from robot_core import Kin
L=[l.split() for l in sys.stdin if l.strip()]; T={float(l[1]) for l in L}; C={}
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    for t in T:
        if abs(s["t"]-t)<.006: b=s["body"]; C[t]=[round(v) for v in Camera(Kin(s["motors"]["q"],b["pelvis_quat"],b["pelvis_pos"])).project(P)[:2]]
for n,t,x,y in L: c=C[float(t)]; print(n,t,c[0]+(float(x)-mid)/sc,c[1]+(float(y)-mid)/sc)
