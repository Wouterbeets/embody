import bench, overhead, arms, numpy as np
from bench import *
MX=[0];MN=[9]
_t=overhead.OpenLeaves.tick
def tk(self,st):
    r=_t(self,st); MN[0]=min(MN[0],self.a.margin); return r
overhead.OpenLeaves.tick=tk
_s=bench.Scene.step
def step(self):
    r=_s(self); MX[0]=max(MX[0],max(self.doors_open())); return r
bench.Scene.step=step
o=overhead.OpenLeaves.say
def say(self,s,w,**k):
    o(self,s,w,**k); a=self.a
    print(self.t,s,w,'minmargin',round(MN[0],3),{n:round(float(v),3) for n,v in k.items()},"peak rad",round(1.57*MX[0],3)); MX[0]=0; MN[0]=9
    for x in "lr":
        if a.goal[x]:
            i=arms.ARM[x]; g,R,t=a.goal[x]
            c,Rc=a.where(x,overhead.INDEX,"cmd"); m=a.where(x,overhead.INDEX)[0]
            print("  ",x,"goal",self.f.local(g),"fk",self.f.local(c+a.shift[x]),"meas",self.f.local(m),"rot",arms.rot_log(R@Rc.T).round(2),"q",a.q[i],"room",np.minimum(a.q[i]-a.lo[i],a.hi[i]-a.q[i]).round(2))
overhead.OpenLeaves.say=say
bench.TMAX=int(sys.argv[2])
for v in sys.argv[3:]: setattr(bench if v[:5] in ("CLEAR","NEAR=","OFF=0","OFF=-","OFF=.","ONLY=","ERR=.","SEED=") else overhead.Steady if v.split('=')[0]=='SHIFT_T' else overhead.OpenLeaves,v.split("=")[0],float(v.split("=")[1]))
run_cabinet(int(sys.argv[1]))
