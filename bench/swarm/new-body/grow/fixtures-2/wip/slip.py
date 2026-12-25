import sys
A,B,E=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); LI=int(sys.argv[4]); sys.argv=["floor.py"]+sys.argv[5:]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill)
def truth(side,l):
    """fingertip on the true leaf: r from hinge, how far behind its front, height over its lower edge"""
    a=b.arms; w=a.where(side,overhead.INDEX)[0]; F0=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"]); L0=overhead.cabinet_leaves([F0.local(k["p"]) for k in h],h[0]["hinge"])
    L=[x for x in L0 if x.sign==l.sign][0]; i=0 if len(L0)==1 else [x.sign for x in L0].index(l.sign)
    th=s.doors_open()[i]*1.5708; p=F0.local(w); hx=L.edge+L.sign*L.width; vx=(hx-p[0])*L.sign; vy=p[1]-L.front
    return th, vx*math.cos(th)-vy*math.sin(th), vx*math.sin(th)+vy*math.cos(th), p[2]-L.bottom
while s.tick<45000 and not (b.mode=="act" and b.run.t>=B):
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act" and A<=b.run.t<B and b.run.t%E==0:
        a=b.arms; F=b.run.f; l=b.run.leaves[LI]; d=overhead.OTHER[l.side]; t=truth(d,l); m=a.meas
        g=a.goal[d]; lag=None if g is None else (F.local(g[0])-F.local(a.where(d,overhead.INDEX)[0])).round(3)
        print(b.run.t,"pel",F.local(m.p).round(3),"feet",[F.local(x[0]).round(2)[:2].tolist() for x in a.feet],"tw",round(a.twist,2),a.q[12].round(2),a.q_meas[12].round(2),"door %.2f r %.3f behind %.3f up %.3f"%t,"push",(F.local(a.push[d]+F.o)).round(1),"felt",(F.local(a.force[d]+F.o)).round(1),"lag",lag,"m",round(a.margin,3),"qlim",np.round(np.minimum(a.q_meas[arms.ARM[d]]-a.tree.lo[arms.ARM[d]],a.tree.hi[arms.ARM[d]]-a.q_meas[arms.ARM[d]]).min(),2),{(p[-14:],q[-14:]):round(v) for (p,q),v in s.touching().items() if "thumb" not in q and d=={"left":"l","righ":"r"}.get(p[-99:].replace("gripper0_","")[:4],d)})
print([str(x) for x in b.run.log][-6:])
