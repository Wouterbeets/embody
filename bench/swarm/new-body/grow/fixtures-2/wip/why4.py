"""Balance: why3.py K seed from to every: mass centre before the feet, lean asked, knees, waist, touched"""
import sys
K,S,A,B,E=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:6]); sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0; T={}
while s.tick<30000 and n<B and b.mode!="home":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act":
        n+=1; a=b.arms; F=b.run.f
        for (p,q),v in s.touching().items():
            k=p.replace("robot0_","").replace("gripper0_","").replace("_link","")+">"+q[-24:]; T[k]=max(T.get(k,0),round(v))
        if n>=A and n%E==0:
            c=F.local(a.meas.com); fe=[F.local(a.feet[i][0]) for i in (0,1)]
            print(n,"com",round(float((c[:2]-(fe[0]+fe[1])[:2]/2)[1]),3),"F",[(x,(F.f.T@a.force[x] if hasattr(F,"f") else a.force[x]).round(0).tolist(),a.soft[x],a.given[x].round(2).tolist(),F.local(a.where(x,overhead.INDEX)[0]).round(2).tolist()) for x in "lr"],{k:v for k,v in T.items() if "thumb" not in k}); T={}
