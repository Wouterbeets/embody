import sys
E=150; CAP=int(sys.argv.pop(1)); sys.argv=["floor.py"]+sys.argv[1:]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill)
while s.tick<CAP and b.mode!="act":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="walk" and s.tick%E==0:
        g=b.go; bo=st["body"]; fl,fr=np.array(bo["l_foot"]),np.array(bo["r_foot"]); a=g.goal[2]; u=np.array((math.cos(a),math.sin(a)))
        print(s.tick,g.n,"err",np.round(g.err,3),"near",g.near,"v",np.round(bo["pelvis_vel"][:2],2),"stagger",round(float((fl-fr)[:2]@u),3),{(p[-18:],q[-22:]):round(v) for (p,q),v in s.touching().items() if "thumb" not in q})
