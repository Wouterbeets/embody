import bench, overhead, arms, math, numpy as np
from bench import *
SC=None
_i=bench.Scene.__init__
def ini(self,*a):
    global SC; _i(self,*a); SC=self
bench.Scene.__init__=ini
a0,a1,L=int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[1])
o=overhead.OpenLeaves.tick
def tick(self,st):
    r=o(self,st); a=self.a
    if a0<self.t<a1 and self.t%50==0:
        l=self.leaves[0]; D=SC.doors_open(); k=0 if l.sign<0 or len(D)==1 else 1
        out=[]
        for x in "lr":
            t=self.tip(x); rr=l.width-abs(t[0]-l.edge); th=D[k]*1.57
            out.append((t.round(3), "behind front %.3f"%((t[1]-(l.front-rr*math.sin(th)))/math.cos(th)), "z %.3f"%(t[2]-l.bottom), "F",a.force[x].round(1)))
        print(self.t,round(D[k],3),out,"lean",a.lean_now[0].round(3),"m",round(a.margin,3),{(p[-14:], q[-16:]): round(v) for (p, q), v in SC.touching().items()})
    return r
overhead.OpenLeaves.tick=tick
bench.TMAX=a1+400
for v in sys.argv[4:]: setattr(bench if v[:5] in ("CLEAR","NEAR=","OFF=0","OFF=-","OFF=.","ONLY=","ERR=.","SEED=") else overhead.Steady if v.split('=')[0]=='SHIFT_T' else overhead.OpenLeaves,v.split("=")[0],float(v.split("=")[1]))
run_cabinet(L)
