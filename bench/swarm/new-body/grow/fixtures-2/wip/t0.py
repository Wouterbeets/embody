import time, sys, numpy as np, mujoco
from scene import Scene
import arms
t=time.time(); s=Scene("OpenCabinet",2); print("load",time.time()-t)
# does a door tip by itself?
j=s.doors[1]; a,v=s.m.jnt_qposadr[j],s.m.jnt_dofadr[j]
for q0 in (0.05,0.2,0.4,0.5,0.8,1.2):
    s.floor(); s.d.qpos[a]=q0; mujoco.mj_forward(s.m,s.d)
    out=[]
    for k in range(3): 
        for _ in range(400): mujoco.mj_step(s.m,s.d)
        out.append(round(float(s.d.qpos[a]),3))
    print(q0,out)
w=s.origin; st=s.stand(w[0],w[1],s.yaw); A=arms.Arms(); t=time.time()
for k in range(1000): s.command(A.tick(st)); st=s.step()
print("1000 ticks",time.time()-t, st["body"]["pelvis_pos"], "margin",A.margin, st["body"]["foot_fn"])
s.picture("/tmp/a.png"); print(s.touching())
