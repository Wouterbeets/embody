import json,sys
for p in sys.argv[1:]:
    for l in open(p):
        n,_,j=l.partition(" ")
        try: r=json.loads(j)
        except Exception: 
            try: r=json.load(open(f"/root/v/{n}/receipt.json"))
            except Exception: continue
        if "tasks" not in r: print(n, "stopped"); continue
        print(n,"held",r["held"],"of",len(r["tasks"]),{k[:9]:v["took_s"] for k,v in r["holds"].items()},"falls",r["falls"],"invalid",r["invalid"],r["reason"],r["sim_s"],"stuck",r["stuck_on"])
