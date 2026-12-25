"""shaft.py RUN BODY fx fy fz side t...: index finger line and hand axes in the anchor frame (facing +y)"""
import sys,json
run,body=sys.argv[1:3]; f=[float(v) for v in sys.argv[3:6]]; side=sys.argv[6]; T=[float(v) for v in sys.argv[7:]]
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from manip import *
s8=SIGN[side]
for l in open(run+"/state/events.jsonl"):
    s=json.loads(l)["payload"]
    if not isinstance(s,dict) or "state" not in s: continue
    s=s["state"]
    if not any(abs(s["t"]-t)<.001 for t in T): continue
    k=world_kin(s); L=LINK[side]; R=k.rot(L)
    P=lambda x,y,z:[round(a-b,3) for a,b in zip(k.point(L,(x,y*s8,z)),f)]
    d=[R[i][0] for i in range(3)]; print(s["t"],"index at 0,2,4,6,8 cm from tip",*[P(.205-c,.005,.0285) for c in(0,.02,.04,.06,.08)],"yaw %.2f pitch %.2f"%(math.atan2(-d[0],d[1]),math.asin(-d[2])),"fingers",[round(v,2) for v in s["motors"]["q"][29:36] if side=='l'] or [round(v,2) for v in s["motors"]["q"][36:43]])
