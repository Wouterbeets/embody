"""Scripted mind. Reads only /state/events.jsonl, the wake packet and the body: asks which actuator sign
explains the last logged ticks under the body's own model; rewrites cfg.json's sign if it changed."""
import ctypes as C, json, os, sys
sys.stdin.read(); W=os.environ["HH_WORK"]
pk=json.load(open(os.environ["HH_WAKE_FILE"]))
ev=[json.loads(l) for l in open(os.environ["HH_STATE"]+"/events.jsonl").readlines()[-60:]]
st=[(e["payload"]["state"],(e["payload"]["bet"] or {}).get("act") or e["payload"].get("steer")) for e in ev if e["name"].startswith("embody.")]+[(pk["state"],None)]
L=C.CDLL(W+"/ctl.so"); L.load((W+"/plan.bin").encode()); L.predict.argtypes=[C.c_void_p,C.c_double,C.c_int,C.c_int,C.c_void_p]
def vec(o):
    a=0.;w=[]
    for v in o["dq"]: a+=v; w.append(a)
    return [o["x"],*o["abs_q"],o["vx"],*w]
n=pk["state"]["links"];m=2*n+2;e={1:0.,-1:0.};used=0
for (s,b),(s2,_) in list(zip(st,st[1:]))[::-1]:
    if s2["t"]!=s["t"]+1: continue
    u=b["u"] if b else 0.
    if abs(u)<1e-3: continue
    d=[]
    for g in (1,-1):
        o=(C.c_double*m)();L.predict((C.c_double*m)(*vec(s)),g*u,1,1,o);d.append(abs(o[n+1]-s2["vx"]))
    w_=.3**used;e[1]+=w_*d[0];e[-1]+=w_*d[1];used+=1  # the newest tick outweighs all older ones together
    if used>=5: break
cfg=json.load(open(W+"/cfg.json"));sg=1 if e[1]<=e[-1] else -1
if used and sg!=cfg.get("sign",1):
    cfg["sign"]=sg;json.dump(cfg,open(W+"/cfg.json","w"));print("sign ->",sg,e)
else: print("no change",e,used)
