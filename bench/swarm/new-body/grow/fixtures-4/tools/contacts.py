import json,sys
D,a,b,step=sys.argv[1],*map(int,sys.argv[2:5])
G=json.load(open(f"{D}/private/geoms-1.json")); last=None
for l in open(f"{D}/private/contacts.tsv"):
    c=l.rstrip("\n").split("\t"); t=int(c[0])
    if a<=t<=b and t%step==0:
        o=sorted({" | ".join(G[x][1].replace("robot0_","")+"/"+G[x][0][-22:] if G[x][2] else G[x][0][-40:] for x in p.split(":")[:2]) for p in c[6].split(",") if ":" in p})
        print(t,c[2:6],o[:5])
