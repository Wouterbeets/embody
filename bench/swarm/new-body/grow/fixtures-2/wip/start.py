from bench import *
import overhead
for L in map(int,sys.argv[1:]):
    s=Scene("OpenCabinet",L); h=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"]); st=s.state()
    al=[]
    m,d=s.m,s.d
    P={}
    for g in range(m.ngeom):
        n=m.geom(g).name or ""
        if "handle" in n and d.geom_xpos[g][2]>1.3:
            q=f.local(d.geom_xpos[g])
            if abs(q[1])<.15 and abs(q[0])<1.2: P.setdefault(n.rsplit("_",1)[0],[]).append(q[0])
    hs=[round(float(f.local(k["p"])[0]),2) for k in h]
    b=f.local(np.array(st["body"]["pelvis_pos"]))
    print(L,"handles",hs,"hinge",h[0]["hinge"] if len(h)==1 else "-","robot x",b[:2].round(2),"all",sorted({round(float(np.mean(v)),2) for v in P.values()}),"task",{k:v for k,v in st.get("task",{}).items()},flush=True)
