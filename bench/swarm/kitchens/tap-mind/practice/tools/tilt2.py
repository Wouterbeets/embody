"""tilt.py RUN BODY facing Px Py Pz L < 'label t u_ball v_ball u_top v_top' (absolute px): away tilt (rad, + = away from us) of a pin of length L from the pivot P that best explains top-minus-ball, camera shift removed"""
import sys,json
import numpy as np
run,body,f=sys.argv[1:4];P=np.array([float(v) for v in sys.argv[4:7]]);L=float(sys.argv[7])
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from vision import Camera; from robot_core import Kin
R=[l.split() for l in sys.stdin if l.strip()]; T={float(r[1]) for r in R}; C={}
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    for t in T:
        if t not in C and abs(s["t"]-t)<.006: C[t]=Camera(Kin(s["motors"]["q"],s["body"]["pelvis_quat"],s["body"]["pelvis_pos"]))
into=np.array([1.,0,0]) if f=='x' else np.array([0,1.,0]); side=np.array([0,-1.,0]) if f=='x' else np.array([1.,0,0]); up=np.array([0,0,1.])
G={}
for r in R: G.setdefault(r[0],[]).append([float(v) for v in r[1:]])
for g,rows in G.items():
    best=[]
    for a in np.arange(-1.6,1.9,.05):
        for b in np.arange(-.3,.31,.1):
            e=0
            for t,ub,vb,ut,vt in rows:
                c=C[t]; q=P+L*(np.cos(a)*np.cos(b)*up+np.sin(a)*into+np.cos(a)*np.sin(b)*side); x=c.project(q); y=c.project(P-np.array([0,0,.008]))
                e+=((x[0]-y[0])-(ut-ub))**2+((x[1]-y[1])-(vt-vb))**2
            best.append(((e/len(rows))**.5,round(float(a),2),round(float(b),2)))
    for lo,hi in ((-1.6,.2),(.2,1.9)):
        z=min(x for x in best if lo<=x[1]<hi); print("   ",g,"branch away %.2f right %.2f rms %.2f"%(z[1],z[2],z[0]))
    best.sort(); ok=[x[1] for x in best if x[0]<best[0][0]+.4]
    print(g,len(rows),"best away %.2f right %.2f rms %.2f px"%(best[0][1],best[0][2],best[0][0]),"range",min(ok),max(ok))
