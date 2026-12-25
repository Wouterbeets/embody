import sys
A,B,E=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); sys.argv=["floor.py"]+sys.argv[4:]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill)
while s.tick<B:
    s.command(b.tick(st)); st=s.step()
    if s.tick>=A and s.tick%E==0 and b.mode=="act":
        a=b.arms; F=b.run.f; z=F.local(a.meas.p)
        fe=[F.local(st["body"][k]).round(2)[:2] for k in("l_foot","r_foot")]
        print(s.tick,b.run.t,"L",F.local(a.where("l",overhead.INDEX)[0]).round(2),"R",F.local(a.where("r",overhead.INDEX)[0]).round(2),"goalR",None if a.goal["r"] is None else F.local(a.goal["r"][0]).round(2),"sh",a.shift["r"].round(3),np.round(s.doors_open(),2),{(p[-18:],q[-20:]):round(v) for (p,q),v in s.touching().items() if "left_hand" not in p+q})
print(fe, [str(x) for x in b.run.log])
