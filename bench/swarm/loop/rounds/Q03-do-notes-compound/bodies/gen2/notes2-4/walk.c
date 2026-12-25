#include <math.h>
#include <string.h>
typedef double D;
#define G 9.81
enum{P_V,P_T,P_Z,P_LIFT,P_W,P_KPT,P_KDT,P_KPS,P_KDS,P_CZ,P_IXX,P_IYY,P_IZZ,P_MT,P_RATE,P_PREF,P_CX,P_KPZ,P_KDZ,P_ACC,P_KCOP,P_VWEAK,P_CTX,P_LATG,P_KI,P_APEX,P_VF,P_REACH,P_YKP,P_YKD,P_MZ,P_KF,P_SMAX,P_LT,P_TMIN,P_ZW,P_REL,P_VT,P_N};
static D P[64];
void setp(const D*p,int n){memcpy(P,p,n*sizeof(D));}
static D clip(D x,D a,D b){return x<a?a:x>b?b:x;}
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static D dot(const D*a,const D*b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static void mv(const D*R,const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];memcpy(o,t,24);}
static void mtv(const D*R,const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[i]*v[0]+R[3+i]*v[1]+R[6+i]*v[2];memcpy(o,t,24);}
static void mm(const D*A,const D*B,D*C){D t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,t,72);}
static void rot(int ax,D a,D*R){D c=cos(a),s=sin(a);memset(R,0,72);R[0]=R[4]=R[8]=1;
 if(ax==0){R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}else if(ax==1){R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
static const int AX[6]={2,0,1,1,1,0};
static const D LIM[6]={90,140,180,180,110,80};
static int solve(D*A,D*b,int n){ /* gaussian */
 for(int i=0;i<n;i++){int p=i;for(int k=i+1;k<n;k++)if(fabs(A[k*n+i])>fabs(A[p*n+i]))p=k;
  if(fabs(A[p*n+i])<1e-12)return 0;
  if(p!=i){for(int j=0;j<n;j++){D t=A[p*n+j];A[p*n+j]=A[i*n+j];A[i*n+j]=t;}D t=b[p];b[p]=b[i];b[i]=t;}
  for(int k=i+1;k<n;k++){D f=A[k*n+i]/A[i*n+i];for(int j=i;j<n;j++)A[k*n+j]-=f*A[i*n+j];b[k]-=f*b[i];}}
 for(int i=n-1;i>=0;i--){for(int j=i+1;j<n;j++)b[i]-=A[i*n+j]*b[j];b[i]/=A[i*n+i];}return 1;}
/* model state */
typedef struct{D R[9],c[3],v[3],w[3],m,I[3];}Body;
static Body B[7];           /* 0 torso, 1..3 left thigh shin foot, 4..6 right */
static D Ro[9],po[3],vo[3],wo[3];
static D ax_[2][6][3],org[2][6][3],ank[2][3],ankv[2][3],footw[2][3],J[2][36];
static D q[12],dq[12],mt;
static const D HIP[2][3]={{0,.105,-.06},{0,-.105,-.06}};
static const D L2[3]={0,0,-.2},L4[3]={0,0,-.4},FC[3]={.035,0,-.035};
static void kin(void){
 Body*b=B;memcpy(b->R,Ro,72);D ct[3]={P[P_CTX],0,P[P_CZ]},r[3],t[3];mv(Ro,ct,r);
 for(int i=0;i<3;i++)b->c[i]=po[i]+r[i];cr(wo,r,t);for(int i=0;i<3;i++)b->v[i]=vo[i]+t[i];memcpy(b->w,wo,24);
 b->m=mt;b->I[0]=P[P_IXX]*mt/31;b->I[1]=P[P_IYY]*mt/31;b->I[2]=P[P_IZZ]*mt/31;
 for(int l=0;l<2;l++){D R[9],o[3],v[3],w[3],Q[9];memcpy(R,Ro,72);mv(Ro,HIP[l],r);cr(wo,r,t);
  for(int i=0;i<3;i++){o[i]=po[i]+r[i];v[i]=vo[i]+t[i];w[i]=wo[i];}
  for(int j=0;j<6;j++){
   if(j==3||j==4){mv(R,L4,r);cr(w,r,t);for(int i=0;i<3;i++){o[i]+=r[i];v[i]+=t[i];}}
   for(int i=0;i<3;i++){ax_[l][j][i]=R[3*i+AX[j]];org[l][j][i]=o[i];}
   rot(AX[j],q[6*l+j],Q);mm(R,Q,R);for(int i=0;i<3;i++)w[i]+=ax_[l][j][i]*dq[6*l+j];
   int k=j==2?1:j==3?2:j==5?3:0;
   if(k){Body*b=&B[3*l+k];memcpy(b->R,R,72);memcpy(b->w,w,24);mv(R,k==3?FC:L2,r);cr(w,r,t);
    for(int i=0;i<3;i++){b->c[i]=o[i]+r[i];b->v[i]=v[i]+t[i];}
    b->m=k==1?4.5:k==2?3:1.2;D I=k==1?.065:k==2?.042:.004;b->I[0]=I;b->I[1]=k==3?.006:I;b->I[2]=k==3?.007:.008;}
  }
  memcpy(ank[l],o,24);memcpy(ankv[l],v,24);memcpy(footw[l],w,24);
  for(int j=0;j<6;j++){D d[3],c[3];for(int i=0;i<3;i++)d[i]=o[i]-org[l][j][i];cr(ax_[l][j],d,c);
   for(int i=0;i<3;i++){J[l][6*i+j]=c[i];J[l][6*(i+3)+j]=ax_[l][j][i];}}
 }}
static D qdd[12],tau[12],F[3],M[3];
/* ab,alb base accel; fd[l][6]: wanted ankle lin + ang accel; stance leg; cop point p */
static void idyn(const D*ab,const D*alb,D fd[2][6],int st,const D*p){
 D f[7][3],n[7][3],r[3],t[3],u[3];
 for(int l=0;l<2;l++){
  for(int pass=0;pass<2;pass++){
   D a[3],al[3],w[3];mv(Ro,HIP[l],r);cr(alb,r,t);cr(wo,r,u);cr(wo,u,u);
   for(int i=0;i<3;i++){a[i]=ab[i]+t[i]+u[i];al[i]=alb[i];w[i]=wo[i];}
   for(int j=0;j<6;j++){
    if(j==3||j==4){mv(B[3*l+j-2].R,L4,r);cr(al,r,t);cr(w,r,u);cr(w,u,u);for(int i=0;i<3;i++)a[i]+=t[i]+u[i];}
    D d[3];for(int i=0;i<3;i++)d[i]=ax_[l][j][i]*dq[6*l+j];cr(w,d,t);
    for(int i=0;i<3;i++){al[i]+=t[i]+(pass?ax_[l][j][i]*qdd[6*l+j]:0);w[i]+=d[i];}
    int k=j==2?1:j==3?2:j==5?3:0;
    if(k&&pass){Body*b=&B[3*l+k];mv(b->R,k==3?FC:L2,r);cr(al,r,t);cr(w,r,u);cr(w,u,u);
     for(int i=0;i<3;i++)f[3*l+k][i]=b->m*(a[i]+t[i]+u[i]+(i==2?G:0));
     D wl[3],all[3],Iw[3];mtv(b->R,w,wl);mtv(b->R,al,all);for(int i=0;i<3;i++)Iw[i]=b->I[i]*wl[i];cr(wl,Iw,t);
     for(int i=0;i<3;i++)t[i]+=b->I[i]*all[i];mv(b->R,t,n[3*l+k]);}
   }
   if(!pass){D rh[6],A[36];for(int i=0;i<3;i++){rh[i]=fd[l][i]-a[i];rh[i+3]=fd[l][i+3]-al[i];}
    for(int i=0;i<6;i++)for(int j=0;j<6;j++){D s=i==j?2e-4:0;for(int k=0;k<6;k++)s+=J[l][6*i+k]*J[l][6*j+k];A[6*i+j]=s;}
    solve(A,rh,6);for(int j=0;j<6;j++){D s=0;for(int i=0;i<6;i++)s+=J[l][6*i+j]*rh[i];qdd[6*l+j]=clip(s,-1500,1500);}
    if(l!=st){D lo=700*(.25-q[6*l+3])-45*dq[6*l+3];if(qdd[6*l+3]<lo)qdd[6*l+3]=lo;}}
  }}
 {Body*b=B;for(int i=0;i<3;i++)r[i]=b->c[i]-po[i];cr(alb,r,t);cr(wo,r,u);cr(wo,u,u);
  for(int i=0;i<3;i++)f[0][i]=b->m*(ab[i]+t[i]+u[i]+(i==2?G:0));
  D wl[3],all[3],Iw[3];mtv(b->R,wo,wl);mtv(b->R,alb,all);for(int i=0;i<3;i++)Iw[i]=b->I[i]*wl[i];cr(wl,Iw,t);
  for(int i=0;i<3;i++)t[i]+=b->I[i]*all[i];mv(b->R,t,n[0]);}
 for(int i=0;i<3;i++)F[i]=M[i]=0;
 for(int k=0;k<7;k++){for(int i=0;i<3;i++)r[i]=B[k].c[i]-p[i];cr(r,f[k],t);for(int i=0;i<3;i++){F[i]+=f[k][i];M[i]+=t[i]+n[k][i];}}
 for(int l=0;l<2;l++)for(int j=0;j<6;j++){D s[3]={0,0,0};
  for(int k=(j<=2?1:j==3?2:3);k<=3;k++){int b=3*l+k;for(int i=0;i<3;i++)r[i]=B[b].c[i]-org[l][j][i];cr(r,f[b],t);for(int i=0;i<3;i++)s[i]+=t[i]+n[b][i];}
  if(l==st){for(int i=0;i<3;i++)r[i]=p[i]-org[l][j][i];cr(r,F,t);for(int i=0;i<3;i++)s[i]-=t[i];s[2]-=M[2];}
  tau[6*l+j]=dot(ax_[l][j],s)+.08*qdd[6*l+j]+1.8*dq[6*l+j];}
}
/* controller state */
static struct{int on,st,n;D ts,T,psi,rate,v,zr,sd[3],sv[3],sa[3],z0,syaw0,br,bp,hr[16],hp[16];int hn;
 D gk[2],mt,Iv0,Icmd,Iact,tw,rat[2];D x0,y0,vavg,bi,cap,tcap;int falls;D tgt[2];int tick;D lastvz;D dirty;D s0,s1;D yf;D calm;D gl[2];D te;}S;
void reset(int full){D br=S.br,bp=S.bp,g0=S.gk[0],g1=S.gk[1],m=S.mt;int f=S.falls;D s0=S.s0,s1=S.s1;memset(&S,0,sizeof S);
 if(full){S.gk[0]=S.gk[1]=1;S.mt=P[P_MT];}else{S.br=br;S.bp=bp;S.gk[0]=.5*g0+.5;S.gk[1]=.5*g1+.5;S.mt=.5*m+.5*P[P_MT];(void)s0;(void)s1;S.falls=f+1;}}
static void quint(D*x,D*v,D*a,D xf,D T,D dt){ /* one step of the min jerk to (xf,0,0) */
 D d=xf-*x,T2=T*T;D j0=60*d/(T2*T)-36**v/T2-9**a/T;
 /* snap and crackle terms */
 D s0=(-360*d/T+192**v+36**a*T)/(T2*T);
 D c0=(720*d/T-360**v-60**a*T)/(T2*T2);
 if(dt>T)dt=T;
 D nx=*x+*v*dt+*a*dt*dt/2+j0*dt*dt*dt/6,nv=*v+*a*dt+j0*dt*dt/2+s0*dt*dt*dt/6,na=*a+j0*dt+s0*dt*dt/2+c0*dt*dt*dt/6;*x=nx;*v=nv;*a=na;}
static void quart(D*x,D*v,D*a,D xf,D vf,D T,D dt){ /* min jerk, free end acceleration */
 if(dt>T)dt=T;D dp=xf-*x-*v*T-.5**a*T*T,dv=vf-*v-*a*T,T2=T*T,T5=T2*T2*T;
 D al=(320*dp-120*T*dv)/T5,be=(-200*T*dp+72*T2*dv)/T5,ga=(40*T2*dp-12*T2*T*dv)/T5;
 D nx=*x+*v*dt+*a*dt*dt/2+ga*dt*dt*dt/6,nv=*v+*a*dt+ga*dt*dt/2+be*dt*dt*dt/6,na=*a+ga*dt+be*dt*dt/2+al*dt*dt*dt/6;*x=nx;*v=nv;*a=na;}
static void mj(D s,D T,D*x,D*v,D*a){s=clip(s,0,1);*x=s*s*s*(10-15*s+6*s*s);*v=30*s*s*(1-s)*(1-s)/T;*a=60*s*(1-s)*(1-2*s)/(T*T);}
/* in: t x y z vx vy vz roll pitch yaw wx wy wz q12 dq12 cl cr gx gy */
void step(const D*in,D*out,D*dbg){
 const D dt=.002;D roll=in[7],pitch=in[8],yaw=in[9];const D*wb=in+10;memcpy(q,in+13,96);memcpy(dq,in+25,96);
 memcpy(po,in+1,24);memcpy(vo,in+4,24);
 /* tilt jump removal: 16 tick history of reported minus integrated gyro */
 {D rr=roll,pp=pitch;D rd=wb[0]+tan(pp)*(sin(rr)*wb[1]+cos(rr)*wb[2]),pd=cos(rr)*wb[1]-sin(rr)*wb[2];
  static D ir,ip;if(!S.hn){ir=ip=0;}ir+=rd*dt;ip+=pd*dt;D er=rr-ir,ep=pp-ip;
  if(S.hn>=16){D o1=0,o2=0,n1=0,n2=0;for(int k=0;k<6;k++){o1+=S.hr[(S.hn+k)%16]/6;o2+=S.hp[(S.hn+k)%16]/6;}
   for(int k=11;k<16;k++){n1+=S.hr[(S.hn+k)%16]/6;n2+=S.hp[(S.hn+k)%16]/6;}n1+=er/6;n2+=ep/6;
   D d1=n1-o1,d2=n2-o2;static int cool;if(!S.hn)cool=0;if(cool>0)cool--;
   if(!cool&&(fabs(d1)>.022||fabs(d2)>.022)){ /* wait until the window has passed the jump */
     cool=-1;}
   if(cool<0){cool--;if(cool<-7){S.br+=d1;S.bp+=d2;cool=20;}}
  }
  S.hr[S.hn%16]=er;S.hp[S.hn%16]=ep;S.hn++;if(S.hn>1600000)S.hn=1600000;}
 roll-=S.br;pitch-=S.bp;
 {D A[9],C[9];rot(2,yaw,Ro);rot(1,pitch,A);rot(0,roll,C);mm(Ro,A,Ro);mm(Ro,C,Ro);}
 mv(Ro,wb,wo);mt=S.mt;kin();
 D m=0,com[3]={0,0,0},vc[3]={0,0,0};for(int k=0;k<7;k++){m+=B[k].m;for(int i=0;i<3;i++){com[i]+=B[k].m*B[k].c[i];vc[i]+=B[k].m*B[k].v[i];}}
 for(int i=0;i<3;i++){com[i]/=m;vc[i]/=m;}
 int sw;
 if(!S.on){S.on=1;S.psi=yaw;S.v=0;S.zr=po[2];S.st=1;S.T=.22;S.ts=0;S.n=0;S.tcap=0;
  sw=0;memcpy(S.sd,ank[sw],24);memset(S.sv,0,24);memset(S.sa,0,24);S.z0=ank[sw][2];S.x0=po[0];S.y0=po[1];S.lastvz=vo[2];S.te=.95;}
 else{S.ts+=dt;sw=1-S.st;
  int touch=in[37+sw]>.5;
  if((touch&&S.ts>.6*S.T)||S.ts>S.T+.12){
   /* end of step: load learning */
   if(S.dirty>0)S.dirty-=1;if(S.tw>.08&&S.n>3&&S.dirty<=0){D rt=clip((S.Iact+G*S.tw)/(S.Icmd+G*S.tw),.5,1.5);S.rat[S.st]=rt;
    if(S.n>8){D g=1/clip(rt,.65,1.5)-1;S.gl[S.st]=g;D c=S.gl[0]*S.gl[1]<=0?0:fabs(S.gl[0])<fabs(S.gl[1])?S.gl[0]:S.gl[1];S.mt=clip(S.mt*(1+.10*c),26,60);
     D k=S.gk[S.st]*(1+.5*(g-c));S.gk[S.st]=clip(k,1,2.5);
     }}
   if(S.n>0)S.te=clip(S.te+.2*(S.ts/S.T-S.te),.8,1.1);
   D d=hypot(po[0]-S.x0,po[1]-S.y0)/S.ts;S.vavg+=.4*(d-S.vavg);S.x0=po[0];S.y0=po[1];
   if(S.n>6)S.bi=clip(S.bi+P[P_KI]*(S.v-S.vavg),-.04,.04);
   S.st=sw;sw=1-sw;S.ts=0;S.n++;S.T=P[P_T];memcpy(S.sd,ank[sw],24);memset(S.sv,0,24);memset(S.sa,0,24);S.z0=ank[sw][2];
   S.Iact=S.Icmd=S.tw=0;}}
 D s=S.ts/S.T;int st=S.st;S.tcap+=dt;
 /* route */
 D gx=in[39]-po[0],gy=in[40]-po[1],dist=hypot(gx,gy),be=wrap(atan2(gy,gx)-S.psi);
 {D rm=clip(1./fmax(S.v,.3),P[P_RATE],1.1)*clip(S.tcap/2,0,1)*(S.calm>0?.35:1);S.yf+=dt/.3*(wrap(S.psi-yaw)-S.yf);D rw=clip(2.*be,-rm,rm);if(rw*S.yf>0)rw*=clip(1.3-fabs(S.yf)/.3,0,1);S.rate+=clip(rw-S.rate,-4*dt,4*dt);S.psi=wrap(S.psi+S.rate*dt);
  D vm=P[P_VT]+(P[P_V]-P[P_VT])*clip(1.3-fabs(S.rate)/.3-fabs(be)/.5,0,1)*(S.gk[0]>1.5||S.gk[1]>1.5?0:1);if(S.falls)vm-=.1*(S.falls>3?3:S.falls);D wk=S.gk[0]>S.gk[1]?S.gk[0]:S.gk[1];
  if(wk>1.5)vm=fmin(vm,P[P_VWEAK]);
  D a=fabs(be);if(a>.25){D sn=a>1.57?1:sin(a);D vr=P[P_RATE]*fmax(dist-.4,.3)/(2*sn)*(a>1.57?.6:1.1);vm=fmin(vm,fmax(vr,.5));}
  vm=fmin(vm,P[P_LATG]/fmax(fabs(S.rate),.01));
  if(S.calm>0){S.calm-=dt;vm=fmin(vm,1.35);}
  S.v+=clip(vm-S.v,-1.5*dt,P[P_ACC]*dt);
  S.zr+=clip((wk>1.5?P[P_ZW]:P[P_Z])-S.zr,-.25*dt,.25*dt);}
 D cp=cos(S.psi),sp=sin(S.psi);
 /* reference contact point and DCM from momentum about it */
 D fyaw=atan2(B[3*st+3].R[3],B[3*st+3].R[0]),cf=cos(fyaw),sf=sin(fyaw);
 D c[3]={ank[st][0]+cf*P[P_CX],ank[st][1]+sf*P[P_CX],0};
 D H=com[2],om=sqrt(G/H),Lx=0,Ly=0;
 for(int k=0;k<7;k++){D r[3],mvv[3],t[3],wl[3],u[3];for(int i=0;i<3;i++){r[i]=B[k].c[i]-c[i];mvv[i]=B[k].m*B[k].v[i];}cr(r,mvv,t);
  mtv(B[k].R,B[k].w,wl);for(int i=0;i<3;i++)wl[i]*=B[k].I[i];mv(B[k].R,wl,u);Lx+=t[0]+u[0];Ly+=t[1]+u[1];}
 D xi[2]={com[0]-c[0]+Ly/(m*H*om),com[1]-c[1]-Lx/(m*H*om)};
 D T=P[P_T]*S.te,eT=exp(om*T);
 D bx=(S.v*T)/(eT-1)+S.bi,by=P[P_W]/(1+eT);D sg=sw==0?1:-1; /* swing side sign */
 /* quicker steps when the capture point runs ahead */
 if(S.n>1&&s<.5){D fx=fabs(cp*xi[0]+sp*xi[1])*exp(-om*S.ts);D Tw=log((P[P_LT]+fabs(bx))/fmax(fx,.05))/om/S.te;Tw=clip(Tw,fmax(P[P_TMIN],S.ts+.1),P[P_T]);
  if(S.ts<.01)S.T=Tw;else S.T+=clip(Tw-S.T,-.8*dt,.3*dt);s=S.ts/S.T;}
 /* current stance: xi should leave towards the swing side; b in heading frame */
 D b0x=bx,b0y=by*sg;D e=exp(om*S.ts);
 D rx=(cp*b0x-sp*b0y)*e,ry=(sp*b0x+cp*b0y)*e;
 D ex=xi[0]-rx,ey=xi[1]-ry;D pf=clip(P[P_KCOP]*(cf*ex+sf*ey),-.07,.075),pl=clip(P[P_KCOP]*(-sf*ex+cf*ey),-.036,.036);
 if(S.n<1){pl=.036*(st?1:-1)*-1*-1;}
 D cop[3]={c[0]+cf*pf-sf*pl,c[1]+sf*pf+cf*pl,0};
 D Tr=fmax(S.T*S.te-S.ts,0);D er=exp(om*Tr);
 D k5=.5;D xe=c[0]+k5*(cop[0]-c[0])+(xi[0]-k5*(cop[0]-c[0]))*er,ye=c[1]+k5*(cop[1]-c[1])+(xi[1]-k5*(cop[1]-c[1]))*er;
 D psn=S.psi+S.rate*Tr,cn=cos(psn),sn=sin(psn);
 D nbx=bx,nby=-by*sg;
 D tx=xe-(cn*nbx-sn*nby)-cn*P[P_CX],ty=ye-(sn*nbx+cn*nby)-sn*P[P_CX];
 {/* limits in the landing frame */
  D dx=tx-ank[st][0],dy=ty-ank[st][1],lx=cn*dx+sn*dy,ly=-sn*dx+cn*dy;
  ly=sg*clip(sg*ly,.135,.55);
  D hx=po[0]+vo[0]*Tr-ank[st][0],hy=po[1]+vo[1]*Tr-ank[st][1],hl=cn*hx+sn*hy;lx=clip(lx,hl-.36,hl+.33);lx=clip(lx,-P[P_SMAX],P[P_SMAX]);
  tx=ank[st][0]+cn*lx-sn*ly;ty=ank[st][1]+sn*lx+cn*ly;}
 if(S.T-S.ts>.04||S.ts<.02){S.tgt[0]=tx;S.tgt[1]=ty;}
 {D R=fmax(.985*S.T-S.ts,.02);if(.985*S.T-S.ts>.004){quart(&S.sd[0],&S.sv[0],&S.sa[0],S.tgt[0],P[P_VF]*S.v*cn,R,dt);quart(&S.sd[1],&S.sv[1],&S.sa[1],S.tgt[1],P[P_VF]*S.v*sn,R,dt);}
  else{S.sv[0]=S.sv[1]=S.sa[0]=S.sa[1]=0;}}
 {D x,v,a,h=P[P_LIFT],ap=P[P_APEX];if(s<ap){mj(s/ap,ap*S.T,&x,&v,&a);D d=.06+h-S.z0;S.sd[2]=S.z0+d*x;S.sv[2]=d*v;S.sa[2]=d*a;}
  else if(s<1){D g=(s-ap)/(1-ap),Td=(1-ap)*S.T;x=g*g*(2.4-1.4*g);v=(4.8*g-4.2*g*g)/Td;a=(4.8-8.4*g)/(Td*Td);D d=-h;S.sd[2]=.06+h+d*x;S.sv[2]=d*v;S.sa[2]=d*a;}
  else{S.sv[2]=-.5;S.sa[2]=0;S.sd[2]=.06-.5*(S.ts-S.T);}}
 D sdx[3];memcpy(sdx,S.sd,24);{D*h=org[sw][2];D hz=h[2]-sdx[2],dx=sdx[0]-h[0],dy=sdx[1]-h[1],r=hypot(dx,dy),mr=sqrt(fmax(P[P_REACH]*P[P_REACH]-hz*hz,.01));
  if(r>mr){sdx[0]=h[0]+dx*mr/r;sdx[1]=h[1]+dy*mr/r;}}
 /* wanted accelerations */
 D fd[2][6];memset(fd,0,sizeof fd);
 for(int i=0;i<3;i++)fd[sw][i]=S.sa[i]+clip(P[P_KPS]*(sdx[i]-ank[sw][i])+P[P_KDS]*(S.sv[i]-ankv[sw][i]),-150,150);
 {/* foot flat, yaw to landing heading */
  D*R=B[3*sw+3].R;D yt=psn+S.rate*T*.5;D xw=cos(yt),yw=sin(yt);
  D z[3]={R[2],R[5],R[8]},up[3]={0,0,1},x1[3]={R[0],R[3],R[6]},xd[3]={xw,yw,0},e1[3],e2[3];cr(z,up,e1);cr(x1,xd,e2);
  D er3[3]={e1[0],e1[1],e2[2]};
  for(int i=0;i<3;i++)fd[sw][i+3]=clip(P[P_KPS]*er3[i]-P[P_KDS]*footw[sw][i],-250,250);}
 D az=clip(P[P_KPZ]*(S.zr-po[2])-P[P_KDZ]*vo[2],-6,8);
 D al[3];{D pr=P[P_PREF],rr=-S.rate*S.v*.03;D ew[3]={rr-roll,pr-pitch,0};D cy=cos(yaw),sy=sin(yaw);
  D ax=P[P_KPT]*ew[0],ay=P[P_KPT]*ew[1];al[0]=cy*ax-sy*ay-P[P_KDT]*wo[0];al[1]=sy*ax+cy*ay-P[P_KDT]*wo[1];
  al[2]=P[P_YKP]*wrap(S.psi-yaw)+P[P_YKD]*(S.rate-wo[2]);
  for(int i=0;i<3;i++)al[i]=clip(al[i],-60,60);}
 D scale=1,aa[3],ab[3],fsv[6];memcpy(fsv,fd[sw],48);
 D rel=0,cyb=cos(yaw),syb=sin(yaw);
 for(int it=0;it<8;it++){
  for(int i=0;i<6;i++)fd[sw][i]=fsv[i]*scale;
  D z[3]={0,0,az},m0[3],K[3][3],x[3]={0,0,0};memcpy(aa,al,24);
  idyn(z,aa,fd,st,cop);memcpy(m0,M,24);
  for(int k=0;k<3;k++){D z1[3]={0,0,az},a1[3];memcpy(a1,al,24);if(k<2)z1[k]+=1;else a1[2]+=1;idyn(z1,a1,fd,st,cop);for(int i=0;i<3;i++)K[i][k]=M[i]-m0[i];}
  D A2[4]={K[0][0],K[0][1],K[1][0],K[1][1]},b2[2]={-m0[0],-m0[1]};solve(A2,b2,2);x[0]=b2[0];x[1]=b2[1];
  D mz=m0[2]+K[2][0]*x[0]+K[2][1]*x[1],lim=P[P_MZ]*m*(G+az)*(1-.4*fabs(pf)/.12),fz=footw[st][2],mt2=clip(clip(mz,-lim,lim)+P[P_KF]*(s>.05?fz:0),-lim,lim);
  if(fabs(mz-mt2)>.01){D A3[9],b3[3];for(int i=0;i<3;i++){b3[i]=-m0[i];for(int k=0;k<3;k++)A3[3*i+k]=K[i][k];}b3[2]+=mt2;if(solve(A3,b3,3))memcpy(x,b3,24);}
  ab[0]=clip(x[0],-15,15);ab[1]=clip(x[1],-15,15);ab[2]=az;aa[2]=al[2]+clip(x[2],-150,150);
  idyn(ab,aa,fd,st,cop);
  {D ex2=tau[6*st+2],o=fabs(ex2)-LIM[2];if(o>3&&fabs(rel)<P[P_REL]&&it<5){D d=clip((ex2>0?1:-1)*o/2.5,-P[P_REL]-rel,P[P_REL]-rel);rel+=d;al[0]-=syb*d;al[1]+=cyb*d;continue;}}
  int bad=0;for(int j=0;j<6;j++)if(fabs(tau[6*sw+j])>LIM[j]*1.02||(j==2&&fabs(tau[6*st+j])>LIM[j]*1.02))bad=1;
  if(!bad||s>.55)break;scale*=.75;}
 if(fabs(ex)>.3||fabs(ey)>.2||fabs(roll)>.25||fabs(pitch)>.3||(s>.15&&s<.85&&in[37+st]<.5&&fabs(ank[st][2]-.06)>.02))S.dirty=3;
 if(S.n>6&&(fabs(-sp*ex+cp*ey)>.15||fabs(cp*ex+sp*ey)>.2))S.calm=1.;
 /* learning of load: only mid stance */
 if(s>.2&&s<.85&&in[37+st]>.5&&in[37+sw]<.5){if(S.tw>0){S.Iact+=vo[2]-S.lastvz;S.Icmd+=az*dt;}else{}
  S.tw+=S.tw>0?dt:1e-9;S.lastvz=vo[2];}
 /* slow tilt learning from the flat stance foot */
 if(s>.2&&s<.6&&in[37+st]>.5&&S.n>2){D*R=B[3*st+3].R;D cy=cos(yaw),sy=sin(yaw);D tp=cy*R[2]+sy*R[5],trr=-(-sy*R[2]+cy*R[5]);
  D g=dt*1.2;S.bp=clip(S.bp+g*clip(tp,-.05,.05),-.2,.2);S.br=clip(S.br+g*clip(trr,-.05,.05),-.2,.2);dbg[14]=tp;dbg[15]=trr;}
 D mx=0;for(int j=0;j<12;j++){D u=tau[j]/LIM[j%6];if(j%6==3&&(j/6==st))u*=S.gk[st];if(j%6==3&&j/6==sw)u*=S.gk[sw];if(fabs(u)>mx){mx=fabs(u);dbg[21]=(j/6==st?0:10)+j%6;}out[j]=clip(u,-1,1);}
 dbg[0]=st;dbg[1]=s;dbg[2]=S.v;dbg[3]=S.vavg;dbg[4]=S.psi;dbg[5]=S.br;dbg[6]=S.bp;dbg[7]=S.gk[0];dbg[8]=S.gk[1];dbg[9]=S.mt;dbg[10]=scale;dbg[11]=mx;
 dbg[12]=S.rat[0];dbg[13]=rel;dbg[16]=ex;dbg[17]=ey;dbg[18]=wrap(fyaw-S.psi);dbg[19]=M[2]/F[2];dbg[20]=S.bi;dbg[22]=S.te;dbg[34]=yaw-S.psi;dbg[3]=S.calm;dbg[23]=S.n;dbg[26]=cp*xi[0]+sp*xi[1];dbg[27]=cp*(xe-c[0])+sp*(ye-c[1]);dbg[28]=cp*(S.sd[0]-ank[sw][0])+sp*(S.sd[1]-ank[sw][1]);dbg[29]=cp*(ank[sw][0]-po[0])+sp*(ank[sw][1]-po[1]);dbg[30]=q[6*sw+3];dbg[31]=q[6*st+3];dbg[32]=S.sd[2];dbg[33]=in[37]+2*in[38];dbg[34]=cp*(Ly/(m*H)-vc[0])+0;dbg[35]=cp*vc[0]+sp*vc[1];dbg[36]=pf;dbg[37]=vo[2];dbg[38]=S.T-S.ts;dbg[24]=ank[sw][2];dbg[25]=ank[st][2];
}
