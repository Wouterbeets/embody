"""ref.py RUN BODY t0 t1 every: straight tip by commanded joints vs actual, right arm joints cmd/actual + waist"""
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
    q=s['motors']['q']; c=s['applied']['q']; m=list(q)
    J=[*WAIST,*ARM['r']]
    for j in J: m[j]=c[j]
    o=tool_offset('index','r')
    f=lambda x:[round(float(v),3) for v in Kin(x,s['body']['pelvis_quat'],s['body']['pelvis_pos']).point(LINK['r'],o)]
    print("%.2f"%s['t'],'act',f(q),'cmd',f(m),'| cmd',[round(c[j],2) for j in J],'d',[round(q[j]-c[j],2) for j in J])
