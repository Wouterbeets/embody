"""the working arm's joints at each step of the log, right-arm signs"""
import sys
K,S,B=sys.argv[1],sys.argv[2],int(sys.argv[3]); sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0; k=0
M=np.array((1,-1,-1,1,-1,1,-1))
while s.tick<30000 and n<B and b.mode!="home":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="act":
        n+=1; l=b.run.log
        if len(l)>k:
            k=len(l); x=l[-1][1]
            if x in "lr": q=b.arms.q[arms.ARM[x]]*(M if x=="l" else 1); print("K"+K,l[-1][2],x,q.round(2),"door",np.round(s.doors_open(),2))
