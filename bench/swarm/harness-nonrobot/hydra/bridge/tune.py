"""dev seeds only (31/47/59), 64 organs. usage: tune.py job-list index"""
import sys,json; sys.path.insert(0,'/home/user/lab/hydra/out')
from run_bench import *
from multiprocessing import Pool
W='/home/user/lab/hydra/wt/'; BASE='/home/user/lab/base'
def job(j):
    hh,ref,tw,rt=j; H=BASE if hh=='base' else W+hh
    rs=[inproc(H,HERE/f'reflexes/{ref}.py',s,64,tweak=tw,rtweak=rt) for s in (31,47,59)]
    return j,fmean(r['score'] for r in rs),[round(fmean(c),3) for c in zip(*(r['phases'] for r in rs))],fmean(sum(r['wakes'].values()) for r in rs)
def go(jobs,tag):
    with Pool(2) as p: res=p.map(job,jobs,chunksize=1)
    for r in sorted(res,key=lambda r:-r[1]): print(f"{r[1]:.4f}",r[2],int(r[3]),*r[0])
    json.dump(res,open(f'/home/user/lab/hydra/out/results/tune_{tag}.json','w'))
