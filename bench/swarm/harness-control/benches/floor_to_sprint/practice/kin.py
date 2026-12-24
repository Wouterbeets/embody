import json,sys,numpy as np
def Rm(q):
    w,x,y,z=q; return np.array([[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],[2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],[2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]])
S=[]
for l in open(sys.argv[1]):
    e=json.loads(l)
    if e['name'].startswith('embody.') :
        s=e['payload']['state']
        if s.get('subject')=='spine': S.append(s)
Q=np.array([[Rm(q) for q in s['limbs']['q']] for s in S]); W=np.array([s['limbs']['w'] for s in S]); P=np.array([s['limbs']['p'] for s in S])
dq=np.array([s['motors']['dq'] for s in S]); q=np.array([s['motors']['q'] for s in S]); n=12
np.savez('/tmp/kin.npz',Q=Q,W=W,P=P,dq=dq,q=q)
print("range moved",np.ptp(q,0).round(2))
res={}
for a in range(n):
    for b in range(n):
        if a==b: continue
        y=np.einsum('tji,tj->ti',Q[:,a],W[:,b]-W[:,a])
        A,_,_,_=np.linalg.lstsq(dq,y,rcond=None); r=np.sqrt(((y-dq@A)**2).mean()); mag=np.linalg.norm(A,axis=1)
        res[a,b]=(r,(mag>.3).sum(),A)
for (a,b),(r,k,A) in sorted(res.items(),key=lambda x:x[1][1]*1+x[1][0]*5):
    if a<b and k<=4:
        # joint centre: fixed point in both frames
        M=np.concatenate([Q[::20,a],-Q[::20,b]],2).reshape(-1,6); d=(P[::20,b]-P[::20,a]).reshape(-1)
        c,*_=np.linalg.lstsq(M,d,rcond=None); rr=np.sqrt(((M@c-d)**2).mean())
        print(a,b,"res",r.round(3),{int(j):A[j].round(2).tolist() for j in np.where(np.linalg.norm(A,axis=1)>.3)[0]},"in a",c[:3].round(3),"in b",c[3:].round(3),"r",rr.round(4))
