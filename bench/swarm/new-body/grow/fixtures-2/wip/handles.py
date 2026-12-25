from bench import *
for L in map(int,sys.argv[1:]):
    s=Scene("OpenCabinet",L); m,d=s.m,s.d; h=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"])
    b=m.jnt_bodyid[s.doors[0]]
    for g in range(m.ngeom):
        x=m.geom_bodyid[g]
        while x and x!=b: x=m.body_parentid[x]
        if x and m.geom_contype[g]:
            c=np.array(np.meshgrid(*[[-1,1]]*3)).reshape(3,-1).T*m.geom_aabb[g][3:]+m.geom_aabb[g][:3]
            P=np.array([f.local(p) for p in d.geom_xpos[g]+c@d.geom_xmat[g].reshape(3,3).T]); n=m.geom(g).name
            if "handle" in n or P[:,2].min()<1.5 and "door" in n: print(L,n[-28:],"t",m.geom_type[g],"x",P[:,0].min().round(3),P[:,0].max().round(3),"y",P[:,1].min().round(3),P[:,1].max().round(3),"z",P[:,2].min().round(3),P[:,2].max().round(3),"mu",m.geom_friction[g][0])
