import json,collections,glob
W={24:(60,75),30:(21,31),54:(27,42),36:(23,40)}
for k,(a,b) in W.items():
    D=f'/home/user/runs/diag{k}'; g=json.load(open(glob.glob(D+'/private/geoms-*.json')[-1])); fx=json.load(open(D+'/door_info.json')); J=fx['joints']
    q={x['tick']:x['q'] for x in map(json.loads,open(D+'/doors.jsonl'))}
    print('K',k); C=collections.defaultdict(collections.Counter)
    for l in open(D+'/private/contacts.tsv'):
        p=l.rstrip('\n').split('\t'); t=int(p[0])
        if a*500<=t<b*500 and p[6]!='-':
            for r,h in (x.split(':') for x in p[6].split(',')):
                C[t//250][g[r][1].replace('robot0_','').replace('_link','')[:26]+'>'+('HANDLE' if 'handle' in g[h][1] and fx['fixture'] in g[h][1] else g[h][1][-26:])]+=1
    for s in range(a*2,b*2):
        t=s*250+225; print(f"{s/2:5.1f}s {'/'.join(f'{q[t][j]*57.3:.0f}' for j in J):>7}", [(n,c) for n,c in C[s].most_common(5) if c>25])
