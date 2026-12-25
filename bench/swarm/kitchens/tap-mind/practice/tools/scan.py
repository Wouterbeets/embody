"""scan.py TASK SKILL SEG key=v,v key=v,v ; env BOW PEL: reach error at SEG (kin.py, perfect tracking) with step-0 keys changed, + chest front height/x at the edge"""
import sys,json,itertools,subprocess,shutil,os,re
task,sk,seg=sys.argv[1:4]; ks=[a.split('=') for a in sys.argv[4:]]
B='/home/user/sim/learn/T/now/try'; T='/tmp/scan'; shutil.rmtree(T,1); shutil.copytree(B,T)
p=T+'/champion/skills.json'; d0=open(p).read()
for c in itertools.product(*[k[1].split(',') for k in ks]):
    d=json.loads(d0); s=next(x for x in d[task] if x['id']==sk)
    for (k,_),v in zip(ks,c): s['steps'][0][k]=float(v)
    json.dump(d,open(p,'w'))
    o=subprocess.run([sys.executable,'/home/user/sim/learn/T/tools/kin.py',T,task,sk,*os.environ.get('PEL','.038 -.75 -.197').split()],capture_output=True,text=True).stdout
    for l in o.splitlines():
        if f'seg{seg} ' in l: print(c,re.sub(r'ref.*?(elbow)',r'\1',l))
