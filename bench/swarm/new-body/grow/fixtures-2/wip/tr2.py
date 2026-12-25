import sys, feetcmp
A,B,E=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); sys.argv=["floor.py"]+sys.argv[4:]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill)
while s.tick<B:
    s.command(b.tick(st)); st=s.step()
    if s.tick>=A and s.tick%E==0 and b.mode=="act":
        a=b.arms; F=b.run.f; z=F.local(a.meas.p)
        fe=[F.local(st["body"][k]).round(2)[:2] for k in("l_foot","r_foot")]
        print(s.tick,"m",round(a.margin,3),"pel",z.round(3),"cmdpel",F.local(a.p).round(3),"lean",round(a.lean_now[0],3),"lag leg",np.abs(a.q[:12]-a.q_meas[:12]).max().round(2),"L",F.local(a.where("l",overhead.INDEX)[0]).round(3),"R",F.local(a.where("r",overhead.INDEX)[0]).round(3),"push",a.push["l"][2]+a.push["r"][2],"knee",a.q[[3,9]].round(2),{(p[-18:],q[-20:]):round(v) for (p,q),v in s.touching().items() if "thumb" not in q})
print(fe, [str(x) for x in b.run.log])
