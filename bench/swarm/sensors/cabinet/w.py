import json,glob
T={}
for p in glob.glob("whole/*/log"):
    for l in open(p):
        if '"body_sha' in l:
            o=json.loads(l); T.setdefault(o["layout"],{})[p.split("/")[1].split("_")[0]]=("HELD %.0f"%o["sim_s"] if o["held"] else o["reason"]+" %.0f"%o["sim_s"])+"*"*o["falls"]
for k in sorted(T): print(k,T[k])
print({a:sum("HELD" in T[k].get(a,"") for k in T) for a in("own","exact")})
