import sys, numpy as np, mujoco, glob, os
from scene import Scene
np.set_printoptions(precision=3, suppress=True, linewidth=220)
task=sys.argv[1]
for L in map(int,sys.argv[2:]):
    s=Scene(task,L); m,d=s.m,s.d
    # push robot far away
    d.qpos[s.bq:s.bq+2]+=[50,50]; mujoco.mj_forward(m,d)
    for j in s.doors:
        b=m.jnt_bodyid[j]; anchor=s.local(d.xanchor[j]); sgn=1 if m.jnt_range[j][0]<0 else -1   # hinge left -> free edge to the right
        # door slab: largest geom of the body
        lo=hi=None
        for g in range(m.ngeom):
            x=m.geom_bodyid[g]
            while x and x!=b: x=m.body_parentid[x]
            if x and m.geom_contype[g] and "handle" not in m.geom(g).name:
                h=m.geom_aabb[g]; R=d.geom_xmat[g].reshape(3,3); c=s.local(d.geom_xpos[g]+R@h[:3]); B=np.stack([s.right,s.into,[0,0,1.]]); e=np.abs(B@R)@h[3:]
                lo=c-e if lo is None else np.minimum(lo,c-e); hi=c+e if hi is None else np.maximum(hi,c+e)
        edge=hi[0] if sgn>0 else lo[0]
        print(L,s.i["kind"][:7],m.joint(j).name[-16:],"hinge x",round(anchor[0],3),"edge",round(edge,3),"front",round(lo[1],3),"bottom",round(lo[2],3),"radius",round(abs(edge-anchor[0]),3),"yaw",round(s.yaw,2))
        gid=np.zeros(1,np.int32)
        for r in (0.05,0.12):
            row=[]
            for y in (-0.10,-0.02,0.01,0.03,0.05,0.09):
                p=s.world((edge-sgn*r, lo[1]+y, lo[2]-0.003)); t=mujoco.mj_ray(m,d,p,np.array([0,0,-1.]),np.array([1,0,0,0,0,0],np.uint8),1,-1,gid)
                nm=lambda k: m.geom(k).name if k>=0 else '-'
                n=nm(gid[0])[-22:]
                p=s.world((edge-sgn*r, lo[1]+y, lo[2]-0.05)); t2=mujoco.mj_ray(m,d,p,np.array([0,0,1.]),np.array([1,0,0,0,0,0],np.uint8),1,-1,gid)
                row.append(f"{y:+.2f}: down {t:.2f} {n} up {t2-0.05:.3f} {nm(gid[0])[-14:]}")
            print("   ",r," | ".join(row))
