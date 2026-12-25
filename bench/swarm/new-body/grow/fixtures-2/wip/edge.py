"""What a leaf really measures against what the skill takes from its handle: edge.py K..."""
from bench import *
import overhead
for L in map(int,sys.argv[1:]):
    s=Scene("OpenCabinet",L); h=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"]); ls=overhead.cabinet_leaves([f.local(k["p"]) for k in h],h[0]["hinge"]); m,d=s.m,s.d
    out=[]
    for g in range(m.ngeom):
        n=m.geom(g).name or ""; b=m.body(m.geom_bodyid[g]).name
        if "door" in n+b and m.geom_contype[g] and abs(f.local(d.geom_xpos[g])[0])<.7 and abs(f.local(d.geom_xpos[g])[1])<.12 and d.geom_xpos[g][2]>1.3 and m.geom_type[g]==6:
            R=np.abs(f.T@d.geom_xmat[g].reshape(3,3) if hasattr(f,"T") else np.stack((f.right,f.into,np.array([0,0,1.])))@d.geom_xmat[g].reshape(3,3)); e=R@m.geom_size[g]; c=f.local(d.geom_xpos[g])
            if e[0]>.1: out.append(f"x {c[0]-e[0]:.2f}..{c[0]+e[0]:.2f} front {c[1]-e[1]:.3f} z {c[2]-e[2]:.3f}")
    print(L,"thought",[(round(float(l.edge),2),l.sign,round(l.front,3),round(float(l.bottom),3)) for l in ls],"true",out,"handle z",round(float(h[0]["p"][2]),3),flush=True)
