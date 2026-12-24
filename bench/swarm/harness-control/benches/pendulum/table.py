import json,glob
for f in sorted(glob.glob('results/v*.json')):
    d=json.load(open(f));a=d['aggregate'];E=d['episodes']
    k=[e['wake_kinds'] for e in E]
    print(f[8:-5],'| solved',a['solved'],'| rec',a['recovered'],'| wakes',a['wake_events'],'| pre',a['wakes_before_flip'] if a['flip']>=0 else '-','| det',a['first_wake_after_flip'] if a['flip']>=0 else '-','| kept',a['kept'][0],'miss',a['missed'][:6],'| prom',a['promotions'],'| fresh',a['fresh_pct'][0],'| streak',a['streak_s'],'| post',[e['bench'].get('post_flip_streak_s') for e in E] if a['flip']>=0 else '','| oob',sum(e['bench']['oob'] for e in E),'| p50',a['lat_p50_ms'][0],'p99',a['lat_p99_ms'][0])
