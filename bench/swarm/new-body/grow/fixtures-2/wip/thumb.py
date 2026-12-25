import numpy as np, mujoco
from scene import Scene
np.set_printoptions(precision=3,suppress=True,linewidth=160)
s=Scene("OpenCabinet",2); m,d=s.m,s.d
print("finger limits",list(zip(s.qlo[36:43].round(2),s.qhi[36:43].round(2))))
b=[b for b in range(m.nbody) if "right_wrist_yaw" in m.body(b).name][0]; gs=[m.geom(f"gripper0_right_g{k}_col").id for k in (0,1,2)]
for t1 in (-1,-.5,0,.7):
    for t2 in (-1.7,0,1.7):
        q=np.zeros(43); q[37],q[38]=t1,t2; d.qpos[s.qa]=np.clip(q,s.qlo,s.qhi); mujoco.mj_forward(m,d); R=d.xmat[b].reshape(3,3)
        g=gs[2]; k=m.geom_dataid[g]; v=m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k]+m.mesh_vertnum[k]]; p=(d.geom_xpos[g]+v@d.geom_xmat[g].reshape(3,3).T-d.xpos[b])@R
        print(t1,t2,p.min(0),p.max(0))
