import bench, overhead, numpy as np, mujoco
from bench import *
S={}
_s=bench.Scene.step
def step(self):
    r=_s(self)
    if self.tick in (3000,3400,3800,4500):
        w=np.zeros(6)
        for c in range(self.d.ncon):
            C=self.d.contact[c]; a,b=C.geom
            if self.robot[a]!=self.robot[b] and "door" in self.m.geom(a).name+self.m.geom(b).name:
                mujoco.mj_contactForce(self.m,self.d,c,w); fr=C.frame.reshape(3,3); B=np.stack([self.right,self.into,[0,0,1]])
                print(self.tick,self.m.geom(a).name[-20:],self.m.geom(b).name[-20:],"n",B@fr[0],"f",w[:3].round(1),"mu",C.friction[:2],"dim",C.dim,"dist",C.dist*1000, "world f",(B@(fr.T@w[:3])).round(1),"solimp",C.solimp, C.solref)
    return r
bench.Scene.step=step
run_cabinet(2,verbose=False)
