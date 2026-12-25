import sys; sys.argv=[sys.argv[0],"/home/user/sim/learn/T/now/try"]
from ik import *
def pull(yaw,L=.03,pin=(.003,-.007),back=0.0):
    d=(-math.sin(yaw),math.cos(yaw)); n=(math.cos(yaw),math.sin(yaw)); c=[pin[i]+(.013+back)*n[i] for i in(0,1)]
    return [c[i]+L*d[i] for i in (0,1)]
res=[]
for yaw in(.8,1.0,1.2):
  c=pull(yaw)
  pts=[(c[0],c[1]+.012,.09),(c[0],c[1]+.012,.012),(c[0],c[1]-.07,.005)]
  for r in(-1.57,-1.2,-.8,-.4):
    for x in (.05,.12,.2,.28):
      for y in(-.62,-.68,-.74):
        for wr in (.16,.06):
          e=[test(p,(yaw,0,r),pel=(x,y,-.225),w=(1,1,1,wr,.1,wr)) for p in pts]
          res.append((max(a[0]*10+a[1]*.1 for a in e),yaw,r,x,y,wr,[(round(a[0],3),round(a[1],2)) for a in e],[round(v,3) for v in c]))
res.sort(key=lambda a:a[0]+ (1.2-a[1])*.0)
for yaw in(.8,1.0,1.2):
    print(*[a for a in res if a[1]==yaw][:8],sep="\n")
