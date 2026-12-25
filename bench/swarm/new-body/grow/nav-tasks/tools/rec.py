import json,glob,re,os
FREE={1,2,3,4,5,7,8,9,10,11,13,14,16,19,20,22,25,26,28,31,32,34,37,38,40,43,44,46,49,50,52}
for d in ('v11','v12','v13'):
    for f in sorted(glob.glob(f'/mnt/project-files/swarm/new-body/checks/{d}/k*.json')):
        if f.endswith('events.jsonl') or int(re.findall(r'\d+',os.path.basename(f))[-1]) not in FREE: continue
        r=json.load(open(f)); print(d,os.path.basename(f),r['held'],'falls',r['falls'],r['falls_by_task'] if 'falls_by_task' in r else '','inv',r['invalid'],r['sim_s'],r['stuck_on'],[v['took_s'] for v in r['holds'].values()])
