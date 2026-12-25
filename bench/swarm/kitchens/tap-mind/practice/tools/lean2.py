"""lean.py RUN BODY facing Bx By Bz L t0 t1 [t0 t1 ...]: lean of a thin upright pin, fitted to all pictures of each time window.
facing: x|y the world axis pointing INTO the fixture. Lean a: to the right (rad), b: toward the user (rad). Each picture may shift by some pixels (camera error)."""
import sys,json,zlib,base64
import numpy as np
run,body,face=sys.argv[1:4]; B=np.array([float(v) for v in sys.argv[4:7]]); L=float(sys.argv[7]); W=[float(v) for v in sys.argv[8:]]; W=list(zip(W[::2],W[1::2]))
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",); robot_core.RobotModel()
from vision import Camera; from robot_core import Kin
into=np.array([1.,0,0]) if face=='x' else np.array([0,1.,0]); right=np.array([0,-1.,0]) if face=='x' else np.array([1.,0,0]); up=np.array([0,0,1.])
fr={w:[] for w in W}
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    for w in W:
        if w[0]<=s["t"]<=w[1]:
            b=s["body"]; c=Camera(Kin(s["motors"]["q"],b["pelvis_quat"],b["pelvis_pos"])); p=c.project(B)
            if p is None or not(15<p[0]<305 and 15<p[1]<225): continue
            if max(abs(v) for v in b["pelvis_angvel"])>1.0: continue
            im=np.frombuffer(zlib.decompress(base64.b64decode(s["frame"])),np.uint8).reshape(240,320,3).astype(float)
            g=(im[...,2]+4)/(im[...,0]+4); fr[w].append((s["t"],c,g))
def samp(g,u,v):
    u=np.clip(u-.0,0,318.99); v=np.clip(v-.0,0,238.99); i=u.astype(int); j=v.astype(int); a=u-i; b=v-j
    return g[j,i]*(1-a)*(1-b)+g[j,i+1]*a*(1-b)+g[j+1,i]*(1-a)*b+g[j+1,i+1]*a*b
A=np.arange(-.3,.6,.03); Bb=np.array([float(v) for v in __import__("os").environ.get("BB","0").split(",")]); off=[(x,y) for x in np.arange(-2,2.1,.5) for y in np.arange(-2,2.1,.5)]
k=np.linspace(.2,.95,9)
for w in W:
    tot=np.zeros((len(A),len(Bb))); used=0; tops=[]
    for t,c,g in fr[w]:
        S=np.full(tot.shape,-9.)
        for i,a in enumerate(A):
            for j,b in enumerate(Bb):
                d=np.sin(a)*right-np.sin(b)*np.cos(a)*into+np.cos(a)*np.cos(b)*up
                p0=np.array(c.project(B)[:2]); p1=np.array(c.project(B+L*d)[:2]); v=p1-p0; n=np.hypot(*v)
                if n<2: continue
                nn=np.array([-v[1],v[0]])/n; q=p0+np.outer(k,v); e=p0+np.outer([1.0+1.5/n,1.0+2.5/n],v)
                for ox,oy in off:
                    o=np.array([ox,oy]); m=samp(g,*(q+o).T)
                    side=np.maximum(samp(g,*(q+o+1.7*nn).T),samp(g,*(q+o-1.7*nn).T))
                    sc=(m-side).mean()+.5*(m.mean()-samp(g,*(e+o).T).mean())-.01*(ox*ox+oy*oy)
                    if sc>S[i,j]: S[i,j]=sc
        i,j=np.unravel_index(S.argmax(),S.shape)
        if S.max()>.12: tot+=S; used+=1; tops.append((round(t,1),round(A[i],2),round(Bb[j],1),round(S.max(),2)))
    if used:
        tot/=used; i,j=np.unravel_index(tot.argmax(),tot.shape); ok=tot>tot.max()-.015
        print(w,"used",used,"of",len(fr[w]),"BEST a %.2f b %.2f score %.3f"%(A[i],Bb[j],tot.max()),"a in",A[ok.any(1)][[0,-1]].round(2),"b in",Bb[ok.any(0)][[0,-1]].round(2)); print("   ",tops[:14])
    else: print(w,"nothing usable",len(fr[w]))
