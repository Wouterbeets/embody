import json,sys
# jobs.py BODY TAG SETS PLAYS
S={'cabinet':[('OpenCabinet',k,k,1377) for k in (20,34,37,43,49,58)],
   'drawer':[('OpenDrawer',k,s,777) for k,s in((1,38),(16,38),(20,38),(31,38),(34,38),(43,43))],
   'button':[('TurnOnMicrowave',k,k,c) for k,c in((13,1277),(34,1277),(40,1277),(16,1000),(38,1000),(52,1000))]}
b,tag,sets,plays=sys.argv[1:5]
for r in range(1,int(plays)+1):
    for x in zip(*[S[n] for n in sets.split(',')]):
        for t,k,s,c in x: print(json.dumps({"id":f"{tag}-{t}-k{k}-s{c}-r{r}","body":b,"task":t,"kitchen":k,"style":s,"scene":c,"cap_s":150}))
