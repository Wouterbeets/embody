import os,sys; os.environ["OMP_NUM_THREADS"]="1"
import json,time,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))+"/../body/s2_getup")
from rig import Rig; import opt_g1; from opt_g1 import ctl
K=list(ctl.P0); X0=np.array([ctl.P0[k][0] for k in K]); SC=np.array([ctl.P0[k][1] for k in K])
DL=[0]
def ep(p,T=5.,seed=1,trace=False,dec=2,delay=0):
    r=Rig('unitree_g1',seed); c=ctl.Ctl(p); n=int(T*500); best=0; acc=0; tr=[]; tail=[]; mfoot=-9
    u=None; hold=0
    for i in range(400+delay): o=r.obs(); r.step(ctl.settle(o['motors']['q'],o['motors']['dq'],min(1,i/200)))
    for i in range(n):
        if i%dec==0:
            o=r.obs(); u=c(o); k=o["task"]; fn=o["body"]["fn"]
            f=(fn[0]+fn[13])/max(50,sum(fn))
            fx=(o["body"]["cam_p"][0][0]+o["body"]["cam_p"][13][0])/2; dx=abs(k["com"][0]-fx-.03)
            fz=(o["body"]["cam_p"][0][2]+o["body"]["cam_p"][13][2])/2
            v=k["com_z"]*max(0,k["up_z"])*(.3+.7*f)/(1+(dx/.25)**2) if fz<.2 else 0
            best=max(best,v); hold=max(hold,k["stand_hold_s"])
            if i>1000: tail.append(v)
            if trace and 3.2<o["time_s"]-.8<3.42 and i%4==0:
                q=o["motors"]["q"]; print(f"{o["time_s"]:.3f} {c.phase:7s} z{k['com_z']:.2f} up{k['up_z']:.2f} comx-fx{k['com'][0]-fx:+.2f} y{k['com'][1]:+.2f} vx{c.vx:+.2f} pit{ctl.quat_pr(o['body']['imu']['pelvis_q'])[0]:+.2f} hip{q[5]:+.2f} kn{q[1]:+.2f} ank{q[21]:+.2f} foot%{f:.2f} rol{ctl.quat_pr(o['body']['imu']['pelvis_q'])[1]:+.2f} dq{o["motors"]["dq"][5]:+.1f},{o["motors"]["dq"][1]:+.1f},{o["motors"]["dq"][21]:+.1f} wy{o["body"]["imu"]["pelvis_w"][1]:+.1f} yaw{ctl.quat_pr(o['body']['imu']['pelvis_q'])[2]:+.2f} fy{(o['body']['cam_p'][0][1]+o['body']['cam_p'][13][1])/2:+.2f} wid{(o['body']['cam_p'][0][1]-o['body']['cam_p'][13][1]):+.2f} hr{q[28]:+.2f},{q[23]:+.2f} fn{fn[0]:.0f},{fn[13]:.0f} pelv{o['body']['imu']['pos'][2]:.2f}")
        r.step(u)
        if k["stage_idx"]>0: break
        if i>1500 and (best<.04 or k['com_z']<.3): break
    return best+2*np.sum(tail or [0])*2/n+hold+(3 if k["stage_idx"]>0 else 0), hold, k["stage_idx"], c.log
if __name__=="__main__":
    DL=[0,7,23]
    out=sys.argv[1]; budget=float(sys.argv[2]); sig=float(sys.argv[3]) if len(sys.argv)>3 else 1.
    x0=np.zeros(len(K))
    if len(sys.argv)>4: d=json.load(open(sys.argv[4])); d["p"]={**ctl.default(),**d["p"]}; x0=np.array([(d["p"][k]-ctl.P0[k][0])/ctl.P0[k][1] for k in K])
    rng=np.random.default_rng(0); n=len(K); lam=16; mu=8; w=np.log(mu+.5)-np.log(np.arange(1,mu+1)); w/=w.sum(); me=1/(w**2).sum()
    cs=(me+2)/(n+me+5); ds=1+cs; cc=4/(n+4); c1=2/((n+1.3)**2+me); cm=min(1-c1,2*(me-2+1/me)/((n+2)**2+me)); chi=np.sqrt(n)*(1-1/(4*n)); 
    m=x0.copy(); C=np.eye(n); ps=pc=np.zeros(n); t0=time.time(); best=(-1,); g=0
    while time.time()-t0<budget:
        D,B=np.linalg.eigh(C); D=np.sqrt(np.maximum(D,1e-12)); Z=rng.standard_normal((lam,n)); Y=(Z*D)@B.T
        if g==0: Y[0]=0
        fs=[]
        for y in Y:
            p={k:max(0,float(v)) if k in ('kfl','kyh','krl','ktr','dtr') else float(v) for k,v in zip(K,X0+SC*(m+sig*y))}
            for k in ("a_T","b_T","sq_T"): p[k]=max(.05,p[k])
            p["rise_T"]=max(.5,p["rise_T"]); p["gain"]=max(.2,p["gain"]); p["hr"]=max(.04,p["hr"]); p["kld"]=min(.3,max(.01,p["kld"]))
            rs=[ep(p,T=6.5+.01*d,delay=d) for d in DL]; f=(float(np.mean([a[0] for a in rs])+min(a[0] for a in rs)),min(a[1] for a in rs),min(a[2] for a in rs),rs[0][3]); fs.append(f[0])
            if f[0]>best[0]: best=(f[0],f[1],f[2],f[3],p); json.dump(dict(f=f[0],hold=f[1],stage=f[2],log=f[3],p=p),open(out,"w"))
        o=np.argsort(fs)[::-1][:mu]; yw=w@Y[o]; m=m+sig*yw
        ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*me)*(B@((B.T@yw)/D)); pc=(1-cc)*pc+np.sqrt(cc*(2-cc)*me)*yw
        C=(1-c1-cm)*C+c1*np.outer(pc,pc)+cm*(Y[o].T*w)@Y[o]; sig*=np.exp(min(1,(cs/ds)*(np.linalg.norm(ps)/chi-1))); g+=1
        print(g,f"{time.time()-t0:.0f}s best {best[0]:.3f} hold {best[1]} gen {np.mean(fs):.3f} max {max(fs):.3f} sig {sig:.2f}",best[3],flush=True)
        
