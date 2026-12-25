"""contacts and balance through one try: why.py K seed every: one line per change of what is touched"""
import sys
K,S,E,T1=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]); sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0
while s.tick<30000 and n<T1:
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act":
        n+=1
        if n%E==0:
            a=b.arms; F=b.run.f; m=a.meas
            c={(p.replace("right_","r_").replace("left_","l_").replace("_link","")[-16:],q.replace("robot0_","").replace("gripper0_","")[-24:]):round(v) for (p,q),v in s.touching().items() if "thumb" not in p+q}
            print(n,"m",round(a.margin,3),"pel",F.local(m.p).round(2),"kn",a.q_meas[[3,9]].round(2),"L",F.local(a.where("l",overhead.INDEX)[0]).round(2),"R",F.local(a.where("r",overhead.INDEX)[0]).round(2),"feet",[F.local(x[0]).round(2)[:2].tolist() for x in a.feet],c)
print([str(x) for x in b.run.log] if b.run else None, b.log[-3:])
