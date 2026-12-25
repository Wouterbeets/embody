"""truth.py RUN KITCHEN: how far off was the handle the eye gave (right, out, up, in m), and where did the front stand"""
from bench import *
import overhead, json
run,L=sys.argv[1],int(sys.argv[2]); s=Scene("OpenCabinet",L); H=door_info(s)
T={}
for l in open(f"/tmp/v/{run}/history/ticks.jsonl"):
    e=json.loads(l); T[e["tick"]]=e["pos"]
A,B,ev=[],[],[]
for l in open(f"/tmp/v/{run}/state/events.jsonl"):
    e=json.loads(l); p=e["payload"]
    if e["name"]=="body.pose" and p["tick"] in T and p["tick"]>=500 and p["doubt"][0]<.02: A.append(p["at"][:2]); B.append(T[p["tick"]][:2])
    if e["name"] in("work.found","work.stance"): ev.append((e["name"],p["tick"],p.get("at") or p.get("spot"),p.get("side")))
A,B=np.array(A,complex if 0 else float),np.array(B); a=(A-A.mean(0))@(1,1j); b=(B-B.mean(0))@(1,1j)
r=np.vdot(a,b); r/=abs(r); 
print("fit residual cm",(100*np.abs(a*r-b)).max().round(1),"turn",np.angle(r,deg=True).round(1))
f=overhead.Frame(*np.mean([k["p"] for k in H],0)[:2],H[0]["yaw"])
print("true handles",[f.local(k["p"]).round(3) for k in H])
for n,t,p,sd in ev:
    z=(p[0]-A.mean(0)[0]+1j*(p[1]-A.mean(0)[1]))*r; w=np.array([z.real+B.mean(0)[0],z.imag+B.mean(0)[1],p[2]])
    print(n,t,sd,"seen",f.local(w).round(3))
