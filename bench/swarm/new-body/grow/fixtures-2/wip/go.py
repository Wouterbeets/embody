"""The walk in: go.py K seed: errors to the stance and what touches, each 0.5 s"""
import sys
K,S=sys.argv[1:3]; sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); T={}
while s.tick<15000 and b.mode!="act":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="walk":
        for (p,q),v in s.touching().items():
            if "robot0" in q or "hand" in q: continue
            k=p.replace("robot0_","").replace("_link","")+">"+q[-24:]; T[k]=max(T.get(k,0),round(v))
        if s.tick%250==0: print(s.tick,b.go.n,"err",np.round(b.go.err,3),"off",round(b.off,3),T); T={}
print(b.log)
