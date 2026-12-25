import json,sys
tag,body,ks,ch=sys.argv[1:5]; ALL={"0":(0,0,0),"w1":(0,0,0),"x+2":(.02,0,0),"x-2":(-.02,0,0),"x+4":(.04,0,0),"x-4":(-.04,0,0),"y+1":(0,.01,0),"y-1":(0,-.01,0),"y+2":(0,.02,0),"y-2":(0,-.02,0),"y+4":(0,.04,0),"y-4":(0,-.04,0),"z+3":(0,0,.03),"z-3":(0,0,-.03)}
import os
S={n:v for n,v in ALL.items() if n in ("0","w1","x+2","x-2","x+4","x-4","y+2","y-2","y+4","y-4")}
for k in ks.split(","):
    os.makedirs(f"/home/user/w/cab/jobs/{k}",exist_ok=True)
    for n,s in S.items():
        i=f"{tag}-k{k}-{n}"; p=f"/home/user/w/cab/jobs/{k}/{i}"
        open(p+".tmp","w").write(json.dumps(dict(id=i,body=f"/home/user/w/cab/{body}",kitchen=int(k),s=60,out="/home/user/w/cab/out",shift=s,wait=50 if n=="w1" else 0,**({} if ch=="auto" else {"choice":ch})))); os.rename(p+".tmp",p+".json")
