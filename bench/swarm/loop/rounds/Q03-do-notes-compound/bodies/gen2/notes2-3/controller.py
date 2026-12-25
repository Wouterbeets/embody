import math, os, subprocess, tempfile, ctypes
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__))
def _build():
    src=os.path.join(HERE,'dyn.c')
    for d in (HERE,tempfile.gettempdir()):
        so=os.path.join(d,'dyn_%d.so'%os.getpid())
        try:
            subprocess.run(['cc','-O3','-ffast-math','-shared','-fPIC',src,'-o',so,'-lm'],check=True,capture_output=True)
            lib=ctypes.CDLL(so)
            try: os.unlink(so)
            except OSError: pass
            return lib
        except Exception as e: err=e
    raise err
_f=_build().dyn; _f.restype=None; _f.argtypes=[ctypes.c_void_p]*16
def dyn(p,R,v,w,q,dq,par):
    I=[np.ascontiguousarray(a,dtype=float) for a in (p,R,v,w,q,dq,par)]
    M=np.empty((18,18));h=np.empty(18);J=np.empty((2,6,18));Jd=np.empty((2,6));fp=np.empty((2,3));fR=np.empty((2,3,3));fv=np.empty((2,6));cm=np.empty(10);hip=np.empty((2,3))
    _f(*[a.ctypes.data for a in I+[M,h,J,Jd,fp,fR,fv,cm,hip]])
    return dict(M=M,h=h,Jf=J,Jd=Jd,fp=fp,fR=fR,fv=fv,com=cm[:3],comv=cm[3:6],Lc=cm[6:9],mass=cm[9],hip=hip)
LIM=np.array([90,140,180,180,110,80.]*2)
QLO=np.radians([-25,-28,-75,-5,-45,-25.]*2); QHI=np.radians([25,28,55,115,45,25.]*2)
NAMES=[s+n for s in('l_','r_') for n in('hip_yaw','hip_roll','hip_pitch','knee','ankle_pitch','ankle_roll')]
D2R=math.pi/180; DT=.002
def wrap(a): return (a+math.pi)%(2*math.pi)-math.pi
def clip(x,a,b): return a if x<a else b if x>b else x
def Rz(a): c,s=math.cos(a),math.sin(a); return np.array([[c,-s,0],[s,c,0],[0,0,1]])
def Rrpy(r,p,y):
    cr,sr,cp,sp=math.cos(r),math.sin(r),math.cos(p),math.sin(p)
    return Rz(y)@np.array([[cp,sp*sr,sp*cr],[0,cr,-sr],[-sp,cp*sr,cp*cr]])
def rverr(Rd,R):
    E=Rd@R.T; return .5*np.array([E[2,1]-E[1,2],E[0,2]-E[2,0],E[1,0]-E[0,1]])
def parse(s):
    if 'q' in s and 'roll' in s:
        return (s['t'],np.array([s['x'],s['y'],s['z']]),np.array([s['vx'],s['vy'],s['vz']]),[s['roll'],s['pitch'],s['yaw']],np.array([s['wx'],s['wy'],s['wz']]),
          np.array(s['q'],float),np.array(s['dq'],float),s['contact'],s['goal'],str(s.get('status','ok')).lower()!='down')
    up=str(s.get('state',s.get('status','ok'))).lower()!='down'
    if 'base' in s:
        b=s['base'];f=s['feet'];return (s['seq'],np.array(b['pos'],float),np.array(b['vel'],float),list(b['rpy']),np.array(b['gyro'],float),
          np.array(s['joints']['pos'],float),np.array(s['joints']['vel'],float),[f['L'],f['R']],s['nav']['goal'],up)
    i=s['imu'];o=s['odom'];f=s['feet'];j=s['joints']
    return (s['seq'],np.array([o['x_m'],o['y_m'],o['z_m']],float),np.array(o['v_mps'],float),[i['roll_deg']*D2R,i['pitch_deg']*D2R,i['yaw_deg']*D2R],np.array(i['gyro_dps'],float)*D2R,
      np.array([j[n]['pos_deg'] for n in NAMES],float)*D2R,np.array([j[n]['vel_dps'] for n in NAMES],float)*D2R,[f['left'],f['right']],s['nav']['waypoint'],up)

