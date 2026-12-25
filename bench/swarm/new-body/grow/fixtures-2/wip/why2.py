"""One try, short: where each fingertip is against where it was sent, what the arms touch, arm joints at a stop. why2.py K seed from to every"""
import sys
K,S,A,B,E=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:6]); sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0
short=lambda x:x.replace("robot0_","").replace("gripper0_","").replace("right_right","r").replace("left_left","l").replace("right_","r_",1).replace("left_","l_",1).replace("_link","")
while s.tick<30000 and n<B and b.mode!="home":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act":
        n+=1
        if n>=A and n%E==0:
            a=b.arms; F=b.run.f; out=[]
            for x in "lr":
                g=a.goal[x]; t=F.local(a.meas.O[arms.ARM[x][-1]]+a.meas.R[arms.ARM[x][-1]]@g[2]) if g else F.local(a.where(x,overhead.INDEX)[0]); q=a.q[arms.ARM[x]]; ids=arms.ARM[x]
                stop=[i for i in range(7) if q[i]<a.lo[ids[i]]+.02 or q[i]>a.hi[ids[i]]-.02]
                out.append(f"{x} {t.round(2)} miss {(F.local(g[0])-t).round(2) if g else '-'} stops {stop}")
            print(n,"pelY",F.local(a.meas.p)[1].round(2),"m",round(a.margin,3),*out,{short(p)+">"+q[-26:]:round(v) for (p,q),v in s.touching().items() if "thumb" not in p+q})
