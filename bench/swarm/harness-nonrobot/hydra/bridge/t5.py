from tune import *
Q=Path('/home/user/lab/hydra/quirk'); out={}
for r in ('notick','within2'):
    x=inproc(BASE,Q/f'{r}.py',31,64); out[r]=x; print(r,x['score'],x['phases'],x['wakes'],x['kept_rate'])
for hh,ref,seeds in (('surprise-wake','pair_self',(101,102,103,104,105)),('surprise-wake','spsa',(101,102,103,104,105)),('surprise-wake','bank',(101,102))):
  for bits in (0,3,10):
    rs=[inproc(W+hh,HERE/f'reflexes/{ref}.py',s,128,tweak={'BITS':bits}) for s in seeds]
    out[f'{ref}_{bits}']=rs
    print(ref,'BITS',bits,'score',round(fmean(r['score'] for r in rs),4),'wakes',fmean(sum(r['wakes'].values()) for r in rs),'by phase',[fmean(c) for c in zip(*(r['wakes_by_phase'] for r in rs))],'ticks with a wake',fmean(r['ticks_with_a_wake'] for r in rs),flush=True)
json.dump(out,open(HERE/'results/quirks_and_wakes.json','w'))