class P: pass
class Controller:
    # tunables
    VMAX=1.72; T=.30; ZREF=.82; W=.205; CLR=.075; ACC=.95; YR=.65
    PAR=(31.,0.,0.,.20,1.1,1.0,.4)
    def __init__(s):
        s.par=np.array(s.PAR); s.off=np.zeros(2); s.integ=None; s.dbuf=[]
        s.short=np.zeros(2); s.jumps=0; s.kn=np.ones(2); s.mx=0.; s.err=np.zeros(2); s.tw=0.; s.note=[]; s.falls=0; s.vi=np.zeros(2); s.hist=[]; s.w=None; s.cmd=np.zeros(12)
        s.reset()
    def reset(s):
        s.mode='init'; s.t0=0; s.w=None
    def tilt(s,rpy,g):
        r,p=rpy[0],rpy[1]
        if s.integ is None: s.integ=np.array([r,p]); s.dbuf=[]
        pt=s.integ[1]; rd=g[0]+math.tan(clip(pt,-1.2,1.2))*(math.sin(r)*g[1]+math.cos(r)*g[2]); pd=math.cos(r)*g[1]-math.sin(r)*g[2]
        s.integ+=np.array([rd,pd])*DT
        b=s.dbuf; b.append(np.array([r,p])-s.integ)
        if len(b)>50: b.pop(0)
        if len(b)==50:
            n=np.mean(b[35:],0); o=np.mean(b[:15],0); d=n-o
            if np.abs(d).max()>.025 and s.jumps<1 and np.abs(o).max()<.03 and s.tw>.6 and abs(r)<.35 and abs(p)<.35:
                n=np.mean(b[44:],0) if np.abs(np.mean(b[44:],0)-np.mean(b[35:40],0)).max()<.008 else None
                if n is not None:
                    s.off+=n-o; s.jumps+=1; s.dbuf=[]; s.integ=np.array([r,p])
        return r-s.off[0],p-s.off[1]
    def act(s,state):
        tick,p,v,rpy,g,q,dq,con,goal,up=parse(state)
        if not up:
            if s.mode!='down': s.falls+=1
            s.mode='down'; s.integ=None; s.note=['down']; return [0.]*12
        if s.mode=='down': s.reset()
        r,pt=s.tilt(rpy,g); yaw=rpy[2]
        R=Rrpy(r,pt,yaw); w=R@g
        d=dyn(p,R,v,w,q,dq,s.par)
        goal=np.array(goal,float)
        if s.mode=='init':
            s.mode='walk'; s.tw=0.; s.psi=yaw; s.vc=np.zeros(2); s.zr=p[2]; s.pr=0.
            left=wrap(math.atan2(goal[1]-p[1],goal[0]-p[0])-yaw)>0
            s.newstep(1 if left else 0,d); s.cop=np.zeros(2)   # swing the leg on the goal's side
        s.tw+=DT; s.ts+=DT
        st,sw=s.st,1-s.st
        # ---- navigation
        dg=goal-p[:2]; dist=math.hypot(*dg); br=math.atan2(dg[1],dg[0]); e=wrap(br-s.psi)
        rate=clip(2.5*e,-s.YR,s.YR)*clip(1.6-3*abs(wrap(s.psi-yaw)),.0,1.)
        if s.tw<.5: rate*=s.tw/.5
        s.psi=wrap(s.psi+rate*DT); s.rate=rate
        if s.tw>.3:
            V=min(s.VMAX-min(.08*s.falls,.3)-(.12 if s.kn.max()>1.35 else 0.),.5+s.ACC*s.tw)*clip(1.25-.75*abs(e),.35,1.)
            hd=s.psi+clip(e,-.35,.35)
            dv=V*np.array([math.cos(hd),math.sin(hd)])-s.vc; n=math.hypot(*dv); m=2.0*DT
            s.vc+=dv*min(1,m/(n+1e-9))
        # ---- pendulum state about the stance foot
        S=d['fp'][st]; c=d['com']; m=d['mass']; H=c[2]; rel=c-S; rel[2]=H
        L=d['Lc']+m*np.cross(rel,d['comv'])
        om=math.sqrt(9.81/H); ve=np.array([L[1],-L[0]])/(m*H)
        xi=rel[:2]+ve/om
        T=s.Ts; Tr=max(T-s.ts,0.); E=math.exp(om*Tr); ET=math.exp(om*s.T)
        side=1. if sw==0 else -1.          # direction from stance to swing
        psl=s.psi+rate*Tr; ey=np.array([-math.sin(psl),math.cos(psl)]); ex=np.array([ey[1],-ey[0]])
        cv=d['comv'][:2]; dv=s.vc-cv
        if s.tw>3.5 and abs(e)<.3: s.vi+=np.clip(dv,-.4,.4)*.4*DT
        else: s.vi*=1-DT
        s.vi=np.clip(s.vi,-.2,.2)
        vc=s.vc+s.vi
        b=vc*s.T/(ET-1)-ey*side*s.W/(1+ET)
        dd=s.vc*s.T+ey*side*s.W+b
        Ex=max(E,1.12)
        cp=(xi*Ex-dd)/(Ex-1)
        Rf3=d['fR'][st]; Rf=Rf3; fx=Rf[:2,0]; fy=Rf[:2,1]
        cl=np.array([clip(cp@fx,-.05,.11),clip(cp@fy,-.035,.035)])
        s.cop+=np.clip(cl-s.cop,-.006,.006)
        cop=s.cop[0]*fx+s.cop[1]*fy
        xe=cop+(xi-cop)*E
        ft=xe-b
        # clamp
        lx,ly=ft@ex,(ft@ey)*side
        ly=clip(ly,.15 if s.ts>.5*T else .185,.48)
        ch=math.cosh(om*Tr); sh=math.sinh(om*Tr); ce=(cop+(rel[:2]-cop)*ch+ve/om*sh)
        cx=ce@ex
        lx=clip(lx,cx-.38,cx+.38)
        ft=S[:2]+lx*ex+ly*side*ey
        # ---- swing reference
        Trs=max(.97*T-s.ts,.03)
        a=6*(ft-s.sx)/Trs**2-4*s.sv/Trs; na=math.hypot(*a)
        if na>110: a*=110/na
        s.sx+=s.sv*DT+.5*a*DT*DT; s.sv+=a*DT
        zf=lambda t:s.zprof(t)
        z0,z1,z2=zf(s.ts-DT*2),zf(s.ts),zf(s.ts+DT*2)
        xr=np.array([s.sx[0],s.sx[1],z1]); vr=np.array([s.sv[0],s.sv[1],(z2-z0)/(4*DT)]); ar=np.array([a[0],a[1],(z2-2*z1+z0)/(4*DT*DT)])
        fpw,fv=d['fp'][sw],d['fv'][sw]
        asw=np.empty(6); asw[:3]=ar+700*(xr-fpw)+45*(vr-fv[:3])
        asw[3:]=700*np.clip(rverr(Rz(yaw+clip(wrap(psl-yaw),-.3,.3)),d['fR'][sw]),-.25,.25)-45*fv[3:]
        # ---- trunk
        s.pr=.0
        al=180*rverr(Rrpy(0,s.pr,s.psi),R)-24*w; ey_=clip(wrap(s.psi-yaw),-.3,.3); al[2]=100*ey_+18*(rate-w[2])
        s.zr+=clip(s.ZREF-s.zr,-.3*DT,.3*DT)
        az=clip(140*(s.zr-p[2])-20*v[2]+s.short.min(),-6,14)
        # ---- solve: qdd(18) F(6)
        A=np.zeros((24,24)); B=np.zeros((24,2)); M=d['M'];h=d['h'];Jc=d['Jf'][st];Js=d['Jf'][sw]
        A[:6,:18]=M[:6]/50; A[:6,18:]=-Jc[:,:6].T/50; B[:6,0]=-h[:6]/50
        A[6:12,:18]=Jc; B[6:12,0]=-d['Jd'][st]
        A[12:15,3:6]=np.eye(3); B[12:15,0]=al
        A[15,2]=1; B[15,0]=az
        A[16:22,:18]=Js; B[16:22,0]=-d['Jd'][sw]; B[16:22,1]=asw
        A[22,21]=.02; A[22,20]=-.02*cop[1]; A[23,22]=.02; A[23,20]=.02*cop[0]
        x=s.solve(A,B)
        F=x[18:,0]+x[18:,1]
        if F[2]<60: A[15]=0; A[15,20]=.02; B[15]=0; B[15,0]=1.2; x=s.solve(A,B); F=x[18:,0]+x[18:,1]
        cap=s.CAP*max(F[2],50); m0,m1=x[23,0],x[23,1]; s.my=1.
        if abs(F[5])>cap and abs(F[5])>abs(m0):
            s.my=clip((math.copysign(cap,F[5])-m0)/m1,.35,1.); B[16:22,1]*=s.my; x[:,1]*=s.my; F=x[18:,0]+x[18:,1]
        if abs(F[5])>cap:
            A[14]=0; A[14,23]=.02; B[14]=0; B[14,0]=.02*math.copysign(cap,F[5]); x=s.solve(A,B)
        tt=M[6:]@x[:18]-Jc[:,6:].T@x[18:]
        tb=tt[:,0]+h[6:]+1.8*dq; ts=tt[:,1]
        lim=LIM.copy(); lim[3]/=s.kn[0]; lim[9]/=s.kn[1]
        sc=1.
        for i in range(12):
            u=tb[i]+ts[i]; l=lim[i]
            if abs(u)>l and abs(u)>abs(tb[i]):
                k=(math.copysign(l,u)-tb[i])/ts[i] if abs(ts[i])>1e-6 else 1; sc=min(sc,clip(k,.25,1))
        tau=tb+sc*ts
        # soft joint limits
        tau+=np.where(q>QHI-.03,-300*(q-QHI+.03),0)+np.where(q<QLO+.03,-300*(q-QLO-.03),0)
        for j in (3,9):
            if q[j]<.08: tau[j]+=500*(.08-q[j])-(8*dq[j] if dq[j]<0 else 0)
        tau[3]*=s.kn[0]; tau[9]*=s.kn[1]
        F=x[18:,0]+sc*x[18:,1]
        if sc*s.my<1: k=.08*(1-sc*s.my); s.sx+=k*(fpw[:2]-s.sx); s.sv+=k*(fv[:2]-s.sv)
        s.F=F; s.sc=min(getattr(s,'sc',1),sc); s.x=x
        # ---- flat-foot tilt check (slow)
        # ---- touchdown
        if s.jumps and .06<s.ts<.22 and con[st]:
            uz=(Rz(-yaw)@Rf3)[:,2]; s.off+=np.clip(np.array([-uz[1],uz[0]]),-.1,.1)*DT/.6
        if abs(r)>.2 or abs(pt)>.25 or abs(wrap(yaw-s.psi))>.3: s.good=False
        # ---- vertical force shortfall per leg (weak knee / payload)
        azp=x[2,0]+sc*x[2,1]
        if s.ts>=.05 and s.v0 is None: s.v0=(v[2],s.ts); s.ia=0.
        if s.v0 is not None: s.vl+=(v[2]-s.vl)*.3; s.ia+=azp*DT
        k=int(tick)%50
        if k%10==0:
            s.hist.append([round(float(z),3) for z in (st,s.ts,*(Rz(-s.psi)[:2,:2]@xi),*(Rz(-s.psi)[:2,:2]@ve),*s.cop,lx,ly,p[2],v[2],r,pt,F[2],F[5],sc,wrap(yaw-s.psi),math.asin(clip(Rf[0,2]*math.cos(yaw)+Rf[1,2]*math.sin(yaw),-1,1)),*(fpw-xr),con[st],con[sw],np.abs(tau[6*st:6*st+6]/LIM[:6]).max(),v[0]*math.cos(s.psi)+v[1]*math.sin(s.psi),*s.off,*s.err,*s.kn,s.mx,s.my,s.vi[1],s.Ts,*(tau/LIM),*(tb/LIM))])
            s.hist=s.hist[-5:]
            s.note=[list(z) for z in s.hist]
        if con[sw] and s.ts>.6*T and s.zprof(s.ts)<.03 or s.ts>T+.15:
            s.adapt(v[2]); s.newstep(sw,d)
        return np.clip(tau/LIM,-1,1).tolist()
    def adapt(s,vz):
        if s.v0 is None or s.ts-s.v0[1]<.08 or s.tw<1.5: return
        e=(s.ia-(vz-s.v0[0]))/(s.ts-s.v0[1])-s.EB
        if abs(e)>12 or not s.good: return
        e=clip(e,-4,4)
        s.err[s.st]+=.4*(e-s.err[s.st]); a,b=s.err
        c=0. if a*b<0 else math.copysign(min(abs(a),abs(b)),a)
        s.mx=clip(s.mx+.5*c,0.,25.); s.par[0]=s.PAR[0]+s.mx
        s.kn[s.st]=clip(s.kn[s.st]+.05*(s.err[s.st]-c),1.,2.3)
    EB=0.; CAP=.13
    def solve(s,A,B):
        At=A.T; N=At@A; N[np.arange(24),np.arange(24)]+=s.reg; return np.linalg.solve(N,At@B)
    reg=np.r_[np.full(18,1e-6),np.full(6,1e-10)]
    def newstep(s,st,d):
        s.st=st; s.ts=0.; s.Ts=s.T; sw=1-st
        s.sx=d['fp'][sw][:2].copy(); s.sv=np.zeros(2); s.z0=clip(d['fp'][sw][2],-.01,.05); s.cop=np.zeros(2); s.good=True; s.v0=None; s.vl=0.; s.ia=0.
    def zprof(s,t):
        T=s.Ts; u=t/T; c=s.CLR; ve=-.25
        if u<.4:
            k=clip(u/.4,0,1); return s.z0+(c-s.z0)*k*k*(3-2*k)
        if u<1.:
            k=(u-.4)/.6; return c*(1-k*k*(3-2*k))+ve*T*.6*(k**3-k*k)
        return ve*(t-T)
