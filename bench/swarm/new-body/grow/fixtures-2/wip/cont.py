"""contacts and margin through the raising phase: from the bench stance"""
import sys
from bench import *
o=overhead.OpenLeaves.tick
def tick(self,st):
    r=o(self,st)
    if self.t%100==0 and self.t<2600: 
        a=self.a; print(self.t,"m",round(a.margin,3),"pel",self.f.local(a.meas.p).round(2),"h",self.f.local(a.where("l","tip")[0]).round(2),self.f.local(a.where("r","tip")[0]).round(2),"lag",np.abs(a.q[15:29]-a.q_meas[15:29]).max().round(2),"legq",np.abs(a.q[:12]-a.q_meas[:12]).max().round(2),{(p[-18:],q[-22:]):round(v) for (p,q),v in SC.touching().items() if "thumb" not in q})
    return r
overhead.OpenLeaves.tick=tick
i0=bench.Scene.__init__ if 0 else None
import scene
_i=scene.Scene.__init__
def ini(self,*a):
    global SC; _i(self,*a); SC=self
scene.Scene.__init__=ini
if __name__=="__main__":
    import bench; bench.TMAX=2700; run_cabinet(int(sys.argv[1]))
