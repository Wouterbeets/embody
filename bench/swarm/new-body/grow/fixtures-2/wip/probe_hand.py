import numpy as np, mujoco
from scene import Scene
np.set_printoptions(precision=4,suppress=True,linewidth=160)
s=Scene("OpenCabinet",2); s.stand(*s.origin[:2],s.yaw,)
q=np.zeros(43); s.d.qpos[s.qa]=q; mujoco.mj_forward(s.m,s.d); m,d=s.m,s.d
for side in ("left","right"):
    w=[b for b in range(m.nbody) if side+"_wrist_yaw" in m.body(b).name or (side[0]+"_arm_wrist_yaw") in m.body(b).name]; b=w[0]; R=d.xmat[b].reshape(3,3); O=d.xpos[b]
    print(side,m.body(b).name)
    for g in range(m.ngeom):
        x=m.geom_bodyid[g]
        while x and x!=b: x=m.body_parentid[x]
        if x and m.geom_contype[g]:
            pts=[]
            if m.geom_type[g]==7:
                k=m.geom_dataid[g]; v=m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k]+m.mesh_vertnum[k]]; p=(d.geom_xpos[g]+v@d.geom_xmat[g].reshape(3,3).T-O)@R
            else:
                e=m.geom_aabb[g][3:]; c=np.array(np.meshgrid(*[[-1,1]]*3)).reshape(3,-1).T*e+m.geom_aabb[g][:3]; p=(d.geom_xpos[g]+c@d.geom_xmat[g].reshape(3,3).T-O)@R
            print("  ",m.geom(g).name[-26:],m.body(m.geom_bodyid[g]).name[-28:],"type",m.geom_type[g],p.min(0),p.max(0),"fr",m.geom_friction[g][0], "dim",m.geom_condim[g])
