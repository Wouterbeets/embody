import sys; sys.argv=[sys.argv[0],"/home/user/sim/learn/T/now/try"]
from ik import *
def T(p,o,pel,bow,tw,ti,el,w=(1,1,1,.05,.05,.1),side='r',tool='index'):
    P=mul(rot(2,math.pi/2),rot(1,bow)); q=[0.0]*43
    for j,v in zip(ARM[side],side_pose('high',side)): q[j]=v
    g=tapp(P,[p[i]-pel[i] for i in range(3)]); Rg=mul(transpose(P),hand_rot(*o))
    lo,hi=ik.lo[side],ik.hi[side]; lo[0],hi[0],hi[2],hi[6]=-tw,tw,ti,el
    q,pe,re=ik.reach(q,side,g,Rg,w,tool_offset(tool,side),rest_of(side),300,.8)
    k=Kin(q); t=k.point(LINK[side],tool_offset(tool,side)); e=[a+b for a,b in zip(app(P,t),pel)]
    return pe,re,e
if __name__=="__main__":
  for bow,py in((0,-.77),(.2,-.785),(.3,-.795)):
   for tw,ti,el in((.9,.48,1.28),(1.35,.48,1.4),(1.35,.6,1.45)):
    for yaw in(.2,.5,.8):
      o=[]
      for x in(0,.08,.16,.24):
        r=[T(p,(yaw,0,-.9),(x+.04,py,-.225),bow,tw,ti,el) for p in((.02,.08,.09),(0,.08,.012))]
        o.append((x,[round(a[2][1],3) for a in r]))
      print(bow,tw,ti,el,"yaw",yaw,"y reached at (over, behind) aiming .08:",o)
