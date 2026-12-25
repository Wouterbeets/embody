from bench import *
def geo(s):
    """microwave facts in a frame at the closed door's middle front: truth, benches only"""
    m,d=s.m,s.d; f=overhead.Frame(0,0,s.yaw); j=s.doors[0]; b=m.jnt_bodyid[j]; H=f.local(d.xanchor[j]); out={"hinge":H,"range":m.jnt_range[j].copy(),"ax":(d.xmat[b].reshape(3,3)@m.jnt_axis[j])}
    for g in range(m.ngeom):
        x=m.geom_bodyid[g]
        while x and x!=b: x=m.body_parentid[x]
        n=m.geom(g).name
        if (x and m.geom_contype[g]):
            c=np.array(np.meshgrid(*[[-1,1]]*3)).reshape(3,-1).T*m.geom_aabb[g][3:]+m.geom_aabb[g][:3]
            P=np.array([f.local(p) for p in d.geom_xpos[g]+c@d.geom_xmat[g].reshape(3,3).T])
            out.setdefault("geoms",[]).append((n,P.min(0),P.max(0)))
    return f,out
if __name__=="__main__":
    for L in map(int,sys.argv[1:]):
        s=Scene("OpenMicrowave",L); f,o=geo(s); print("K",L,"hinge",o["hinge"].round(3),"range",o["range"].round(2),"axis",o["ax"].round(1))
        H=o["hinge"]
        for n,a,b in o["geoms"]: print("   ",n[-26:],"x",round(a[0]-H[0],3),round(b[0]-H[0],3),"y",round(a[1]-H[1],3),round(b[1]-H[1],3),"z",a[2].round(3),b[2].round(3))
