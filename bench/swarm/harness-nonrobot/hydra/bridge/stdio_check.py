"""stdio.py HH REFLEX ORGANS TICKS SEED TAG: real run_harness vs in-process, then log replay equality."""
import sys,time,shutil; sys.path.insert(0,'/home/user/lab/hydra/out')
from run_bench import *
hh,ref,n,t,seed,tag=sys.argv[1:7]; n,t,seed=int(n),int(t),int(seed)
f=HERE/('reflexes_composite' if ref.startswith('composite') else 'reflexes')/f'{ref}.py'; d=f'/home/user/lab/hydra/runs/{tag}'; shutil.rmtree(d,ignore_errors=True)
a=stdio(hh,f,seed,n,t,keep=d); b=inproc(hh,f,seed,n,t)
E=load(Path(hh)/'hh/embody.py','e'); L=E.Loop(); t0=time.perf_counter()
with open(d+'/state/events.jsonl') as fh: L.replay(fh)
a['replay_s']=time.perf_counter()-t0
live={k:v for k,v in a.pop('loop_scores').items() if v!=[1,1]}; rep={k:v for k,v in L.score.items() if v!=[1,1]}
a['replay_equals_live']=live==rep; a['inproc_same']={k:a[k]==b[k] for k in ('score','wakes','kept_rate')}
a.update(tag=tag,reflex=ref,hh=hh,inproc_us_per_tick=b['harness_us_per_tick'])
Path(HERE/f'results/stdio_{tag}.json').write_text(json.dumps(a,indent=1)); print(json.dumps(a))
shutil.rmtree(d)
