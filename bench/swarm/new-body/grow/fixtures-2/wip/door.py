"""The door as it really is beside both fingertips: door.py K seed from to every (ticks of the act)"""
import sys
K,S,A,B,E=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:6]); sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0
short=lambda x:x.replace("robot0_","").replace("gripper0_","").replace("right_right","r").replace("left_left","l").replace("right_","r_",1).replace("left_","l_",1).replace("_link","")
while s.tick<31000 and n<B:
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act" and hasattr(b.arms,"err") or b.mode=="act":
        n+=1
        if n>=A and n%E==0:
            a=b.arms; F=b.run.f; l=b.run.leaves[0]
            print(n,"door",np.round(s.doors_open(),2),"m",round(a.margin,2),*[f"{x} {F.local(a.where(x,overhead.INDEX)[0]).round(2)} goal {F.local(a.goal[x][0]).round(2) if a.goal[x] else '-'} F {np.array([a.force[x]@F.f.right if hasattr(F,'f') else a.force[x]@F.right,a.force[x]@F.into,a.force[x][2]]).round(0)}" for x in "lr"],"bot",round(l.bottom,3),b.run.log[-1][2],{short(p)+">"+q[-22:]:round(v) for (p,q),v in s.touching().items() if "thumb" not in p+q})
