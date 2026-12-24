import json,sys,time,numpy as np,os
p=sys.argv[1]; key=sys.argv[2]
t=time.time(); n=0; S=[]; sz={"state":0,"result":0,"bet":0}; 
for l in open(p):
    e=json.loads(l); n+=1
    if e["name"][:7]=="embody.":
        pl=e["payload"]
        for k in sz: sz[k]+=len(json.dumps(pl[k],separators=(",",":")))
        s=pl["state"]
        if s.get("subject")=="spine": S.append((s["motors"]["q"],s["motors"]["dq"],s["upright"]))
print("events",n,"parse+split s",round(time.time()-t,1),"MB",os.path.getsize(p)/1e6,{k:round(v/1e6,1) for k,v in sz.items()})
sys.path.insert(0,'/home/user/hypothesis-harness')
from hh.embody import Loop
from hh.store import FileHistory
t=time.time(); L=Loop(); L.replay(open(p)); print("replay s",round(time.time()-t,1))
t=time.time(); FileHistory(p).tail(25); print("tail(25) s",round(time.time()-t,1))
q=np.array([a[0] for a in S]);d=np.array([a[1] for a in S]);up=np.array([a[2] for a in S]);
for name,m in (("all",np.ones(len(q)-1,bool)),("standing" if up.any() else "last 2 s",up[:-1] if up.any() else np.arange(len(q)-1)>len(q)-1000)):
    e=(q[1:]-(q[:-1]+d[:-1]*.002))[m]; sd=np.sqrt((e**2).mean())
    print(name,len(e),"rms err",sd.round(5),"exact one joint %.3f"%(abs(e)<5e-5).mean(),"exact all joints %.5f"%(abs(e)<5e-5).all(1).mean(),{f"tol {t}": (round(float((abs(e)<t).mean()),4),"all-joint miss/s",round(500*float(1-(abs(e)<t).all(1).mean()),2)) for t in (.002,.003,.004,.005,.006,.008,.01)})
