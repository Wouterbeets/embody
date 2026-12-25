import json
from math import sin, cos, atan2, pi, hypot
W=[132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864]
P=dict(rate=0.65,kst=1.5,voff=0.0,w9=0.05,vslow=0.45,rmax=0.95,fast=0.12,ff=0.1,yk=2.0,yd=0.15,ym=0.3,sk=3.0,sd=0.2,yc=0.0,yt=0.13,aq=0.6,ak=3.0,over=3.0)
D=pi/180
JN=[a+b for a in ('l_','r_') for b in ('hip_yaw','hip_roll','hip_pitch','knee','ankle_pitch','ankle_roll')]
def norm(s):
    """bring any known telemetry format to the flat one"""
    if 'q' in s: return s
    st=str(s.get('state','ok')).lower(); o={'t':s.get('seq',0),'status':'ok' if st=='ok' else 'down'}
    f=s['feet']
    if 'base' in s:
        b=s['base']; o['x'],o['y'],o['z']=b['pos']; o['vx'],o['vy'],o['vz']=b['vel']
        o['roll'],o['pitch'],o['yaw']=b['rpy']; o['wx'],o['wy'],o['wz']=b['gyro']
        o['q']=s['joints']['pos']; o['dq']=s['joints']['vel']; o['contact']=[int(f['L']),int(f['R'])]; o['goal']=s['nav']['goal']
    else:
        i=s['imu']; d=s['odom']; j=s['joints']
        o['roll'],o['pitch'],o['yaw']=i['roll_deg']*D,i['pitch_deg']*D,i['yaw_deg']*D
        o['wx'],o['wy'],o['wz']=[a*D for a in i['gyro_dps']]
        o['x'],o['y'],o['z']=d['x_m'],d['y_m'],d['z_m']; o['vx'],o['vy'],o['vz']=d['v_mps']
        o['q']=[j[k]['pos_deg']*D for k in JN]; o['dq']=[j[k]['vel_dps']*D for k in JN]
        o['contact']=[int(f['left']),int(f['right'])]; o['goal']=s['nav']['waypoint']
    return o
def wrap(a): return (a+pi)%(2*pi)-pi
def cl(v,a): return a if v>a else (-a if v<-a else v)

