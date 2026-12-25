exec(open("dbg5.py").read().split("run_cabinet(L)")[0].replace("and self.t%50==0","and False"))
_s=bench.Scene.step
def step(self):
    r=_s(self)
    if a0<self.tick<a1 and self.tick%50==0:
        w=np.zeros(6); f=FR[0]
        print(self.tick,np.round(self.doors_open(),3))
        for c in range(self.d.ncon):
            C=self.d.contact[c]; a,b=C.geom
            if self.robot[a]!=self.robot[b]:
                n=lambda g: self.m.geom(g).name or self.m.body(self.m.geom_bodyid[g]).name
                if "floor" in n(a)+n(b): continue
                mujoco.mj_contactForce(self.m,self.d,c,w); fr=C.frame.reshape(3,3); B=np.stack([f.right,f.into,[0,0,1]])
                print("    ",n(a)[-30:],"|",n(b)[-30:],"at",f.local(C.pos),"force",(B@(fr.T@w[:3])).round(1))
    return r
bench.Scene.step=step
FR=[]
i0=overhead.OpenLeaves.__init__
def ini2(self,a,f,l): FR.append(f); i0(self,a,f,l)
overhead.OpenLeaves.__init__=ini2
run_cabinet(L)
