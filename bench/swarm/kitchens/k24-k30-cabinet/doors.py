import json,sys,math
k=sys.argv[1]; D=f'/home/user/runs/diag{k}'
info=json.load(open(D+'/door_info.json')); J=info['joints']
T=[json.loads(l) for l in open(D+'/doors.jsonl')]
ev=[json.loads(l) for l in open(D+'/state/events.jsonl')]
print(k,info['fixture'],J,'sim s',T[-1]['tick']*.002)
marks=[]
for e in ev:
    p=e['payload']
    if e['name']=='embody.result' and p['result']['role'] in('attempt','withdraw'): marks.append((p['tick'],p['result']['id'],p['result']['kept']))
    if e['name']=='task.phase' and p['to']=='ACT': marks.append((None,'ACT begins',p['frame']))
prev=0
for t,n,kp in marks:
    if t is None: print('   ',n,kp); continue
    seg=[x for x in T if prev<x['tick']<=t]
    print(f"{t*.002:6.1f}s {n:12} held={kp}", {j.split('group_')[-1]:dict(max=max(abs(x['q'][j])/1.57 for x in seg).__round__(2),end=round(seg[-1]['q'][j]/1.57,2)) for j in J})
    prev=t
print('any other door moved:',{j:round(max(abs(x['q'][j]) for x in T)/1.57,2) for j in T[0]['q'] if j not in J and max(abs(x['q'][j]) for x in T)>.05})
