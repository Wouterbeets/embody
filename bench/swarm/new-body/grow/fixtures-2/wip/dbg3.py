import bench, overhead, numpy as np
from bench import *
SC=None
_i=bench.Scene.__init__
def ini(self,*a):
    global SC; _i(self,*a); SC=self
bench.Scene.__init__=ini
o=overhead.OpenLeaves.tick
def tick(self,st):
    r=o(self,st); a=self.a
    S="l"
    if self.t%100==0 and self.t>1800 and self.t<6500 and self.t>3500 and a.goal[S] is not None:
        g=self.f.local(a.goal[S][0]); m=self.f.local(a.where(S,overhead.INDEX)[0]); c=self.f.local(a.where(S,overhead.INDEX,"cmd")[0])
        ids=arms.ARM[S]; ids=np.r_[12:15,ids]
        J=a.tree.jac(a.meas,ids,a.where(S,overhead.INDEX)[0])[:3]
        F=np.linalg.pinv(J[:,3:].T)@(arms.KP[ids[3:]]*(a.q[ids[3:]]-a.q_meas[ids[3:]]))
        print(self.t,S,st and np.round(SC.doors_open(),2),"goal",g,"cmd",c,"meas",m,"springF into",round(F@self.f.into,1),"up",F[2].round(1),"push",a.push[S].round(1),"est",a.force[S].round(1),a.margin.round(3),"lean",a.lean_now[0].round(3))
    return r
overhead.OpenLeaves.tick=tick
import sys; bench.TMAX=20000; run_cabinet(int(sys.argv[1]))