class Controller:
    def __init__(self):
        self.note=None; self.n=0; self.falls=0
        self.psi=0.0; self.bp=self.br=0.0; self.first=1; self.up=0
        self.reset()
    def reset(self):
        self.tick=0; self.tp=0; self.sw=1; self.walking=False; self.vf=self.lf=0.0; self.xtd=self.ytd=0.0
        self.fresh=True; self.cx=self.cy=0.0; self.rate=0.0; self.slow=0.0; self.lp=0.0; self.esc=False
    def act(self,s):
        self.n+=1
        try: s=norm(s)
        except Exception:
            self.note=json.dumps(s)[:1900]
            return [0.]*12
        if s.get('status')!='ok':
            if self.up:
                if self.up<3500: self.first=1-self.first   # fell soon after getting up: lead with the other leg
                self.up=0
            self.reset(); self.note='down'; return [0.]*12
        return self.walk(s)
    def walk(self,s):
        x,y,z=s['x'],s['y'],s['z']; roll,pitch=s['roll'],s['pitch']
        wx,wy,wz=s['wx'],s['wy'],s['wz']; vx,vy=s['vx'],s['vy']; q=s['q']; dq=s['dq']; c=s['contact']; g=s['goal']
        yaw0=s['yaw']
        if self.fresh: self.psi=yaw0; self.fresh=False
        brg=atan2(g[1]-y,g[0]-x); dist=hypot(g[1]-y,g[0]-x)
        self.cx+=(vx-self.cx)*0.005; self.cy+=(vy-self.cy)*0.005   # course over about one step
        spd=hypot(self.cx,self.cy)
        w=cl(max(0.,(spd-0.4)/0.6),1.0)
        e0=wrap(brg-self.psi); err=wrap(e0-w*wrap(atan2(self.cy,self.cx)-self.psi)) if w>0 else e0
        if abs(e0)>2.2: err=e0
        self.tick+=1; self.up+=1
        # tilt bias: while the stance foot is flat, trunk tilt must equal minus the leg angles
        if self.walking:
            o=6*(1-self.sw)
            if 15<=self.tp<40 and c[1-self.sw]:
                self.bp+=0.01*cl(pitch+q[o+2]+q[o+3]+q[o+4]-0.06-self.bp,0.12)
                self.br+=0.01*cl(roll+q[o+1]+q[o+5]-self.br,0.08)
        elif self.tick>50 and c[0] and c[1]:
            self.bp+=0.02*cl(pitch+(q[2]+q[3]+q[4]+q[8]+q[9]+q[10])/2-self.bp,0.12)
            self.br+=0.02*cl(roll+(q[1]+q[5]+q[7]+q[11])/2-self.br,0.08)
        self.bp=cl(self.bp,0.2); self.br=cl(self.br,0.15)
        if abs(self.bp)>0.025: pitch-=self.bp-cl(self.bp,0.025)*0.5
        if abs(self.br)>0.015: roll-=self.br-cl(self.br,0.015)*0.5
        if self.walking:
            self.lp+=(-sin(self.psi)*vx+cos(self.psi)*vy-self.lp)*0.02
            rt=min(P['rmax'],P['rate']*1.6/max(spd,0.8))
            lim=rt*cl(max(0.,(self.tick-W[22]-150)/400),1.0)
            r=cl(err*P['kst'],lim)
            if w>0.5:   # waypoint inside the turning circle: walk on straight until it is outside
                R=min(spd,1.35)/0.7; a=abs(err); rc=hypot(dist*cos(a),dist*sin(a)-R)
                if rc<R-0.85: self.esc=True
                elif rc>R-0.3: self.esc=False
                if self.esc and a>0.3: r=0.0
            else: self.esc=False
            self.rate+=(r-self.rate)*0.01
            lag=wrap(self.psi-yaw0)*(1 if self.rate>0 else -1)
            if lag>0.2: self.rate*=max(0.0,1-(lag-0.2)*0.02)   # let the body catch up
            self.psi=wrap(self.psi+self.rate/500)
            off=wrap(yaw0-self.psi)     # knocked far off heading: go on from where the body faces
            if abs(off)>0.35: self.psi=wrap(self.psi+4.0*(off-cl(off,0.35))/500)
            # too sharp for the turning circle: slow down
            self.slow+=((0.0 if self.esc else P['vslow'])*min(1.,max(0.,abs(err)-0.6)/0.5)-self.slow)*0.004
        yaw=wrap(yaw0-self.psi)
        cy,sy=cos(yaw0),sin(yaw0)
        fv0=cy*vx+sy*vy-W[34]*wy+P['voff']+self.slow; lv0=-sy*vx+cy*vy+W[34]*wx
        self.vf+=(fv0-self.vf)*W[32]; self.lf+=(lv0-self.lf)*W[32]; fv,lv=self.vf,self.lf
        u=[0.]*12
        if not self.walking:
            qd=(0,0,-0.26,0.54,-0.25,0)*2
            for i in range(12): u[i]=8*(qd[i]-q[i])-0.1*dq[i]
            for o in (0,6):
                u[o+2]+=1.35*pitch; u[o+1]+=3.2*roll-0.1*wx
                u[o+4]+=13.9*pitch+0.54*wy+5*(cy*vx+sy*vy); u[o+5]+=-0.56*roll+0.77*wx-0.72*(-sy*vx+cy*vy)
            if self.tick>=W[22]: self.walking=True; self.tp=0; self.sw=self.first; self.xtd=x; self.ytd=y
        else:
            self.tp+=1; tp=self.tp; sw=self.sw
            st=1-sw; so=6*sw; to=6*st; side=1 if sw==0 else -1
            T=W[0]; ph=min(tp/T,1)
            cp,sp=cos(self.psi),sin(self.psi); dx,dy=x-self.xtd,y-self.ytd
            d=cp*dx+sp*dy; dl=-sp*dx+cp*dy
            phid=W[1]+W[4]*d+W[2]*(fv-W[3])+P['fast']*max(0.,fv-1.95)
            psid=side*W[8]+W[26]*dl+P['w9']*self.lp-P['ff']*self.rate*max(0.,fv)
            hp=-phid-pitch; hr=psid-roll
            kn=W[5] if ph<W[7] else W[6]
            ka=-(pitch+q[so+2]+q[so+3]); kar=-(roll+q[so+1])
            for j,r,kp,kd in ((0,cl(P['yt']*self.rate-yaw,0.3),P['sk'],P['sd']),(1,hr,W[16],W[17]),(2,hp,W[16],W[17]),(3,kn,W[16],W[17]),(4,ka,W[20],W[21]),(5,kar,W[20],W[21])):
                u[so+j]=kp*(r-q[so+j])-kd*dq[so+j]
            u[to+2]=W[11]*(pitch-W[10])+W[12]*wy-W[27]*u[so+2]
            u[to+1]=W[13]*roll+W[14]*wx-W[27]*u[so+1]
            u[to]=P['yk']*yaw+P['yd']*(wz-self.rate)-P['yc']*cl(u[so],1.0)
            u[to+3]=W[18]*(W[15]-q[to+3])-W[19]*dq[to+3]+W[35]+W[36]*(z-W[37])
            u[to+4]=W[29]*min(fv-W[3],1.05)+W[30]*pitch-W[21]*dq[to+4]
            u[to]=cl(u[to],P['ym']+0.5*min(0.6,max(0.,abs(yaw)-0.3)))
            a4=q[to+4]
            if a4>P['aq']: u[to+4]-=P['ak']*(a4-P['aq'])
            if a4>0.35: u[to]*=max(0.25,1-1.5*(a4-0.35))   # on tiptoe the foot cannot hold yaw torque
            if tp>T: u[to+3]+=P['over']*(tp/T-1)          # overdue touchdown: sink
            u[to+5]=W[31]*roll-W[21]*dq[to+5]
            if (tp>W[24]*T and c[sw]) or tp>1.6*T:
                self.xtd,self.ytd=x,y; self.sw=st; self.tp=0
        self.note=[round(v,3) for v in (self.psi,err,dist,fv,lv,self.sw,self.tp,self.bp,self.br)]
        return [cl(v,1.0) for v in u]
