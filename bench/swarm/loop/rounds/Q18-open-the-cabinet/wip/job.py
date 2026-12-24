# job.py TAG BODY KITCHENS CHOICE [s] [key=json...]
import json,sys
tag,body,ks,ch,*r=sys.argv[1:]; s=float(r[0]) if r and '=' not in r[0] else 30; kv={x.split('=',1)[0]:json.loads(x.split('=',1)[1]) for x in r if '=' in x}
for k in ks.split(','):
    i=f"{tag}-k{k}"; open(f'/home/user/q18/jobs/{i}.tmp','w').write(json.dumps(dict(dict(id=i,body=f'/home/user/q18/bodies/{body}',kitchen=int(k),s=s,choice=ch,out='/home/user/q18/out'),**kv)))
    __import__('os').rename(f'/home/user/q18/jobs/{i}.tmp',f'/home/user/q18/jobs/{i}.json')
