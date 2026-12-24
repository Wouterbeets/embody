"""Fast rehearsal: v0 Loop + adapter protocol + body in one process, no log, no jails."""
import sys,os; sys.path[:0]=["/home/user/swarm/benches/unitree_g1/"+sys.argv[1],"/home/user/hypothesis-harness"]
from rig import Rig
from hh.embody import Loop
import propose as P
bench,seed,T=sys.argv[2],int(sys.argv[3]),float(sys.argv[4])
OPS={"far>":lambda a,b:sum((x-y)**2 for x,y in zip(a,b[0]))>b[1]**2,"far<":lambda a,b:sum((x-y)**2 for x,y in zip(a,b[0]))<b[1]**2,">":lambda a,b:a>b,"<":lambda a,b:a<b,"abs<":lambda a,b:abs(a)<b,"abs>":lambda a,b:abs(a)>b}
def look(s,p):
    for k in p.split("."): s=s[int(k)] if isinstance(s,list) else s[k]
    return s
r=Rig(bench,seed); L=Loop(); asks={}; wk=[]
def fl(s):
    for k,(p,o,v) in asks.items(): s[k]=bool(OPS[o](look(s,p),v))
    return s
for i in range(int(T*500)):
    s=r.obs()
    for k in ("upright","stage","stage_idx"): s[k]=s["task"][k]
    fl(s)
    for sub in (["plan","skill"] if i%10==0 else [])+["spine"]:
        st=L.tick(dict(s,subject=sub),P.propose)
        if st["result"] and sub!="spine" and "-v" in sys.argv: print(s["time_s"],st["result"]["id"],"KEPT" if st["result"]["kept"] else "MISS")
        if st["wake"]: wk.append((s["time_s"],st["wake"],(st["result"] or {}).get("id")))
        a=st["bet"]["act"] if st["bet"] else {}
        asks.update(a.get("ask",{})); fl(s)
        if a.get("u"): r.w.command(a["u"],i/500.)
    r.step()
m=r.w.summary(); print({k:m[k] for k in ("stages_done","max_com_z","max_stand_hold_s","uptime_pct")}); print("wakes",len(wk),wk[:40] if "-w" in sys.argv else "")
print({k:v for k,v in L.score.items() if not k.startswith("m")})
if hasattr(P,"ident"): S_=P.ident.S
import json; json.dump({k:P.S[k] for k in ("map","ev") if k in P.S},open("/tmp/g1map.json","w")); [print(j,v,P.S.get("ev",{}).get(j)) for j,v in P.S.get("map",{}).items()]; print({k:v for k,v in L.score.items()})
