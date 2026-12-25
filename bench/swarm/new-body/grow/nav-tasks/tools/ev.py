import json,sys
for l in open(f"/root/v/{sys.argv[1]}/state/events.jsonl"):
    r=json.loads(l); p=r["payload"]
    if r["name"]=="bet.opened" or r["name"]=="bet.result" and p.get("why")=="withdrawn" : continue
    print(round(p.get("tick",0)*.002,1),r["name"],str({k:v for k,v in p.items() if k not in("tick","kept","n","role")})[:int(sys.argv[2]) if len(sys.argv)>2 else 230])
