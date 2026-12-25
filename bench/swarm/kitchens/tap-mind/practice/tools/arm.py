"""arm.py RUN BODY t0 t1 every: world points of right shoulder, elbow, mid forearm, wrist, knuckle; tau of right arm"""
import sys,json
run,body,a,b,n=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5])
sys.path.insert(0,body+'/champion'); import robot_core; robot_core.SPEC_PATHS=(body+'/spec.json',); robot_core.RobotModel()
from manip import *
k=0
for l in open(run+'/state/events.jsonl'):
    if '"motors"' not in l: continue
    s=json.loads(l)['payload'].get('state')
    if not s or s['t']<a: continue
    if s['t']>b: break
    k+=1
    if k%n: continue
    K=Kin(s['motors']['q'],s['body']['pelvis_quat'],s['body']['pelvis_pos'])
    r=lambda j,p=(0,0,0): tuple(round(float(v),3) for v in K.point(j,p))
    e=r(25); w=r(LINK['r'])
    print("%.2f"%s['t'],'sh',r(22),'el',e,'wr',w,'palm',r(LINK['r'],(.1,0,0)),'Lel',r(18),'Lwr',r(LINK['l'],(.05,0,0)),'tau',[round(s['motors']['tau'][j]) for j in ARM['r']])
