import sys
A,B,E=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); sys.argv=["floor.py"]+sys.argv[4:]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill)
while s.tick<B:
    s.command(b.tick(st)); st=s.step()
    if s.tick>=A and s.tick%E==0 and b.mode=="act":
        a=b.arms; F=b.run.f; z=F.local(a.meas.p)
        fe=[F.local(st["body"][k]).round(2)[:2] for k in("l_foot","r_foot")]
        m=a.meas; Y=a.Yaw[:2,:2]; print(s.tick,b.run.t,"com",(Y.T@(m.com[:2]-a.sole[:2])).round(3),"lean",a.lean_now[0].round(3),"com_i",a.com_i.round(3),"m",round(a.margin,3),"tip",a.tipping,"pitch",round(math.degrees(math.asin(-m.R[0][2,0])),1),"knee",a.q_meas[[3,9]].round(2),"ank",a.q_meas[[4,10]].round(2),"fn",np.round(st["body"]["foot_fn"]),"push",(a.push["l"]+a.push["r"]).round(1),"dr",np.round(s.doors_open(),2),{(p[-14:],q[-14:]):round(v) for (p,q),v in s.touching().items() if "thumb" not in q})
print(fe, [str(x) for x in b.run.log])
