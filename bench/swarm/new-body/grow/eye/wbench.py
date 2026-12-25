"""The wrist cameras through Eye itself, as the robot runs it: share of parts found and placed, on pictures taken with render.py.
  python wbench.py PICTURES WEIGHTS.npz...      parts in the picture, not hidden, within 0.6 m; found: right kind within 3 cm"""
import os; os.environ["OPENBLAS_NUM_THREADS"]="1"
import sys,json,numpy as np,eye as E
from pathlib import Path
from multiprocessing import Pool
CLASSES = E.KINDS; E.FIXED = os.environ.get('OLD') is None
def one(a):
    d,w=a; e=E.Eye(w,threaded=False,lidar=False); im=np.load(d/'wrist.npy',mmap_mode='r'); dz=np.load(d/'wristz.npy',mmap_mode='r'); L=np.load(d/'labels.npz'); lab,pose=L['wrist'],L['wrist_pose']; out=[]
    H,W=E.SIZE['wrist']; f=E.FOCAL['wrist']
    for i in range(len(im)):
        h,wd=im[i].shape[:2]; y0,x0=(H-h)//2,(W-wd)//2
        img=np.full((H,W,3),127,np.uint8); img[y0:y0+h,x0:x0+wd]=im[i]
        d2=dz[i]/5000.; big=np.pad(d2,1,mode='edge'); nb=np.stack([np.roll(big,(p,q),(0,1))[1:-1,1:-1] for p in(-1,0,1) for q in(-1,0,1)]); g=np.random.default_rng(i)
        ok=(d2>.07)&(d2<1.0)&(nb.max(0)-nb.min(0)<.02+.1*d2); d2=d2+g.normal(size=d2.shape)*(.0005+.02*d2*d2)            # the wrist sensor, as in train.py
        z=np.zeros((H//2,W//2)); z[y0//2:y0//2+d2.shape[0],x0//2:x0//2+d2.shape[1]]=np.where(ok,d2,0)
        n=(z>0)*4.; sw=np.where(z>0,4/np.maximum(z,.03),0); sw,n=(a.reshape(H//4,2,W//4,2).sum((1,3))/(4 if E.FIXED else 1) for a in (sw,n))
        ex,ref=E.extras(sw,n,pose[i][6:9],pose[i][11],'wrist'); heat,reg=e.net['wrist']((img.astype(np.float32)/255-.45)/.27,ex)
        th=np.atleast_2d(e.threshold)[-1]; got=[]
        for c,s,u,v,zz,*_ in E.peaks(heat,reg,ref,float(th.min())):
            if s>=th[c]: got.append((c,(u-W/2)/f*zz,(v-H/2)/f*zz,zz))
        got=np.array(got).reshape(-1,4); l=lab[lab[:,0]==i]; P=np.stack([(l[:,2]+x0-W/2)/f*l[:,4],(l[:,3]+y0-H/2)/f*l[:,4],l[:,4]],1)
        for r,p in zip(l,P):
            if r[13-1]>0 and r[4]<.6:
                g=got[got[:,0]==r[1]]; out.append((int(r[1]),1,np.min(np.linalg.norm(g[:,1:]-p,axis=1),initial=9.)))
        for g in got:
            if np.min(np.linalg.norm(P[l[:,1]==g[0]]-g[1:],axis=1),initial=9.)>.06: out.append((int(g[0]),0,9.))
    return w,out,len(im)
if __name__=='__main__':
    D=[p for p in sorted(Path(sys.argv[1]).iterdir()) if (p/'labels.npz').exists() and (len(sys.argv[1])<14 or 1)]
    with Pool(int(os.environ.get('N','3'))) as p: R=p.map(one,[(d,w) for w in sys.argv[2:] for d in D],1)
    print('found / within 1 cm / median mm / false a picture; n =',sum(r[2] for r in R if r[0]==sys.argv[2]))
    print(' '*22,*[f"{w:26s}" for w in sys.argv[2:]])
    for c,k in enumerate(CLASSES):
        row=[]
        for w in sys.argv[2:]:
            a=np.array([x for q,o,_ in R if q==w for x in o if x[0]==c]).reshape(-1,3); N=sum(r[2] for r in R if r[0]==w); t=a[a[:,1]==1,2]; g=t[t<.03]
            row.append(f"{np.mean(t<.03) if len(t) else 0:.2f} {np.mean(t<.01) if len(t) else 0:.2f} {1e3*np.median(g) if len(g) else 0:4.1f} {(a[:,1]==0).sum()/N:.2f}    ")
        print(f"{k:17s}{len(t):4d} ",*[f"{x:26s}" for x in row])
