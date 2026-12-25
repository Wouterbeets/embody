"""stop at the first invalid tick and tell why"""
import sys
K,S=sys.argv[1],sys.argv[2]; sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); hist=[]
while s.tick<30000:
    c=b.tick(st); s.command(c); q0=s.d.qpos.copy(); st=s.step()
    if b.mode=="act":
        t={p+">"+q[-24:]:round(v) for (p,q),v in s.touching().items() if v>60}; hist.append((b.run.t,round(float(np.abs(s.d.qvel).max()),1),t))
    if s.bad and b.mode=="act":
        a=b.arms; F=b.run.f; print("K"+K,"mode",b.mode,b.run.t if b.run else "", "log",b.run.log[-1] if b.run and b.run.log else ""); print(*hist[-40::8],sep="\n   ")
        w=np.array(s.d.warning.number); print("warnings",w, "acc",np.isfinite(s.d.qacc).all(),"qmax",np.abs(s.d.qpos[s.qa]).max(),"elbows",[F.local(a.meas.O[arms.ARM[x][3]]).round(2) for x in "lr"],"q r",a.q[22:29].round(2),"meas",a.q_meas[22:29].round(2),"q l",a.q[15:22].round(2),"meas",a.q_meas[15:22].round(2),"imax",np.argmax(np.abs(s.d.qpos[s.qa])))
        break
