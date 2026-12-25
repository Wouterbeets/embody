"""way.py RUN BODY t0 t1 every: pelvis, waist q, elbow, wrist, palm, knuckle, extra trunk torque, foot force"""
import json,sys
run,body,t0,t1,ev=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5])
sys.path.insert(0,body+'/champion'); import robot_core; robot_core.SPEC_PATHS=(body+'/spec.json',); robot_core.RobotModel()
from manip import *
n=0
for l in open(run+'/state/events.jsonl'):
    if '"motors"' not in l: continue
    s=json.loads(l)['payload'].get('state')
    if not s or s['t']<t0: continue
    if s['t']>t1: break
    n+=1
    if n%ev: continue
    q=s['motors']['q'];K=Kin(q,s['body']['pelvis_quat'],s['body']['pelvis_pos']);a=s['applied']
    r=lambda j,p=(0,0,0): tuple(round(float(v),2) for v in K.point(j,p)); f=lambda v:[round(float(x),2) for x in v]
    print("%.2f"%s['t'],'pel',r(0),'waist',f(q[j] for j in WAIST),'dtauW',f(s['motors']['tau'][j]-g for j,g in zip(WAIST,K.gravity(WAIST))),'dtauA',f(s['motors']['tau'][j]-g for j,g in zip(ARM['r'],K.gravity(ARM['r']))),'chest',r(15,(.1,-.1,.15)),'el',r(25),'wr',r(LINK['r']),'palm',r(LINK['r'],(.1,0,0)),'fn',[round(x) for x in s['body']['foot_fn']])
