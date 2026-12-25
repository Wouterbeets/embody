import sys,json,math
body=sys.argv[1]; sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",)
R=robot_core.RobotModel(); from manip import *; from robot_core import Kin
ik=ArmIK(R.q_min,R.q_max)
#print({k:(round(R.q_min[k],2),round(R.q_max[k],2)) for k in JOINTS['r']})
def test(p,o,pel=(-.02,-.75,-.225),w=(1,1,1,.16,.16,.16),waist=.8,bow=0.0,side='r',tool='index',start='high'):
    # pelvis upright facing +y: pelvis x forward = fixture +y
    P=rot(2,math.pi/2); q=[0.0]*43
    for j,v in zip(ARM[side],side_pose(start,side)): q[j]=v
    g=tapp(P,[p[i]-pel[i] for i in range(3)]); Rg=mul(transpose(P),hand_rot(*o))
    ik.lo[side][0],ik.hi[side][0]=-.9,.9
    q,pe,re=ik.reach(q,side,g,Rg,w,tool_offset(tool,side),rest_of(side),300,waist)
    k=Kin(q); pt=lambda l,t:[round(a+b,3) for a,b in zip(app(P,k.point(l,t)),pel)]
    return pe,re,[round(q[j],2) for j in JOINTS[side]],pt(LINK[side],(0,0,0)),pt(LINK[side],(.1,0,0)),k
if __name__=="__main__":
  for x in(-.02,.1,-.12):
   for yaw in (0.4,.8,1.2,1.5):
    for r in (0,-.8):
     for p in ((-.012,-.06,.01),(-.012,.02,.01)):
      a=test(p,(yaw,0,r),pel=(x,-.72,-.225)); print("pelx",x,"yaw",yaw,"roll",r,p,"err %.3f %.2f"%a[:2],a[2],a[3])
