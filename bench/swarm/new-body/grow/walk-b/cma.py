import sys,time,json,os
os.environ['OMP_NUM_THREADS']='1'
from multiprocessing import Pool
from probe import *
R=dict(T=(.28,.45),height=(.70,.76),clear=(.05,.14),width=(.14,.26),look=(0,.2),ff=(.6,1.2),com_x=(0,.1),kx=(.7,1.4),ky=(.7,1.4),lean=(-.05,.12),swing_look=(0,.1),
 cop_step=(0,4),k_pitch=(0,1.5),d_pitch=(0,.15),lag=(0,1.4),ank_d=(0,1.2),minsep=(.12,.18))
K=list(R)
lo=np.array([R[k][0] for k in K]);hi=np.array([R[k][1] for k in K])
def ev(x):
    par=dict(zip(K,map(float,lo+np.clip(x,0,1)*(hi-lo))))
    k=4;T=300;n=len(CM)*k;e=Env(n,vary=1,noise=.4,train=False,threads=1,**par);e.cmd=np.repeat(CM,k,0);e.rng=np.random.default_rng(5)
    alive=np.ones(n,bool);s=0
    for t in range(T):
        e.obs();_,f,_=e.step(np.zeros((n,NA)));alive&=~f
        ef=e.cmdf;s+=(alive*(1+1.*np.exp(-(ef[:,0]**2+ef[:,1]**2)/.06)+.4*np.exp(-ef[:,2]**2/.1))).mean()
        if not alive.any():break
    return s/T, alive.mean()
if __name__=='__main__':
    st=json.load(open('tuned0.json'))[1];x0=np.clip((np.array([st[k] for k in K])-lo)/(hi-lo),0,1);d=len(K);lam=16;mu=8
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();me=1/(w**2).sum()
    cs=(me+2)/(d+me+5);cc=4/(d+4);c1=2/((d+1.3)**2+me);cm=min(1-c1,2*(me-2+1/me)/((d+2)**2+me));ds=1+cs;chi=np.sqrt(d)*(1-1/(4*d))
    m=x0.copy();sg=.12;C=np.eye(d);ps=pc=np.zeros(d);rng=np.random.default_rng(int(sys.argv[1]));best=(0,)
    t0=time.time()
    with Pool(4) as p:
        g=0
        while time.time()-t0<float(sys.argv[2]):
            g+=1;D,B=np.linalg.eigh(C);A=B*np.sqrt(D);y=rng.normal(size=(lam,d))@A.T;X=m+sg*y
            F=p.map(ev,list(X),chunksize=1);f=np.array([a[0] for a in F])-.3*(np.maximum(0,np.abs(X-.5)-.5)**2).sum(1)
            o=np.argsort(-f)[:mu];yw=w@y[o];m=m+sg*yw
            ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*me)*(B@((B.T@yw)/np.sqrt(D)));pc=(1-cc)*pc+np.sqrt(cc*(2-cc)*me)*yw
            C=(1-c1-cm)*C+c1*np.outer(pc,pc)+cm*(y[o].T*w)@y[o];sg*=np.exp(cs/ds*(np.linalg.norm(ps)/chi-1))
            if f.max()>best[0]:best=(f.max(),dict(zip(K,(lo+np.clip(X[f.argmax()],0,1)*(hi-lo)).round(4).tolist())),F[f.argmax()][1]);json.dump(best,open('tuned.json','w'))
            print(g,int(time.time()-t0),'best %.3f mean %.3f surv %.2f sg %.3f'%(f.max(),f.mean(),F[f.argmax()][1],sg),flush=True)
    print(best)
