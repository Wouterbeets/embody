import bench, overhead, numpy as np
from bench import *
o=overhead.OpenLeaves.tick
def t(self,st):
    c=o(self,st); a=self.a
    if self.t%250==0 and a.goal["r"] is not None:
        f=self.f; print(self.t*.002,"goal",f.local(a.goal["r"][0]+0),"cmd",f.local(a.where("r",overhead.INDEX,"cmd")[0]),"meas",f.local(a.where("r",overhead.INDEX)[0]),"pel cmd",f.local(a.cmd.p),"meas",f.local(a.meas.p),"q err",(a.q-a.q_meas[:29])[12:29].round(2), "lift",self.lift["r"])
    return c
overhead.OpenLeaves.tick=t
run_cabinet(2)
