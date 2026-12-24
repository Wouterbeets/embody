"""max |10-tick prediction error| on nominal seeds, no harness. calib.py LINKS SEED_LO SEED_HI"""
import sys,json,os,shutil,importlib
n,lo,hi=map(int,sys.argv[1:4]);H='/home/user/swarm/benches/pendulum';D=f'/tmp/pend_cal{n}';shutil.rmtree(D,ignore_errors=True);os.makedirs(D)
shutil.copy(H+'/body/ctl.so',D);shutil.copy(f'{H}/body/plan{n}.bin',D+'/plan.bin');shutil.copy(H+'/body_src/propose.py',D);open(D+'/cfg.json','w').write('{"bet":"clock"}')
sys.path[:0]=[D,'/home/user/embody/bench/pendulum'];import world,propose as P
r={'vx':[],'tip_z':[]}
for s in range(lo,hi+1):
    P.L.locate(0,(P.C.c_double*(2*n+2))(*([0]+[3.14159265]*n+[0]*(n+1))));w=world.PendulumWorld(n,s);o=w.obs();due={}
    while not o['done']:
        d=due.pop(o['t'],None)
        if d:
            for k in r:r[k].append(abs(o[k]-d[k]))
        a=P.propose(o)['clock']['act']
        if 'predict' in a:due[o['t']+10]=a['predict']['expect']
        o=w.step(a['u'])
print(n,(lo,hi),{k:(round(max(v),5),round(sorted(v)[int(.99*len(v))],5)) for k,v in r.items()})
