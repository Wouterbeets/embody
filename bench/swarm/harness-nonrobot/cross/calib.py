"""Calibrate the reflexes on seeds 1000-1009 only, for pick and flight."""
import itertools,json,statistics,sys
sys.path.insert(0,'/home/user/lab/causality/out')
from concurrent.futures import ProcessPoolExecutor
from run_bench import bench
R='/home/user/lab/hhv/'
T8=(.5,.6,.7,.75,.8,.85,.9,.95);T4=(.6,.7,.8,.9);RE=(0,40,80,120,160,240)
ARMS={'pick/visit':('pick','visit',dict(safe=T4,rearm=RE)),
 'pick/steered':('pick','steered',dict(safe=T4,rearm=(0,60,120,200),within=(1,2,3))),
 'flight/perjob':('flight','perjob',dict(safe=T4,rearm=RE)),}
out={}
with ProcessPoolExecutor(4) as ex:
  for a,(v,r,g) in ARMS.items():
    rows=[]
    for c in itertools.product(*g.values()):
        c=dict(zip(g,c)); rows.append((statistics.mean(x['U'] for x in bench(R+v,r,c,range(1000,1010),True,ex)),c))
    rows.sort(key=lambda x:-x[0]); out[a]=dict(harness=v,reflex=r,params=rows[0][1],cal=rows[0][0],top=rows[:4])
    print(a,rows[:4],'median',rows[len(rows)//2][0],flush=True)
json.dump(out,open('/home/user/lab/cross/calib.json','w'),indent=1)
