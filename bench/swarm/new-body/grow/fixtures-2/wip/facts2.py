from bench import *
import overhead
for L in (13,14,15,16,17,19,20,21,22,23):
    s=Scene("OpenCabinet",L); h=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"])
    ls=overhead.cabinet_leaves([f.local(k["p"]) for k in h],h[0]["hinge"]); q=s.d.qpos.copy(); s.d.qpos[s.bq:s.bq+2]+=50; mujoco.mj_forward(s.m,s.d); cf=counter_front(s,f,0)
    g=np.zeros(1,np.int32); kn=[]
    for zz in (.1,.3,.45,.6,.75,.88):
        v=[]
        for dx in np.arange(-.3,.31,.05):
            t=mujoco.mj_ray(s.m,s.d,f.world((ls[0].edge+dx,-.9,zz)),f.into,np.array([1,0,0,0,0,0],np.uint8),1,-1,g); v.append(-.9+t if t>=0 else 9)
        kn.append(min(v))
    print(L,"bottom",[round(float(l.bottom),3) for l in ls],"front",round(ls[0].front,3),"width",[round(l.width,2) for l in ls],"cf",round(cf,3),"stance y",round(min(cf-.17,ls[0].front-.42),3),"front by height .1-.88",np.round(kn,2))
