import sys, overhead, numpy as np
o=overhead.OpenLeaves.tick
def tick(self,st):
    r=o(self,st); a=self.a
    if self.t in(300,1500,3000,4000,4500):
        F=self.f
        print(self.t,"pelz",a.p[2].round(3),"footz",[x[0][2].round(3) for x in a.feet],"feet",[F.local(x[0]).round(3)[:2].tolist() for x in a.feet],"yaw",[round(float(np.degrees(np.arctan2(x[1][1,0],x[1][0,0])-np.arctan2(a.Yaw[1,0],a.Yaw[0,0]))),1) for x in a.feet],"knee",a.q[[3,9]].round(2),"lean",a.lean_now[0].round(3),"com_i",a.com_i.round(3),"h",a.height.__round__(3))
    return r
overhead.OpenLeaves.tick=tick
