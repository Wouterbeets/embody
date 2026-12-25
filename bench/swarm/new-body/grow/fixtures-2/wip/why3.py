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
            print(n,"com-feet",(c[:2]-(fe[0]+fe[1])[:2]/2).round(3),"m",round(a.margin,3),"lean",np.round(a.lean,3),"tip",a.tipping,"waist",a.q[12:15].round(2),"kneeL/R",a.q[[3,9]].round(2),"ank",a.q[[4,10]].round(2),"pz",round(float(a.meas.p[2]),3),"foot",[x.round(2).tolist() for x in fe],T); T={}
