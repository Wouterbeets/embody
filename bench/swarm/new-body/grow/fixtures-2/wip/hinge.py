import numpy as np, mujoco, sys
from scene import Scene
for task,L in (("OpenCabinet",2),("OpenCabinet",1),("OpenCabinet",14),("OpenMicrowave",1),("OpenMicrowave",13)):
    s=Scene(task,L); m,d=s.m,s.d; j=s.doors[0]; a,v=m.jnt_qposadr[j],m.jnt_dofadr[j]; sg=-1 if m.jnt_range[j][0]<0 else 1
    for tq in (0.3,0.6,1,2,4):
        s.floor(); out=[]
        for k in range(1500):
            d.qfrc_applied[v]=sg*tq; mujoco.mj_step(m,d)
            if k%150==149: out.append(round(float(abs(d.qpos[a])),2))
        print(task,L,tq,out)
    d.qfrc_applied[:]=0; s.floor(); d.qpos[a]=sg*.1; mujoco.mj_forward(m,d); print("  at .1 rad passive",d.qfrc_passive[v],"constraint",d.qfrc_constraint[v],"bias",d.qfrc_bias[v], "stiff",m.jnt_stiffness[j],"springref",m.qpos_spring[a], "damp",m.dof_damping[v])
    for c in range(d.ncon):
        g=d.contact.geom[c]
        for x in g:
            b=m.geom_bodyid[x]
            while b and b!=m.jnt_bodyid[j]: b=m.body_parentid[b]
            if b: print("   contact",m.geom(g[0]).name,m.geom(g[1]).name,d.contact.dist[c])
