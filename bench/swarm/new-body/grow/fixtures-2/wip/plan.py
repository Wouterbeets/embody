"""Offline: which arm posture carries the hand through the whole door motion without touching the body or the kitchen?"""
import sys, numpy as np, mujoco, arms, overhead
from scene import Scene
from bench import door_info, counter_front
np.set_printoptions(precision=2,suppress=True,linewidth=200)
T=arms.Tree(); lo,hi=T.lo+.05,T.hi-.05; lo[23],hi[23]=-1.7,-.08; hi[25]=1.25
ids=np.arange(22,29)
def ik(q,p,R,tool,P,Rp,rw=.3,it=60,rest=None):
    for k in range(it):
        s=T.solve(q,P,Rp); O,W=s.O[28],s.R[28]; tip=O+W@tool; e=np.r_[np.clip(p-tip,-.1,.1), np.clip(rw*arms.rot_log(R@W.T),-.2,.2)]
        if np.linalg.norm(p-tip)<.001 and np.linalg.norm(e[3:])<.01: break
        J=T.jac(s,ids,tip); J[3:]*=rw; A=np.linalg.inv(J@J.T+3e-4*np.eye(6)); dq=J.T@(A@e)
        q[ids]=np.clip(q[ids]+np.clip(dq,-.15,.15),lo[ids],hi[ids])
    return q,np.linalg.norm(p-tip)
def UPS(nm,up): return {"pre":up,"und":up,"arc":up+(float(nm[3:])*.4 if nm[:3]=="arc" else 0)}.get(nm[:3],up+.3)
def main(L,seed,ups,ys,wp,n=40):
    rng=np.random.default_rng(seed); s=Scene("OpenCabinet",L); h=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in h],0)[:2],h[0]["yaw"]); lv=[l for l in overhead.cabinet_leaves([f.local(k["p"]) for k in h],h[0]["hinge"]) if l.sign>0][0]
    j=s.doors[-1]; tool=np.array(overhead.INDEX); best=[]
    Rp=arms.yaw_mat(f.yaw); 
    def hits(q,P,ang):
        d,m=s.d,s.m; d.qpos[s.bq:s.bq+3]=P; d.qpos[s.bq+3:s.bq+7]=np.cos(f.yaw/2),0,0,np.sin(f.yaw/2); full=np.r_[q,overhead.BLADE]; 
        lq=q[ids]*np.array((1,-1,-1,1,-1,1,-1)); full[15:22]=lq; d.qpos[s.qa]=full; d.qpos[m.jnt_qposadr[j]]=ang; mujoco.mj_fwdPosition(m,d); out=[]
        for c in range(d.ncon):
            a,b=d.contact.geom[c]
            if not(s.robot[a] or s.robot[b]) or a in s.feet or b in s.feet or d.contact.dist[c]>-.002: continue
            na,nb=m.body(m.geom_bodyid[a]).name[-22:],(m.geom(b).name[-22:] if not s.robot[b] else m.body(m.geom_bodyid[b]).name[-22:])
            if "thumb" in na and "wrist_yaw" in nb or "thumb" in nb and "wrist_yaw" in na: continue
            out.append((na,nb,round(d.contact.dist[c]*1000)))
        return out
    path=[("pre",lv.at(lv.width-.10,0,up=-.10)+(0,-.10,0),0,0),("under",lv.at(lv.width-.10,0,.02,-.025),0,0)]
    path+=[("arc%.1f"%a,lv.at(lv.width-.10,a,.012,-.012),a,.3*a/.75) for a in (0,.2,.4,.6,.75)]
    path+=[("drop",lv.at(lv.width-.10,.75,0,-.05),.8,.3),("behind",lv.at(.30,.3,0,-.03),.84,.2),("rise",lv.at(.30,.3,0,.05),.84,.2)]
    path+=[("out%.1f"%a,lv.at(.30-.05*(a-.3)/1.38,a,.012,.05),a,.2+.5*(a-.3)/1.38) for a in (.6,.9,1.2,1.5)]
    for up in ups:
      for y in ys:
        P=f.world((0,y,.76))
        for k in range(n):
            q=np.zeros(29); q[:12]=(-.3,0,0,.62,-.32,0)*2; q[13]=0; q[14]=wp; q[ids]=rng.uniform(lo[ids],hi[ids]); q[22]=rng.uniform(-2.5,0); q[23]=rng.uniform(-1,-.1)
            errs,bad,qs,step=[],[],[],0
            for i,(nm,p,ang,out) in enumerate(path):
                q0=q.copy(); q,e=ik(q,f.world(p),f.hand("r",UPS(nm,up),out),tool,P,Rp,it=150 if i==0 else 60)
                if i==0 and e>.01: break
                errs.append(e); qs.append(q[ids].copy()); b=hits(q,P,ang); bad+= [(nm,)+x for x in b if not (nm[:3] in ("out","arc") and "door" in x[0]+x[1])]
                if i: step=max(step,np.abs(q-q0).max())
            if len(errs)<len(path): continue
            m_=min(np.minimum(np.array(qs)-lo[ids],hi[ids]-np.array(qs)).min(0)); score=100*sum(max(0,e-.004) for e in errs)+len(bad)+max(0,step-1.0)*3
            best.append((score,up,y,round(max(errs)*1000),len(bad),round(step,2),qs,bad))
    best.sort(key=lambda b:b[0]); seen=0
    for b in best[:3]: print(L,"wp",wp,"score %.1f up %.1f y %.2f err %dmm hits %d step %.2f"%b[:6]); print("  ",*[(p[0],q) for p,q in zip(path,b[6])][:3],"\n  ",b[6][-1],"\n  ",b[7][:6],flush=True)
if __name__=="__main__": main(int(sys.argv[1]),int(sys.argv[2]),eval(sys.argv[3]),eval(sys.argv[4]),float(sys.argv[5]))
