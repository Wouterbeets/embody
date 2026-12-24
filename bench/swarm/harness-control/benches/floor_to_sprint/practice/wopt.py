import os,sys; os.environ["OMP_NUM_THREADS"]="1"
sys.path.insert(0,"/home/user/swarm/benches/floor_to_sprint/body/s3_walk")
import ctl,walk,params,json,numpy as np
from rig import Rig
ctl.L.update(hp=3,hr=9,hy=12,kn=5,ar=11,ap=15,sp=13,sr=1,el=17); ctl.R.update(hp=10,hr=7,hy=2,kn=8,ar=6,ap=16,sp=4,sr=0,el=14)
ctl.B.update(pelvis=2,Lfoot=9,Rfoot=8)
def ep(p,T=14.,seed=1,trace=False,delay=0,dec=2,dead=1e9):
    r=Rig(seed=seed); c=ctl.Ctl(params.KIP); wk=None; up_t=None; tr=[]; x=0; k=None
    for i in range(int(T*500)):
        if i%dec==0:
            o=r.obs(); k=o["task"]
            if wk is None and k["stage_idx"]>=1 and k["stand_hold_s"]>=0 and o["time_s"]>5.6+delay*.002: wk=walk.Walk(p); x0=k["com"][0]; ts=o["time_s"]
            u=(wk or c)(o)
            if wk:
                x=max(x,k["com"][0]) if k["upright"] else x; ok=k["up_z"]>.8 and o["limbs"]["p"][2][2]>.7
                if trace and i%50==0: print(f"{o['time_s']:.1f} n{wk.n} x{k['com'][0]:+.2f} y{k['com'][1]:+.2f} z{k['com_z']:.2f} v{wk.vx:+.2f},{wk.vy:+.2f} up{k['up_z']:.2f} yaw{ctl.quat_pr(o['limbs']['q'][2])[2]:+.2f}")
                if not ok: break
                if k["stage_idx"]>=2: break
        r.step(u)
    if wk is None: return (0,0,0,0)
    dur=o["time_s"]-ts
    f=min(dur,6)/3+ (x-x0)*2 + (6 if k["stage_idx"]>=2 else 0) - .5*abs(k["com"][1])
    return f, x, k["stage_idx"], [wk.n,round(dur,1)]
if __name__=="__main__" and len(sys.argv)<2: print(ep(walk.default(),trace=True))
if __name__=="__main__" and len(sys.argv)>1:
    K=list(walk.W0); X0=np.array([walk.W0[k][0] for k in K]); SC=np.array([walk.W0[k][1] for k in K]); import time
    ND=int(sys.argv[5]) if len(sys.argv)>5 else 1
    DL=[0,17,31,50][:ND]
    out=sys.argv[1]; budget=float(sys.argv[2]); sig=float(sys.argv[3]) if len(sys.argv)>3 else 1.
    x0=np.zeros(len(K))
    if len(sys.argv)>4: d=json.load(open(sys.argv[4])); x0=np.array([(d["p"][k]-walk.W0[k][0])/walk.W0[k][1] for k in K])
    rng=np.random.default_rng(0); n=len(K); lam=16; mu=8; w=np.log(mu+.5)-np.log(np.arange(1,mu+1)); w/=w.sum(); me=1/(w**2).sum()
    cs=(me+2)/(n+me+5); ds=1+cs; cc=4/(n+4); c1=2/((n+1.3)**2+me); cm=min(1-c1,2*(me-2+1/me)/((n+2)**2+me)); chi=np.sqrt(n)*(1-1/(4*n)); 
    m=x0.copy(); C=np.eye(n); ps=pc=np.zeros(n); t0=time.time(); best=(-1,); g=0
    while time.time()-t0<budget:
        D,B=np.linalg.eigh(C); D=np.sqrt(np.maximum(D,1e-12)); Z=rng.standard_normal((lam,n)); Y=(Z*D)@B.T
        if g==0: Y[0]=0
        fs=[]
        for y in Y:
            p={k:float(v) for k,v in zip(K,X0+SC*(m+sig*y))}
            p["T"]=max(.2,p["T"]); p["wide"]=max(.03,p["wide"])
            rs=[ep(p,delay=d) for d in DL]; f=(float(np.mean([a[0] for a in rs])+min(a[0] for a in rs)),min(a[1] for a in rs),min(a[2] for a in rs),rs[0][3]); fs.append(f[0])
            if f[0]>best[0]: best=(f[0],f[1],f[2],f[3],p); json.dump(dict(f=f[0],hold=f[1],stage=f[2],log=f[3],p=p),open(out,"w"))
        o=np.argsort(fs)[::-1][:mu]; yw=w@Y[o]; m=m+sig*yw
        ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*me)*(B@((B.T@yw)/D)); pc=(1-cc)*pc+np.sqrt(cc*(2-cc)*me)*yw
        C=(1-c1-cm)*C+c1*np.outer(pc,pc)+cm*(Y[o].T*w)@Y[o]; sig*=np.exp(min(1,(cs/ds)*(np.linalg.norm(ps)/chi-1))); g+=1
        print(g,f"{time.time()-t0:.0f}s best {best[0]:.3f} hold {best[1]} gen {np.mean(fs):.3f} max {max(fs):.3f} sig {sig:.2f}",best[3],flush=True)
        
