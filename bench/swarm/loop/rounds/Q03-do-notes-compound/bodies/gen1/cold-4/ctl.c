// whole-body inverse-dynamics walker with DCM foot placement
#include <math.h>
#include <string.h>
#define G 9.81
#define DT 0.002
typedef double V[3]; typedef double M[3][3];
static const double HY=0.105,HZ=0.06,L=0.40,SOLE=0.06;
static const double LIM[6]={90,140,180,180,110,80};
double P[64]; // parameters
enum{P_V,P_T,P_W,P_CL,P_KPA,P_KDA,P_KPZ,P_KDZ,P_KC,P_PITCH,P_MT,P_CZ,P_CX,P_IX,P_IY,P_IZ,P_MU,P_KPS,P_KDS,P_ZMAX,P_ACC,P_YR,P_KI,P_BIAS,P_SDT,P_ZOFF,P_LMAX,P_KIZ,P_VLAT,P_VTURN,P_KPY,P_KDY,P_MZ,P_AMAX,P_LATMIN,P_TOE,P_PASS,P_APEX,P_LEAK,P_TX,P_BX,P_KG,P_WV,P_ALIP};
static inline void cross(const V a,const V b,V c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static inline double dot(const V a,const V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static inline void mv(const M a,const V b,V c){V r;for(int i=0;i<3;i++)r[i]=a[i][0]*b[0]+a[i][1]*b[1]+a[i][2]*b[2];memcpy(c,r,sizeof(V));}
static inline void mtv(const M a,const V b,V c){V r;for(int i=0;i<3;i++)r[i]=a[0][i]*b[0]+a[1][i]*b[1]+a[2][i]*b[2];memcpy(c,r,sizeof(V));}
static inline void mm(const M a,const M b,M c){M r;for(int i=0;i<3;i++)for(int j=0;j<3;j++)r[i][j]=a[i][0]*b[0][j]+a[i][1]*b[1][j]+a[i][2]*b[2][j];memcpy(c,r,sizeof(M));}
static void rot(int ax,double q,M r){double c=cos(q),s=sin(q);int a=(ax+1)%3,b=(ax+2)%3;memset(r,0,sizeof(M));r[ax][ax]=1;r[a][a]=c;r[b][b]=c;r[a][b]=-s;r[b][a]=s;}
static void rpy(double ro,double pi,double ya,M R){M a,b,c;rot(2,ya,a);rot(1,pi,b);rot(0,ro,c);mm(a,b,a);mm(a,c,R);}
static double clip(double x,double a,double b){return x<a?a:x>b?b:x;}
static const int AX[6]={2,0,1,1,1,0};
typedef struct{V p,v;M R;V w; // base
 V jp[12],ax[12],jw[12],jv[12]; M jR[12]; V ank[2],ankv[2]; V com,vcom,Lc; double m;}Kin;
static double mass_[13]; static V cm_[13],In_[13];
static double extra_m; static V extra_c;
static void model(void){
  mass_[0]=P[P_MT];cm_[0][0]=P[P_CX];cm_[0][1]=0;cm_[0][2]=P[P_CZ];In_[0][0]=P[P_IX];In_[0][1]=P[P_IY];In_[0][2]=P[P_IZ];
  for(int l=0;l<2;l++){int o=1+6*l;for(int j=0;j<6;j++){mass_[o+j]=0;for(int k=0;k<3;k++)cm_[o+j][k]=In_[o+j][k]=0;}
   mass_[o+2]=4.5;cm_[o+2][2]=-.2;In_[o+2][0]=In_[o+2][1]=.065;In_[o+2][2]=.01;
   mass_[o+3]=3;cm_[o+3][2]=-.2;In_[o+3][0]=In_[o+3][1]=.042;In_[o+3][2]=.005;
   mass_[o+5]=1.2;cm_[o+5][0]=.035;cm_[o+5][2]=-.035;In_[o+5][0]=.002;In_[o+5][1]=.006;In_[o+5][2]=.007;}
}
static void fk(Kin*k,const double*q,const double*dq){
  k->m=0;V mc={0,0,0},mv_={0,0,0},Lo={0,0,0};
  for(int b=-1;b<12;b++){ double m;V c,r,vc;
    if(b<0){m=mass_[0];mv(k->R,cm_[0],r);for(int i=0;i<3;i++)c[i]=k->p[i]+r[i];cross(k->w,r,vc);for(int i=0;i<3;i++)vc[i]+=k->v[i];}
    else{int l=b/6,j=b%6;const double(*Rp)[3];const double*wp;V pp,vp;V off={0,0,0};
      if(j==0){Rp=k->R;wp=k->w;memcpy(pp,k->p,24);memcpy(vp,k->v,24);off[1]=l?-HY:HY;off[2]=-HZ;}
      else{Rp=k->jR[b-1];wp=k->jw[b-1];memcpy(pp,k->jp[b-1],24);memcpy(vp,k->jv[b-1],24);if(j==3||j==4)off[2]=-L;}
      mv(Rp,off,r);cross(wp,r,vc);for(int i=0;i<3;i++){k->jp[b][i]=pp[i]+r[i];k->jv[b][i]=vp[i]+vc[i];k->ax[b][i]=Rp[i][AX[j]];}
      M rj;rot(AX[j],q[b],rj);mm(Rp,rj,k->jR[b]);
      for(int i=0;i<3;i++)k->jw[b][i]=wp[i]+k->ax[b][i]*dq[b];
      if(j==5){memcpy(k->ank[l],k->jp[b],24);memcpy(k->ankv[l],k->jv[b],24);}
      m=mass_[b+1];if(m==0)continue;
      mv(k->jR[b],cm_[b+1],r);for(int i=0;i<3;i++)c[i]=k->jp[b][i]+r[i];cross(k->jw[b],r,vc);for(int i=0;i<3;i++)vc[i]+=k->jv[b][i];}
    {const double(*R)[3]=b<0?(const double(*)[3])k->R:(const double(*)[3])k->jR[b];const double*w=b<0?k->w:k->jw[b];V l,x;mtv(R,w,l);for(int i=0;i<3;i++)l[i]*=In_[b+1][i];mv(R,l,l);cross(c,vc,x);for(int i=0;i<3;i++)Lo[i]+=l[i]+m*x[i];}
    k->m+=m;for(int i=0;i<3;i++){mc[i]+=m*c[i];mv_[i]+=m*vc[i];}}
  for(int i=0;i<3;i++){k->com[i]=mc[i]/k->m;k->vcom[i]=mv_[i]/k->m;}
  {V x;cross(k->com,k->vcom,x);for(int i=0;i<3;i++)k->Lc[i]=Lo[i]-k->m*x[i];}
}
// inverse dynamics. ab, alb: base accel; qdd. ext wrench on foot s about world origin. grav=1. out: base residual F,N(about origin), tau. also ankle accel of legs
static void id(const Kin*k,const double*dq,const V ab,const V alb,const double*qdd,int s,const double*Fe,const double*Ne,double*F0,double*N0,double*tau,V*aank,V*alank){
  V al[12],a[12],F[13],N[13];
  for(int b=-1;b<12;b++){double m=mass_[b+1];V r,ac,t,u;const double(*R)[3];const double*w,*A,*O,*pp;
    if(b<0){R=k->R;w=k->w;A=alb;O=ab;pp=k->p;}
    else{int j=b%6;const double*wp,*ap,*alp;V d;
      if(j==0){wp=k->w;ap=ab;alp=alb;for(int i=0;i<3;i++)d[i]=k->jp[b][i]-k->p[i];}
      else{wp=k->jw[b-1];ap=a[b-1];alp=al[b-1];for(int i=0;i<3;i++)d[i]=k->jp[b][i]-k->jp[b-1][i];}
      cross(alp,d,t);cross(wp,d,u);cross(wp,u,u);V wa;cross(wp,k->ax[b],wa);
      for(int i=0;i<3;i++){a[b][i]=ap[i]+t[i]+u[i];al[b][i]=alp[i]+k->ax[b][i]*qdd[b]+wa[i]*dq[b];}
      R=k->jR[b];w=k->jw[b];A=al[b];O=a[b];pp=k->jp[b];
      if(j==5&&aank){memcpy(aank[b/6],a[b],24);memcpy(alank[b/6],al[b],24);}}
    if(m==0){memset(F[b+1],0,24);memset(N[b+1],0,24);}
    else{mv(R,cm_[b+1],r);cross(A,r,t);cross(w,r,u);cross(w,u,u);for(int i=0;i<3;i++)F[b+1][i]=m*(O[i]+t[i]+u[i]+(i==2?G:0));
      V wl,Al;mtv(R,w,wl);mtv(R,A,Al);V Iw,IA;for(int i=0;i<3;i++){Iw[i]=In_[b+1][i]*wl[i];IA[i]=In_[b+1][i]*Al[i];}cross(wl,Iw,Iw);for(int i=0;i<3;i++)IA[i]+=Iw[i];
      mv(R,IA,IA);for(int i=0;i<3;i++)ac[i]=pp[i]+r[i];cross(ac,F[b+1],t);for(int i=0;i<3;i++)N[b+1][i]=IA[i]+t[i];}
    if(b>=0&&b%6==5&&b/6==s&&Fe)for(int i=0;i<3;i++){F[b+1][i]-=Fe[i];N[b+1][i]-=Ne[i];}
  }
  for(int b=11;b>=0;b--){V t;cross(k->jp[b],F[b+1],t);V n;for(int i=0;i<3;i++)n[i]=N[b+1][i]-t[i];if(tau)tau[b]=dot(n,k->ax[b])+1.8*dq[b]+.08*qdd[b];
    int p=(b%6==0)?0:b;for(int i=0;i<3;i++){F[p][i]+=F[b+1][i];N[p][i]+=N[b+1][i];}}
  memcpy(F0,F[0],24);memcpy(N0,N[0],24);
}
static int solve(int n,double*A,double*b){ // gauss pivot, A n*n
  for(int i=0;i<n;i++){int p=i;for(int r=i+1;r<n;r++)if(fabs(A[r*n+i])>fabs(A[p*n+i]))p=r;if(fabs(A[p*n+i])<1e-12)return 0;
    if(p!=i){for(int c=0;c<n;c++){double t=A[p*n+c];A[p*n+c]=A[i*n+c];A[i*n+c]=t;}double t=b[p];b[p]=b[i];b[i]=t;}
    for(int r=i+1;r<n;r++){double f=A[r*n+i]/A[i*n+i];for(int c=i;c<n;c++)A[r*n+c]-=f*A[i*n+c];b[r]-=f*b[i];}}
  for(int i=n-1;i>=0;i--){for(int c=i+1;c<n;c++)b[i]-=A[i*n+c]*b[c];b[i]/=A[i*n+i];}return 1;}
static void ik(const V pb,const M Rb,int l,const V pa,const M Rf,double*q){
  V h={0,l?-HY:HY,-HZ},r;mv(Rb,h,r);for(int i=0;i<3;i++)r[i]+=pb[i]-pa[i];mtv(Rf,r,r);
  double C=sqrt(dot(r,r));double Cc=clip(C,.3,P[P_LMAX]);
  double kn=2*acos(Cc/(2*L));double q5=atan2(r[1],r[2]);double rz=sqrt(r[1]*r[1]+r[2]*r[2]);
  double q4=-kn/2-atan2(r[0],rz);M a,b,m;rot(0,-q5,a);rot(1,-(kn+q4),b);mm(Rf,a,m);mm(m,b,m);M t;for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[i][j]=Rb[0][i]*m[0][j]+Rb[1][i]*m[1][j]+Rb[2][i]*m[2][j];
  q[1]=asin(clip(t[2][1],-1,1));q[0]=atan2(-t[0][1],t[1][1]);q[2]=atan2(-t[2][0],t[2][2]);q[3]=kn;q[4]=q4;q[5]=q5;
}
static struct{int init,s;double ts,T;double psi,v,vl;V sp,sv,sa;V tgt;double fy,sy;double xr[2],yr;double bias[2];V Ia;double Iz;double steps;int down;double lastgoal[2];double yf;double g[2];double wk;int noc;double zd;}S;
double DBG[64];
void ctl_reset(void){memset(&S,0,sizeof S);}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void quint(double*p,double*v,double*a,double pe,double ve,double T){ // advance by DT along min-jerk to (pe,ve,0) in T
  double D=pe-*p-*v*T-.5**a*T*T,Dv=ve-*v-*a*T,Da=-*a;double T2=T*T,T3=T2*T;
  double c3=(10*D-4*Dv*T+.5*Da*T2)/T3,c4=(-15*D+7*Dv*T-Da*T2)/(T3*T),c5=(6*D-3*Dv*T+.5*Da*T2)/(T3*T2),t=DT;
  double np=*p+*v*t+.5**a*t*t+c3*t*t*t+c4*t*t*t*t+c5*t*t*t*t*t,nv=*v+*a*t+3*c3*t*t+4*c4*t*t*t+5*c5*t*t*t*t,na=*a+6*c3*t+12*c4*t*t+20*c5*t*t*t;
  *p=np;*v=nv;*a=clip(na,-P[P_AMAX],P[P_AMAX]);}
// st: x y z vx vy vz roll pitch yaw wx wy wz q12 dq12 cl cr gx gy down
void ctl_act(const double*st,double*out){
  model();
  const double*q=st+12,*dq=st+24;double cont[2]={st[36],st[37]};
  if(st[40]>0.5){S.init=0;S.down=1;for(int i=0;i<12;i++)out[i]=0;return;}
  Kin k;memcpy(k.p,st,24);memcpy(k.v,st+3,24);
  double ro=st[6]-S.bias[0],pi=st[7]-S.bias[1],ya=st[8];rpy(ro,pi,ya,k.R);mv(k.R,st+9,k.w);
  fk(&k,q,dq);
  double gx=st[38]-k.p[0],gy=st[39]-k.p[1],gd=hypot(gx,gy),gpsi=atan2(gy,gx);
  if(!S.init){double b0=S.bias[0],b1=S.bias[1],Iz=S.Iz;V Ia={0,0,0};double g0=S.g[0]>0?S.g[0]:1,g1=S.g[1]>0?S.g[1]:1;memset(&S,0,sizeof S);S.bias[0]=b0;S.bias[1]=b1;S.Iz=Iz;memcpy(S.Ia,Ia,24);S.init=1;S.g[0]=g0;S.g[1]=g1;S.psi=ya;S.yf=ya;S.s=0;
    S.T=P[P_T];S.zd=k.p[2];S.fy=S.sy=ya;memcpy(S.sp,k.ank[1],24);S.sp[2]=SOLE;}
  int s=S.s,w=1-s;
  S.ts+=DT;
  if(cont[s]>.5)S.fy=atan2(k.jR[6*s+5][1][0],k.jR[6*s+5][0][0]);
  // bias estimate from flat stance foot
  {M Rf;memcpy(Rf,k.jR[6*s+5],sizeof(M));
   if(P[P_BIAS]>0&&S.ts>.06&&S.ts<.2&&cont[s]>.5){double fr=atan2(Rf[2][1],Rf[2][2]),fp=atan2(-Rf[2][0],Rf[0][0]*cos(ya)+Rf[1][0]*sin(ya));
     double c=cos(S.fy-ya),sn=sin(S.fy-ya);/* small */(void)c;(void)sn;
     double fx=Rf[2][1],fyy=-Rf[2][0];(void)fr;(void)fp; // tilt in foot frame -> base heading frame
     double d=S.fy-ya;double tr=fx*cos(d)-fyy*sin(d),tp=fx*sin(d)+fyy*cos(d);
     S.bias[0]+=P[P_BIAS]*DT*tr;S.bias[1]+=P[P_BIAS]*DT*tp;S.bias[0]=clip(S.bias[0],-.3,.3);S.bias[1]=clip(S.bias[1],-.3,.3);
     DBG[20]=tr;DBG[21]=tp;}}
  // heading and speed
  double e=wrap(gpsi-S.psi);double yr=clip(3*e,-P[P_YR],P[P_YR]);S.yf=wrap(S.yf+wrap(ya-S.yf)*DT/.35);S.psi=wrap(S.yf+clip(wrap(S.psi+yr*DT-S.yf),-.4,.4));S.psi=wrap(ya+clip(wrap(S.psi-ya),-.6,.6));
  double off=fabs(wrap(gpsi-S.yf));S.wk=clip(fabs(S.g[0]-S.g[1])-.2,0,.6);double Vm=P[P_V]-P[P_WV]*S.wk-.6*clip(.5*(S.g[0]+S.g[1])-1.15,0,.3);double vt=Vm*clip(1.15-P[P_VTURN]*off,.25,1);if(hypot(ro,pi-P[P_PITCH])>.2)vt=.3;
  S.v+=clip(vt-S.v,-3*DT,P[P_ACC]*DT);
  double ch=cos(S.psi),sh=sin(S.psi);
  double h=k.com[2],om=sqrt(G/h);
  double xi[2]={k.com[0]+(k.vcom[0]+P[P_ALIP]*k.Lc[1]/(k.m*h))/om,k.com[1]+(k.vcom[1]-P[P_ALIP]*k.Lc[0]/(k.m*h))/om};
  // foot centre
  V fc={.035,0,-SOLE},c;mv(k.jR[6*s+5],fc,c);double pc[2]={k.ank[s][0]+c[0],k.ank[s][1]+c[1]};
  double sg=s==0?1:-1; // stance left: +1
  double vdx=S.v,W=P[P_W];
  // desired velocity vector in heading frame: along goal direction
  double vx=vdx*cos(e),vy=clip(vdx*sin(e),-P[P_VLAT],P[P_VLAT]);
  // choose step time and target
  double best=1e18,bT=S.T,bx=0,by=0,rx=(xi[0]-pc[0])*ch+(xi[1]-pc[1])*sh,ry=-(xi[0]-pc[0])*sh+(xi[1]-pc[1])*ch;
  double tn=P[P_T];
  // stance cop feedback reference
  double Ew=exp(om*tn),bnx=vx*tn/(Ew-1),bny=-sg*W/(Ew+1)+vy*tn/(Ew-1);
  double et=exp(om*fmin(S.ts,S.T));double exr=rx-bnx*et,eyr=ry-bny*et;
  double cx=clip(P[P_KC]*exr,-.095,.095),cy=clip(P[P_KC]*eyr,-.038,.038);
  double sp_x=(S.sp[0]+.035*cos(S.sy)-pc[0])*ch+(S.sp[1]+.035*sin(S.sy)-pc[1])*sh,sp_y=-(S.sp[0]+.035*cos(S.sy)-pc[0])*sh+(S.sp[1]+.035*sin(S.sy)-pc[1])*ch;
  double t0=fmax(S.ts+.02,.18);
  for(double T=t0;T<=fmax(t0+.001,tn+P[P_TX]);T+=.01){double r=T-S.ts,E=exp(om*r),Et=exp(om*tn);
    double ex=cx+(rx-cx)*E,ey=cy+(ry-cy)*E;
    double tx=ex-vx*tn/(Et-1),ty=ey-(sg*W/(Et+1)+vy*tn/(Et-1));
    double lat=-sg*ty; // outward distance >0
    double ct=clip(lat,P[P_LATMIN],.50),cxx=clip(tx,-.6,P[P_BX]);
    double res=hypot(ct-lat,cxx-tx),dist=hypot(cxx-sp_x,-sg*ct-sp_y);double vv=dist/(r+.02);
    double J=pow(res/.05,2)+pow((T-tn)/.035,2)+pow((lat-W)/.15,2)+pow((tx-vx*tn)/.3,2)+pow(fmax(0,vv-3.5)/.5,2);
    if(J<best){best=J;bT=T;bx=cxx;by=-sg*ct;}}
  if(S.ts<S.T-.06)S.T+=clip(bT-S.T,-.01,.01);
  double rem=S.T-S.ts;
  if(rem>.06||S.ts<.05){ // update target
    S.sy=clip(wrap(S.psi+yr*tn*.5-S.fy),s==0?-.35:-P[P_TOE],s==0?P[P_TOE]:.35)+S.fy;
    S.tgt[0]=pc[0]+bx*ch-by*sh-.035*cos(S.sy);S.tgt[1]=pc[1]+bx*sh+by*ch-.035*sin(S.sy);
    double cf=cos(S.fy),sf=sin(S.fy);double sx=S.sp[0]-k.ank[s][0],sy=S.sp[1]-k.ank[s][1];double al=sx*cf+sy*sf;double tx=S.tgt[0]-k.ank[s][0],ty=S.tgt[1]-k.ank[s][1];double tl=-sg*(-tx*sf+ty*cf);
    if(al<.12){double add=P[P_PASS]-tl;if(add>0){S.tgt[0]+=-sf*(-sg)*add;S.tgt[1]+=cf*(-sg)*add;}}}
  // swing trajectory
  for(int i=0;i<3;i++){double er=S.sp[i]-k.ank[w][i],lm=P[P_LEAK];if(fabs(er)>lm){double x=er-clip(er,-lm,lm);S.sp[i]-=x*.2;S.sv[i]+=.1*(k.ankv[w][i]-S.sv[i]);}}
  double tau=fmax(rem-.01,.05);
  for(int i=0;i<2;i++){ if(rem>-.03)quint(&S.sp[i],&S.sv[i],&S.sa[i],S.tgt[i],0,tau);else{S.sv[i]*=.9;S.sa[i]=0;S.sp[i]+=S.sv[i]*DT;}}
  double apex=P[P_APEX]*S.T;
  if(S.ts<apex-.02)quint(&S.sp[2],&S.sv[2],&S.sa[2],SOLE+P[P_CL],0,apex-S.ts);
  else if(rem>.02)quint(&S.sp[2],&S.sv[2],&S.sa[2],SOLE,-.25,rem);
  else{S.sa[2]=0;S.sv[2]=-.35;S.sp[2]=fmax(S.sp[2]+S.sv[2]*DT,-.02);}
  // swing joint targets through IK now and +-d
  double qd[12],dqd[12],qdd[12];memset(qdd,0,sizeof qdd);
  {double qi[3][6];double d=.004;for(int n=0;n<3;n++){double t=(n-1)*d;V pb,pf;for(int i=0;i<3;i++){pb[i]=k.p[i]+k.v[i]*t;pf[i]=S.sp[i]+S.sv[i]*t+.5*S.sa[i]*t*t;}
     // rotate base by w*t
     M Rb,Rw;V u=  {k.w[0]*t,k.w[1]*t,k.w[2]*t};M X={{1,-u[2],u[1]},{u[2],1,-u[0]},{-u[1],u[0],1}};mm(X,k.R,Rb);memcpy(Rw,Rb,sizeof Rw);
     // orthonormalize cheaply
     double n0=1/sqrt(Rb[0][0]*Rb[0][0]+Rb[1][0]*Rb[1][0]+Rb[2][0]*Rb[2][0]);(void)n0;
     M Rf;rot(2,S.sy,Rf);ik(pb,Rb,w,pf,Rf,qi[n]);}
   static const double lo[6]={-.42,-.47,-1.29,0.03,-.77,-.42},hi[6]={.42,.47,.94,1.98,.77,.42};
   for(int j=0;j<6;j++){int b=6*w+j;qd[b]=clip(qi[1][j],lo[j],hi[j]);dqd[b]=clip((qi[2][j]-qi[0][j])/(2*d),-12,12);double ff=clip((qi[2][j]-2*qi[1][j]+qi[0][j])/(d*d),-150,150);
     if(qd[b]!=qi[1][j]){dqd[b]=0;ff=0;}
     qdd[b]=ff+P[P_KPS]*(qd[b]-q[b])+P[P_KDS]*(dqd[b]-dq[b]);}}
  // base accelerations
  double half=.5*S.v*tn+.035;double zt=fmin(P[P_ZMAX]+.02*S.wk,HZ+SOLE+sqrt(.785*.785-half*half)-P[P_ZOFF]);
  S.zd+=clip(zt-S.zd,-.3*DT,.3*DT);
  V ab={0,0,0},alb;
  double ez=S.zd-k.p[2];if(S.ts>.05&&S.ts<S.T&&q[6*s+3]>.25&&cont[s]>.5&&fabs(ro)+fabs(pi)<.3)S.g[s]=clip(S.g[s]+P[P_KG]*clip(P[P_KPZ]*ez-P[P_KDZ]*k.v[2],-5,5)*DT,.8,3);S.Iz=clip(S.Iz+P[P_KIZ]*ez*DT,-3,6);
  ab[2]=clip(P[P_KPZ]*ez-P[P_KDZ]*k.v[2],-5,8)+S.Iz;
  {double er=-ro,ep=P[P_PITCH]-pi,ey=clip(wrap(S.psi-ya),-.3,.3);V wl;V Rz;(void)Rz;
   double cy_=cos(ya),sy_=sin(ya);wl[0]=k.w[0]*cy_+k.w[1]*sy_;wl[1]=-k.w[0]*sy_+k.w[1]*cy_;wl[2]=k.w[2];
   if(fabs(er)<.15&&fabs(ep)<.15){S.Ia[0]=clip(S.Ia[0]+P[P_KI]*er*DT,-12,12);S.Ia[1]=clip(S.Ia[1]+P[P_KI]*ep*DT,-12,12);}
   double a0=clip(P[P_KPA]*er-P[P_KDA]*wl[0],-60,60)+S.Ia[0],a1=clip(P[P_KPA]*ep-P[P_KDA]*wl[1],-60,60)+S.Ia[1],a2=clip(P[P_KPY]*ey+P[P_KDY]*(yr-wl[2]),-30,30);
   alb[0]=a0*cy_-a1*sy_;alb[1]=a0*sy_+a1*cy_;alb[2]=a2;DBG[10]=a0;DBG[11]=a1;DBG[12]=a2;}
  // stance leg jacobian and qdd as function of base accel
  double J[36];for(int j=0;j<6;j++){V d,t;for(int i=0;i<3;i++)d[i]=k.ank[s][i]-k.jp[6*s+j][i];cross(k.ax[6*s+j],d,t);for(int i=0;i<3;i++){J[i*6+j]=t[i];J[(i+3)*6+j]=k.ax[6*s+j][i];}}
  double Fs[4][3],Ns[4][3],Q[4][12];
  for(int n=0;n<4;n++){V a={ab[0],ab[1],ab[2]};V alb_={alb[0],alb[1],alb[2]};if(n==3)alb_[2]+=1;else if(n)a[n-1]+=1;double qq[12];memcpy(qq,qdd,sizeof qq);for(int j=0;j<6;j++)qq[6*s+j]=0;V aa[2],al[2];double t[12];
    id(&k,dq,a,alb_,qq,-1,0,0,Fs[n],Ns[n],t,aa,al);
    double A[36],b[6];double rhs[6];for(int i=0;i<3;i++){rhs[i]=-aa[s][i];rhs[i+3]=-al[s][i];}
    for(int i=0;i<6;i++){b[i]=0;for(int m=0;m<6;m++)b[i]+=J[m*6+i]*rhs[m];for(int j=0;j<6;j++){A[i*6+j]=i==j?1e-3:0;for(int m=0;m<6;m++)A[i*6+j]+=J[m*6+i]*J[m*6+j];}}
    solve(6,A,b);for(int j=0;j<6;j++)qq[6*s+j]=clip(b[j],-300,300);
    id(&k,dq,a,alb_,qq,-1,0,0,Fs[n],Ns[n],t,0,0);memcpy(Q[n],qq,sizeof qq);}
  // cop in world, solve horizontal accel. moment about c: N - c x F, xy = 0
  V cw={pc[0]+cx*ch-cy*sh,pc[1]+cx*sh+cy*ch,0};
  {// clamp in foot frame
   double d0=cw[0]-pc[0],d1=cw[1]-pc[1],cf=cos(S.fy),sf=sin(S.fy);double fx=clip(d0*cf+d1*sf,-.1,.1),fy=clip(-d0*sf+d1*cf,-.042,.042);cw[0]=pc[0]+fx*cf-fy*sf;cw[1]=pc[1]+fx*sf+fy*cf;cw[2]=k.ank[s][2]-SOLE;}
  double mo[4][3];for(int n=0;n<4;n++){V t;cross(cw,Fs[n],t);for(int i=0;i<3;i++)mo[n][i]=Ns[n][i]-t[i];}
  double az_=0,ax=0,ay=0;double lim=P[P_MZ]*Fs[0][2];for(int pass=0;pass<2;pass++){double A[4]={mo[1][0]-mo[0][0],mo[2][0]-mo[0][0],mo[1][1]-mo[0][1],mo[2][1]-mo[0][1]},b[2]={-mo[0][0]-az_*(mo[3][0]-mo[0][0]),-mo[0][1]-az_*(mo[3][1]-mo[0][1])};solve(2,A,b);
  ax=clip(b[0],-12,12);ay=clip(b[1],-12,12);
  double nz=mo[0][2]+ax*(mo[1][2]-mo[0][2])+ay*(mo[2][2]-mo[0][2])+az_*(mo[3][2]-mo[0][2]),dz=mo[3][2]-mo[0][2];DBG[31]=nz;
  if(pass==0&&dz>.1){if(nz>lim)az_=(lim-nz)/dz;else if(nz<-lim)az_=(-lim-nz)/dz;az_=clip(az_,-150,150);}}
  double F[3],N[3],qq[12];for(int i=0;i<3;i++){F[i]=Fs[0][i]+ax*(Fs[1][i]-Fs[0][i])+ay*(Fs[2][i]-Fs[0][i])+az_*(Fs[3][i]-Fs[0][i]);N[i]=mo[0][i]+ax*(mo[1][i]-mo[0][i])+ay*(mo[2][i]-mo[0][i])+az_*(mo[3][i]-mo[0][i]);}
  for(int j=0;j<12;j++)qq[j]=Q[0][j]+ax*(Q[1][j]-Q[0][j])+ay*(Q[2][j]-Q[0][j])+az_*(Q[3][j]-Q[0][j]);
  F[2]=clip(F[2],80,1400);double fh=hypot(F[0],F[1]),mx=P[P_MU]*F[2];if(fh>mx){F[0]*=mx/fh;F[1]*=mx/fh;}
  N[0]=clip(N[0],-.01*F[2],.01*F[2]);N[1]=clip(N[1],-.01*F[2],.01*F[2]);double mz=clip(N[2],-P[P_MZ]*F[2],P[P_MZ]*F[2]);N[2]=mz;
  V t;cross(cw,F,t);V No;for(int i=0;i<3;i++)No[i]=N[i]+t[i];
  double tq[12],F0[3],N0[3];V af={ab[0]+ax,ab[1]+ay,ab[2]};alb[2]+=az_;id(&k,dq,af,alb,qq,s,F,No,F0,N0,tq,0,0);
  for(int it=0;it<3;it++){double r=0;for(int j=0;j<6;j++)r=fmax(r,fabs(tq[6*w+j])/LIM[j]);if(r<.97)break;
    for(int j=0;j<6;j++)qq[6*w+j]*=fmax(.3,.95/r);id(&k,dq,af,alb,qq,s,F,No,F0,N0,tq,0,0);}
  tq[6*s+3]*=S.g[s];tq[6*w+3]*=fmin(S.g[w],1.5);
  // soft joint limits on the knee
  for(int l=0;l<2;l++){double kn=q[6*l+3];if(kn<.06)tq[6*l+3]+=600*(.06-kn);}
  for(int i=0;i<12;i++)out[i]=clip(tq[i]/LIM[i%6],-1,1);
  DBG[0]=s;DBG[1]=S.ts;DBG[2]=S.T;DBG[3]=rx;DBG[4]=ry;DBG[5]=bx;DBG[6]=by;DBG[7]=F[2];DBG[8]=cx;DBG[9]=cy;DBG[13]=S.zd;DBG[14]=S.v;DBG[15]=S.Iz;DBG[16]=S.Ia[0];DBG[17]=S.Ia[1];DBG[18]=S.bias[0];DBG[19]=S.bias[1];
  DBG[22]=S.steps;DBG[23]=F[0];DBG[24]=F[1];DBG[25]=k.ank[w][2];DBG[26]=S.sp[2];DBG[27]=S.psi;DBG[28]=S.g[0];DBG[30]=mz;DBG[32]=S.fy;DBG[33]=k.w[2];DBG[34]=k.ank[s][0];DBG[35]=k.ank[s][1];DBG[36]=k.jR[6*s+5][2][1];DBG[37]=-k.jR[6*s+5][2][0];DBG[38]=ya;DBG[39]=k.ank[s][2];{double dx=S.sp[0]-k.ank[w][0],dy=S.sp[1]-k.ank[w][1];DBG[51]=dx*ch+dy*sh;DBG[52]=-dx*sh+dy*ch;double ex=k.ank[w][0]-k.ank[s][0],ey=k.ank[w][1]-k.ank[s][1];DBG[53]=ex*ch+ey*sh;DBG[54]=-ex*sh+ey*ch;DBG[55]=-k.jR[6*w+5][2][0];}DBG[40]=cont[s]+2*cont[w];{int im=0;for(int i=0;i<12;i++)if(fabs(out[i])>fabs(out[im]))im=i;DBG[41]=im;DBG[42]=out[im];DBG[43]=alb[2];DBG[44]=S.sy;DBG[45]=qdd[6*w];DBG[46]=q[6*w];DBG[47]=q[6*s];DBG[48]=qdd[6*w+1];DBG[49]=out[6*w];DBG[50]=out[6*s];}DBG[29]=S.g[1];
  // switch
  if((cont[w]>.5&&S.ts>.6*S.T&&S.ts>.12)||S.ts>S.T+.15){
    S.s=w;S.ts=0;S.steps++;S.T=P[P_T];S.fy=atan2(k.jR[6*w+5][1][0],k.jR[6*w+5][0][0]);S.sy=atan2(k.jR[6*s+5][1][0],k.jR[6*s+5][0][0]);
    for(int i=0;i<3;i++){S.sp[i]=k.ank[s][i];S.sv[i]=0;S.sa[i]=0;}
  }
}
// analysis helper: model torques for measured motion, all ground wrench on foot s
void ctl_id(const double*st,const double*acc,const double*qdd,int s,double*W,double*tau){
  model();Kin k;memcpy(k.p,st,24);memcpy(k.v,st+3,24);rpy(st[6],st[7],st[8],k.R);mv(k.R,st+9,k.w);fk(&k,st+12,st+24);
  double F0[3],N0[3];id(&k,st+24,acc,acc+3,qdd,-1,0,0,F0,N0,tau,0,0);double F1[3],N1[3];
  id(&k,st+24,acc,acc+3,qdd,s,F0,N0,F1,N1,tau,0,0);V c;cross(k.ank[s],F0,c);for(int i=0;i<3;i++){W[i]=F0[i];W[i+3]=N0[i]-c[i];}
}
