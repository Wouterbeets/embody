#include <math.h>
#include <string.h>
#define NV 18
#define G 9.81
#define DT 0.002
typedef double V3[3]; typedef double M3[9];
#define F(i,n) for(int i=0;i<(n);i++)
static double clampd(double x,double a,double b){return x<a?a:x>b?b:x;}
static void mul(const double*a,const double*b,double*c){double t[9];F(i,3)F(j,3)t[3*i+j]=a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];memcpy(c,t,72);}
static void mv(const double*a,const double*v,double*o){double t[3];F(i,3)t[i]=a[3*i]*v[0]+a[3*i+1]*v[1]+a[3*i+2]*v[2];memcpy(o,t,24);}
static void cr(const double*a,const double*b,double*o){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];o[0]=x;o[1]=y;o[2]=z;}
static void rx(double q,double*r){double c=cos(q),s=sin(q);double t[9]={1,0,0,0,c,-s,0,s,c};memcpy(r,t,72);}
static void ry(double q,double*r){double c=cos(q),s=sin(q);double t[9]={c,0,s,0,1,0,-s,0,c};memcpy(r,t,72);}
static void rz(double q,double*r){double c=cos(q),s=sin(q);double t[9]={c,-s,0,s,c,0,0,0,1};memcpy(r,t,72);}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}

/* parameters, set from python */
enum{P_Z,P_T,P_W,P_VMAX,P_LEAN,P_COMZ,P_TM,P_DP,P_DV,P_KCOP,P_PIV,P_LIFT,P_WYAW,P_WSW,P_MU,P_ACC,P_RMAX,P_COMX,P_IX,P_IY,P_IZ,P_FWDC,P_CLIMB,P_LOWER,P_TIMP,P_PACE,P_SEP,P_ALAT,P_BRAKE,P_TOE,P_VGAIN,P_WKZ,P_WKV,P_MZ,P_AZLO,P_PHX,P_AMX,P_WTR,P_WCOP,P_HK,P_HD,P_WLAT,P_AKK,P_CLO,P_LAG,P_TIN,P_N};
static double P[64];
static const double TMAX[6]={60,95,240,240,190,120};
static const double QLO[6]={-.2618,-.7854,-.0873,-1.309,-.4887,-.4363},QHI[6]={.2618,.7854,2.007,.96,.4887,.4363};

/* kinematics / dynamics */
static double q_[12],dq_[12],pb[3],vb[3],wb[3],Rb[9],rpy[3];
typedef struct{V3 c,w,vc,ab,al;double m;M3 I;int leg,nj;}Body; /* nj: number of joints from hip that move it */
static Body B[7];
static V3 ax[2][6],og[2][6];           /* by local joint index 0..5 (ankle roll..hip yaw) */
static V3 ank[2];static M3 Rf[2];static V3 wf[2],alf[2],vank[2],aank[2];
static double M[NV][NV],hh[NV];
static V3 com,vcom;static double mtot;
static void jacp(int leg,int nj,const double*x,double J[3][NV]){
  memset(J,0,sizeof(double)*3*NV);F(i,3)J[i][i]=1;
  double r[3]={x[0]-pb[0],x[1]-pb[1],x[2]-pb[2]};
  F(k,3){V3 e={0,0,0},o;e[k]=1;cr(e,r,o);F(i,3)J[i][3+k]=o[i];}
  if(leg>=0)F(n,nj){int j=5-n;V3 d={x[0]-og[leg][j][0],x[1]-og[leg][j][1],x[2]-og[leg][j][2]},o;cr(ax[leg][j],d,o);F(i,3)J[i][6+6*leg+j]=o[i];}
}
static void jacw(int leg,int nj,double J[3][NV]){
  memset(J,0,sizeof(double)*3*NV);F(i,3)J[i][3+i]=1;
  if(leg>=0)F(n,nj){int j=5-n;F(i,3)J[i][6+6*leg+j]=ax[leg][j][i];}
}
static void inert(const double*R,double a,double b,double c,double*I){F(i,3)F(j,3)I[3*i+j]=a*R[3*i]*R[3*j]+b*R[3*i+1]*R[3*j+1]+c*R[3*i+2]*R[3*j+2];}
static void ptacc(const double*o,const double*vo,const double*ao,const double*w,const double*al,const double*x,double*v,double*a){
  V3 d={x[0]-o[0],x[1]-o[1],x[2]-o[2]},wd,wwd,ad;cr(w,d,wd);cr(w,wd,wwd);cr(al,d,ad);
  F(i,3){v[i]=vo[i]+wd[i];a[i]=ao[i]+ad[i]+wwd[i];}
}
static double trunkm=41.6;
static void kin(void){
  M3 a,b,c;rz(rpy[2],a);ry(rpy[1],b);rx(rpy[0],c);mul(a,b,Rb);mul(Rb,c,Rb);
  V3 z0={0,0,0};V3 wW;mv(Rb,wb,wW);
  int nb=0;Body*t=&B[nb++];V3 l={P[P_COMX],0,P[P_COMZ]},o;mv(Rb,l,o);F(i,3)t->c[i]=pb[i]+o[i];
  memcpy(t->w,wW,24);memset(t->al,0,24);ptacc(pb,vb,z0,wW,z0,t->c,t->vc,t->ab);t->m=trunkm;inert(Rb,P[P_IX],P[P_IY],P[P_IZ],t->I);t->leg=-1;t->nj=0;
  F(s,2){
    const double*q=q_+6*s,*dq=dq_+6*s;V3 lh={0,s?.105:-.105,-.05},ph,vh,ah,w,al;mv(Rb,lh,o);F(i,3)ph[i]=pb[i]+o[i];
    ptacc(pb,vb,z0,wW,z0,ph,vh,ah);memcpy(w,wW,24);memset(al,0,24);
    M3 R,r;memcpy(R,Rb,72);V3 org,vo,ao;memcpy(org,ph,24);memcpy(vo,vh,24);memcpy(ao,ah,24);
    for(int j=5;j>=0;j--){
      int k=(j==5)?2:(j==4||j==0)?0:1;
      V3 A={R[k],R[3+k],R[6+k]};memcpy(ax[s][j],A,24);memcpy(og[s][j],org,24);
      V3 wa,ad;F(i,3)ad[i]=A[i]*dq[j];cr(w,ad,wa);F(i,3){al[i]+=wa[i];w[i]+=ad[i];}
      if(k==2)rz(q[j],r);else if(k==0)rx(q[j],r);else ry(q[j],r);mul(R,r,R);
      double len=j==3?.48:j==2?.36:0;
      if(len>0){
        Body*t=&B[nb++];F(i,3)t->c[i]=org[i]-R[3*i+2]*len/2;memcpy(t->w,w,24);memcpy(t->al,al,24);ptacc(org,vo,ao,w,al,t->c,t->vc,t->ab);
        t->m=j==3?6.1:4.1;double I=t->m*len*len/12;inert(R,I+.003,I+.003,.008,t->I);t->leg=s;t->nj=6-j;
        V3 n,vn,an;F(i,3)n[i]=org[i]-R[3*i+2]*len;ptacc(org,vo,ao,w,al,n,vn,an);memcpy(org,n,24);memcpy(vo,vn,24);memcpy(ao,an,24);
      }
    }
    memcpy(ank[s],org,24);memcpy(vank[s],vo,24);memcpy(aank[s],ao,24);memcpy(Rf[s],R,72);memcpy(wf[s],w,24);memcpy(alf[s],al,24);
    Body*f=&B[nb++];V3 lf={.0235,0,-.035};mv(R,lf,o);F(i,3)f->c[i]=org[i]+o[i];memcpy(f->w,w,24);memcpy(f->al,al,24);ptacc(org,vo,ao,w,al,f->c,f->vc,f->ab);
    f->m=1.6;inert(R,.0021,.0036,.0047,f->I);f->leg=s;f->nj=6;
  }
  memset(M,0,sizeof M);memset(hh,0,sizeof hh);mtot=0;F(i,3)com[i]=vcom[i]=0;
  F(b_,7){Body*t=&B[b_];mtot+=t->m;F(i,3){com[i]+=t->m*t->c[i];vcom[i]+=t->m*t->vc[i];}
    double Jp[3][NV],Jw[3][NV],IJ[3][NV];jacp(t->leg,t->nj,t->c,Jp);jacw(t->leg,t->nj,Jw);
    F(i,3)F(j,NV)IJ[i][j]=t->I[3*i]*Jw[0][j]+t->I[3*i+1]*Jw[1][j]+t->I[3*i+2]*Jw[2][j];
    V3 Iw,wIw,Ia,f;mv(t->I,t->w,Iw);cr(t->w,Iw,wIw);mv(t->I,t->al,Ia);F(i,3)f[i]=t->m*t->ab[i];f[2]+=t->m*G;
    F(i,NV){F(j,NV){double x=0;F(k,3)x+=t->m*Jp[k][i]*Jp[k][j]+Jw[k][i]*IJ[k][j];M[i][j]+=x;}
      F(k,3)hh[i]+=Jp[k][i]*f[k]+Jw[k][i]*(wIw[k]+Ia[k]);}
  }
  F(i,12){M[6+i][6+i]+=.08;hh[6+i]+=1.8*dq_[i];}
  F(i,3){com[i]/=mtot;vcom[i]/=mtot;}
}
static int chol(double*A,int n){F(j,n){double*aj=A+j*n;double s=aj[j];F(k,j)s-=aj[k]*aj[k];if(s<=1e-14)return 0;s=sqrt(s);aj[j]=s;
  for(int i=j+1;i<n;i++){double*ai=A+i*n;double t=ai[j];F(k,j)t-=ai[k]*aj[k];ai[j]=t/s;}}return 1;}
static void cholsolve(const double*A,int n,double*b){F(i,n){double s=b[i];F(k,i)s-=A[i*n+k]*b[k];b[i]=s/A[i*n+i];}
  for(int i=n-1;i>=0;i--){double s=b[i];for(int k=i+1;k<n;k++)s-=A[k*n+i]*b[k];b[i]=s/A[i*n+i];}}

/* QP */
#define NM 36
#define MC 100
static int n;static double T[NV][NM],t0[NV],H[NM*NM],g_[NM];
static double C[MC][NM],d_[MC],cw[MC];static int nc;static unsigned char act[MC],actold[MC];static int oldkey=-1;
static double Y[NM],qdd[NV],tau[12];static int qpit;
static void addrow(const double*r,double b,double w){w*=w;F(i,n){double x=w*r[i];if(x==0)continue;F(j,i+1)H[i*n+j]+=x*r[j];g_[i]+=x*b;}}
static void taskJ(const double*J,double b,double w){double r[NM];F(j,n){double s=0;F(i,NV)s+=J[i]*T[i][j];r[j]=s;}F(i,NV)b-=J[i]*t0[i];addrow(r,b,w);}
static double *con(double d,double w){memset(C[nc],0,sizeof(double)*NM);d_[nc]=d;cw[nc]=w;return C[nc++];}

/* controller state */
static double psi,rr,Vset,sett,tstep,phi,Tst,bx,by,bn[2],lift[3],liftyaw,tgt[2],off,offy,zref,psin,phs;static int st,mode,nstep,tgtinit,ndown,late;
static double kf[2]={1,1};static double hist[2][64],vzh[64],aeh[64];static int hc,stticks;
static int nfall;
static double prog,lastd,lastg[2];static int hg;
static double T0,dyf;static double hA[32][18],Es[12],lagD;static int Dn;static double tilt[2],tbuf[2][24],tint[2];static int tn,tcnt;
static double distb;static double wkint;
static double errx,erry,copx,copy_;static double zslow;static double steplen;
static double evt[8];static double sw_e[6],swp,swr;static double rg[2][6][4],hq[32][12],ha[32][12];static int hn;
void regs(double*o){F(a,2)F(b,6)F(c,4)*o++=rg[a][b][c];}
void init(const double*p,int np){F(i,np)P[i]=p[i];mode=0;hg=0;kf[0]=kf[1]=1;tilt[0]=tilt[1]=0;tint[0]=tint[1]=0;tn=0;tcnt=0;prog=0;off=0;trunkm=P[P_TM];mode=0;T0=0;lagD=P[P_LAG];nfall=0;memset(Es,0,sizeof Es);distb=0;offy=0;hc=0;}
static int nfall;
void reset_(void){if(mode)nfall++;mode=0;}
static void startoff(double V,double r,double Ts,double W,int stl,double om,double*b){ /* offset of capture point at step start, step frame */
  double sg=stl?-1:1; /* other leg direction: stance left(1)-> other is right (-y) */
  double E=exp(om*Ts),c=cos(r*Ts),s=sin(r*Ts);
  double s1x=V*Ts,s1y=sg*W,s2x=V*Ts,s2y=-sg*W;
  /* num = E*conj(r)*s1 + s2 ; den = E^2 conj(r) - r */
  double nx=E*(c*s1x+s*s1y)+s2x,ny=E*(c*s1y-s*s1x)+s2y,dx=E*E*c-c,dy=-E*E*s-s,dd=dx*dx+dy*dy;
  b[0]=(nx*dx+ny*dy)/dd;b[1]=(ny*dx-nx*dy)/dd;
}
/* in: t x y z v3 rpy3 w3 q12 dq12 contact2(L,R) goal2 ; out cmd 12 ; dbg */
void step(const double*s,double*cmd,double*dbg){
  double t=s[0];double raw[2]={s[7],s[8]};V3 gy={s[10],s[11],s[12]};
  { /* tilt offset detection */
    double ro=raw[0]-tilt[0],pi_=raw[1]-tilt[1];double rd=gy[0]+tan(pi_)*(sin(ro)*gy[1]+cos(ro)*gy[2]),pd=cos(ro)*gy[1]-sin(ro)*gy[2];
    tint[0]+=rd*DT;tint[1]+=pd*DT;if(mode==0)tn=0;
    F(k,2){memmove(tbuf[k],tbuf[k]+1,23*8);tbuf[k][23]=raw[k]-tint[k];}
    if(tn<24)tn++;
    if(tn>=24){double df[2];int big=0;F(k,2){double a=0,b=0;F(i,8){a+=tbuf[k][16+i];b+=tbuf[k][i];}df[k]=(a-b)/8;if(fabs(df[k])>.02)big=1;}
      if(big)tcnt++;else tcnt=0;
      if(tcnt>=9){tilt[0]+=df[0];tilt[1]+=df[1];tn=0;tcnt=0;evt[0]=t;evt[1]=tilt[0];evt[2]=tilt[1];}}
  }
  if(mode==0){memset(hA,0,sizeof hA);}
  Dn=(int)(lagD+.5);double dp=P[P_DP]*Dn*DT;double dvv[18]={0};F(k,Dn)F(i,18)dvv[i]+=hA[31-k][i]*DT*P[P_DV];
  F(i,3){pb[i]=s[1+i];vb[i]=s[4+i];wb[i]=gy[i];}
  rpy[0]=raw[0]-tilt[0];rpy[1]=raw[1]-tilt[1];rpy[2]=s[9];
  {double rd=wb[0]+tan(rpy[1])*(sin(rpy[0])*wb[1]+cos(rpy[0])*wb[2]),pd=cos(rpy[0])*wb[1]-sin(rpy[0])*wb[2],yd=(sin(rpy[0])*wb[1]+cos(rpy[0])*wb[2])/cos(rpy[1]);
   rpy[0]+=dp*rd;rpy[1]+=dp*pd;rpy[2]+=dp*yd;}
  F(i,12){q_[i]=s[13+i]+dp*s[25+i];dq_[i]=s[25+i]+clampd(dvv[6+i],-3,3);}
  F(i,3){pb[i]+=dp*vb[i];vb[i]+=clampd(dvv[i],-.2,.2);wb[i]+=clampd(Rb[i]*dvv[3]+Rb[3+i]*dvv[4]+Rb[6+i]*dvv[5],-1,1);}
  int con_[2]={s[38]>.5,s[37]>.5}; /* R,L */
  double gx=s[39],gyy=s[40];
  kin();
  double yaw=rpy[2];
  /* progress */
  double gd=hypot(gx-pb[0],gyy-pb[1]);
  if(hg&&(fabs(lastg[0]-gx)+fabs(lastg[1]-gyy)<.05))prog+=lastd-gd;
  hg=1;lastd=gd;lastg[0]=gx;lastg[1]=gyy;
  if(mode==0){mode=1;T0=t;psi=yaw;rr=0;Vset=0;st=0;nstep=0;zref=pb[2];oldkey=-1;late=0;off=clampd(off,-.05,.02);distb=0;hc=0;stticks=0;memset(qdd,0,sizeof qdd);}
  double el=t-T0;
  /* heading and pace */
  double be=wrap(atan2(gyy-pb[1],gx-pb[0])-psi);double sp=hypot(vcom[0],vcom[1]);
  double rw=2.5*be,rm=P[P_RMAX];double am=P[P_ALAT]/fmax(sp,.5);if(am<rm)rm=am;if(distb>0)rm*=.7;rw=clampd(rw,-rm,rm);
  {double dy=wrap(psi-yaw);if(mode==1)dyf=0;dyf+=(dy-dyf)*DT/.27;rw-=clampd(2.0*dyf,-.4,.4);rw=clampd(rw,-rm,rm);}
  if(mode==1)rw=0;
  rr+=clampd(rw-rr,-2*DT,2*DT);psi=psi+rr*DT;
  double vt=P[P_VMAX]-.18*clampd((lagD-4.3)/.8,0,1)-.12*fmin(nfall,4);int weak=-1;if(kf[0]<.8&&kf[0]<kf[1]-.12)weak=0;if(kf[1]<.8&&kf[1]<kf[0]-.12)weak=1;
  if(weak>=0)vt=fmin(vt,P[P_WKV]-1.2*clampd(.52-kf[weak],0,.2)-.1*fmin(nfall,3));
  if(P[P_PACE]>0&&t>10){double need=(P[P_PACE]-prog)/fmax(40-t,.5);double vv=need/P[P_VGAIN];if(vv<vt)vt=fmax(vv,1.0);}
  double fac=clampd(1.2-.55*fabs(be),.45,1);vt*=fac;
  if(fabs(be)>.6){double sb_=fabs(be)>1.57?1:fabs(sin(be));double vc=P[P_RMAX]*gd/(2*sb_)*.5;vt=fmin(vt,fmax(vc,.35));}
  if(distb>0){vt=fmin(vt,P[P_VMAX]*.88);distb-=DT;}
  Vset+=clampd(vt-Vset,-1.5*DT,P[P_ACC]*DT);
  /* height */
  double zt=P[P_Z]+(weak>=0?P[P_WKZ]:0);if(mode==2&&steplen>.58)zt-=clampd((steplen-.58)*P[P_LOWER],0,.06);
  if(mode==2&&phi>1)zt-=.06;zref+=clampd(zt-zref,(mode==2&&phi>1?-.7:-.35)*DT,.35*DT);
  double om=sqrt(G/clampd(com[2],.6,1.2));
  /* transitions */
  double Ts=P[P_T];double W=P[P_W];
  if(mode==1&&el>.62){mode=2;st=0;/*right stance, left swings*/
    Tst=Ts;phi=0;tstep=0;tgtinit=0;psin=psi;double b[2];Vset=.35;startoff(Vset,0,Ts,W,st,om,b);
    bx=cos(psi)*b[0]-sin(psi)*b[1];by=sin(psi)*b[0]+cos(psi)*b[1];phs=psi;int sw=1-st;F(i,3)lift[i]=ank[sw][i];liftyaw=atan2(Rf[sw][3],Rf[sw][0]);stticks=0;}
  else if(mode==2){
    int sw=1-st;double td=hypot(ank[sw][0]-tgt[0],ank[sw][1]-tgt[1]);
    int touch=con_[sw]&&((phi>.85)||(phi>.6&&td<.22));
    int force=(tstep>Tst+.15)&&phi>1;
    if(force&&!touch)late++;
    if(touch||force){
      st=sw;sw=1-st;nstep++;evt[3]=tstep;evt[4]=td;phs=psin;
      bx=cos(phs)*bn[0]-sin(phs)*bn[1];by=sin(phs)*bn[0]+cos(phs)*bn[1];
      phi=0;tstep=0;Tst=Ts;tgtinit=0;F(i,3)lift[i]=ank[sw][i];liftyaw=atan2(Rf[sw][3],Rf[sw][0]);stticks=0;hc=0;
    }
  }
  /* capture point */
  double cyf=0,syf=0;V3 S={0,0,0};int k2=mode==1;
  int s0=st;double fy=atan2(Rf[s0][3],Rf[s0][0]);cyf=cos(fy);syf=sin(fy);
  double piv[2]={ank[s0][0]+P[P_PIV]*cyf,ank[s0][1]+P[P_PIV]*syf};
  if(k2){F(i,2)S[i]=.5*(ank[0][i]+ank[1][i]);S[0]+=.0235*cyf;S[1]+=.0235*syf;}else{S[0]=piv[0];S[1]=piv[1];}
  V3 L={0,0,0};F(b,7){V3 r={B[b].c[0]-S[0],B[b].c[1]-S[1],B[b].c[2]},p,o,o2;F(i,3)p[i]=B[b].m*B[b].vc[i];cr(r,p,o);mv(B[b].I,B[b].w,o2);F(i,3)L[i]+=o[i]+o2[i];}
  double h=com[2];double vx=L[1]/(mtot*h),vy=-L[0]/(mtot*h);double xi[2]={com[0]+vx/om,com[1]+vy/om};
  double cop[2];
  if(k2){double a=clampd(el/.6,0,1);a=a*a*(3-2*a);double b[2];startoff(.35,0,Ts,W,0,om,b);
    double pr[2]={ank[0][0]+P[P_PIV]*cos(psi),ank[0][1]+P[P_PIV]*sin(psi)};
    double tx=pr[0]+cos(psi)*b[0]*.6-sin(psi)*(b[1]),ty=pr[1]+sin(psi)*b[0]*.6+cos(psi)*(b[1]);
    double rx_=S[0]*(1-a)+a*tx,ry_=S[1]*(1-a)+a*ty;
    double ex=xi[0]-rx_,ey=xi[1]-ry_;cop[0]=rx_+2.2*ex;cop[1]=ry_+2.2*ey;
    double dx=cop[0]-S[0],dy=cop[1]-S[1],lx=cyf*dx+syf*dy,ly=-syf*dx+cyf*dy;lx=clampd(lx,-.065,.065);ly=clampd(ly,-.14,.14);
    cop[0]=S[0]+cyf*lx-syf*ly;cop[1]=S[1]+syf*lx+cyf*ly;errx=ex;erry=ey;
  }else{
    double e0=exp(om*tstep);double d[2]={xi[0]-piv[0],xi[1]-piv[1]};double ex=d[0]-bx*e0,ey=d[1]-by*e0;
    double kc=P[P_KCOP],lo=P[P_CLO]-P[P_PIV],hi=P[P_FWDC]-P[P_PIV];if(weak==st)hi=fmin(hi,.055);
    double lx=clampd(kc*(cyf*ex+syf*ey),lo,hi),ly=clampd(kc*(-syf*ex+cyf*ey),-.035,.035);
    cop[0]=piv[0]+cyf*lx-syf*ly;cop[1]=piv[1]+syf*lx+cyf*ly;
    double cs=cos(phs),sn=sin(phs);errx=cs*ex+sn*ey;erry=-sn*ex+cs*ey;
    if(hypot(errx,erry)>.10&&nstep>4&&tstep<.1)distb=1.0;
    /* prediction to the end of the step */
    double tl=fmax((.92-phi)*Tst,0);double X=d[0],Yy=d[1],tt=tstep;int N=6;double hs=tl/N;
    F(i,N){double e=exp(om*tt);double x1=X-bx*e,y1=Yy-by*e;double a=clampd(kc*(cyf*x1+syf*y1),lo,hi),b=clampd(kc*(-syf*x1+cyf*y1),-.035,.035);
      double cx=cyf*a-syf*b,cy=syf*a+cyf*b,ee=exp(om*hs);X=cx+(X-cx)*ee;Yy=cy+(Yy-cy)*ee;tt+=hs;}
    if(tstep<DT*1.5&&nstep>3){off=clampd(off+.3*clampd(errx,-.08,.08),-.10,.12);}
    if(phi<.97){
      int sw=1-st;psin=psi+rr*tl;double b[2];startoff(Vset,rr,Ts,W*(1),sw,om,b);bn[0]=b[0];bn[1]=b[1];
      double cn=cos(psin),snn=sin(psin);double fx=X-(cn*(b[0]-off)-snn*b[1]),fy_=Yy-(snn*(b[0]-off)+cn*b[1]);
      double sg=st?-1:1;double u=cs*fx+sn*fy_,v=sg*(-sn*fx+cs*fy_);
      if(phi<.7){double r=fmax(u/.66,fabs(v)/.34);double Td=Ts*clampd(r>1?1/r:1,.8,1);Tst+=clampd(Td-Tst,-.5*DT,.5*DT);}
      if(weak==st)u*=1;
      u=clampd(u,-.45,.80);v=clampd(v,P[P_SEP]-.05,.56);
      fx=cs*u-sn*sg*v;fy_=sn*u+cs*sg*v;steplen=.9*steplen+.1*fabs(u);
      double tx=piv[0]+fx-P[P_PIV]*cn,ty=piv[1]+fy_-P[P_PIV]*snn;
      if(!tgtinit){tgt[0]=tx;tgt[1]=ty;tgtinit=1;}else{tgt[0]+=(tx-tgt[0])/8;tgt[1]+=(ty-tgt[1])/8;}
    }
  }
  copx=cop[0];copy_=cop[1];
  /* ---- QP ---- */
  int nf=k2?2:1;int fl[2]={k2?0:st,1};n=12+12*nf;
  double Jc[24][NV];V3 rc[8];
  F(f,nf)F(c,4){int s1=fl[f];V3 l={c&1?.1:-.053,c&2?.055:-.055,-.06},o;mv(Rf[s1],l,o);F(i,3)rc[4*f+c][i]=ank[s1][i]+o[i];jacp(s1,6,rc[4*f+c],&Jc[12*f+3*c]);}
  double Mb[36];F(i,6)F(j,6)Mb[6*i+j]=M[i][j];chol(Mb,6);
  memset(T,0,sizeof T);memset(t0,0,sizeof t0);
  F(j,n){double r[6];if(j<12)F(i,6)r[i]=-M[i][6+j];else F(i,6)r[i]=Jc[j-12][i];cholsolve(Mb,6,r);F(i,6)T[i][j]=r[i];}
  {double r[6];F(i,6)r[i]=-hh[i];cholsolve(Mb,6,r);F(i,6)t0[i]=r[i];}
  F(j,12)T[6+j][j]=1;
  memset(H,0,sizeof H);memset(g_,0,sizeof g_);nc=0;
  F(j,n)H[j*n+j]=j<12?1e-4:1e-5;
  double J[3][NV];
  F(f,nf){int s1=fl[f];V3 l={.1,0,-.06},o,x,v,a;mv(Rf[s1],l,o);F(i,3)x[i]=ank[s1][i]+o[i];ptacc(ank[s1],vank[s1],aank[s1],wf[s1],alf[s1],x,v,a);
    jacp(s1,6,x,J);double wt=300;F(i,3)taskJ(J[i],-20*v[i]-a[i]+(i==2?0*(0-x[2]):0),wt);
    jacw(s1,6,J);V3 yx={-syf,cyf,0},xx={cyf,syf,0};double Jr[NV];
    double qa=q_[6*s1+1];double wp=300;if(P[P_TOE]>0&&qa<QLO[1]+P[P_TOE]&&!k2)wp=5;
    #define ROT(A,val,wgt) {double bb=0;F(j,NV)Jr[j]=A[0]*J[0][j]+A[1]*J[1][j]+A[2]*J[2][j];F(i,3)bb+=A[i]*alf[s1][i];taskJ(Jr,(val)-bb,wgt);}
    double wp_=yx[0]*wf[s1][0]+yx[1]*wf[s1][1],wr_=xx[0]*wf[s1][0]+xx[1]*wf[s1][1];
    ROT(yx,-20*wp_,wp) ROT(xx,-20*wr_,300) V3 zz={0,0,1};ROT(zz,-20*wf[s1][2],300)
  }
  double azc;
  {double Jm[NV];double bias=0;memset(Jm,0,sizeof Jm);F(b,7){jacp(B[b].leg,B[b].nj,B[b].c,J);F(j,NV)Jm[j]+=B[b].m/mtot*J[2][j];bias+=B[b].m/mtot*B[b].ab[2];}
   double ez=zref-pb[2];double vzr=clampd(6.8*ez,-.5,P[P_CLIMB]);azc=clampd(22*(vzr-vcom[2]),P[P_AZLO],14);taskJ(Jm,azc-bias,(!k2&&phi>.6)?30:100);}
  F(k,2){double r[NM]={0};F(c,4*nf)r[12+3*c+2]=(rc[c][k]-cop[k]);addrow(r,0,k2?10:P[P_WCOP]);}
  {jacw(-1,0,J);V3 wW;mv(Rb,wb,wW);double c=cos(yaw),s_=sin(yaw);double er=-rpy[0],ep=P[P_LEAN]*clampd(Vset/2,0,1)-rpy[1],ey=wrap(psi-yaw);
   double wx=c*wW[0]+s_*wW[1],wy=-s_*wW[0]+c*wW[1];double soft=distb>0?.7:1;double Jr[NV];
   F(j,NV)Jr[j]=c*J[0][j]+s_*J[1][j];taskJ(Jr,soft*160*er-24*wx,20);
   F(j,NV)Jr[j]=-s_*J[0][j]+c*J[1][j];taskJ(Jr,soft*160*ep-24*wy,P[P_WTR]);
   taskJ(J[2],P[P_HK]*ey-P[P_HD]*(wW[2]-rr),P[P_WYAW]);}
  if(!k2){int sw=1-st;double ph=fmin(phi,1),w=M_PI/Tst;double a=.5*(1-cos(M_PI*ph)),ad=ph<1?.5*w*sin(M_PI*ph):0,add=ph<1?.5*w*w*cos(M_PI*ph):0;
    double cs=cos(phs),sn=sin(phs),sg=st?-1:1;
    /* bow */
    double mx=.5*(lift[0]+tgt[0])-ank[st][0],my=.5*(lift[1]+tgt[1])-ank[st][1];double sep=sg*(-sn*mx+cs*my);double bow=clampd(P[P_SEP]-sep,0,.14)*sg;
    double sb=sin(M_PI*ph),b0=sb*sb,b1=ph<1?w*sin(2*M_PI*ph):0,b2=ph<1?2*w*w*cos(2*M_PI*ph):0;
    double bd[2]={-sn*bow,cs*bow};V3 pd,vd,ac;
    F(i,2){double D=tgt[i]-lift[i];pd[i]=lift[i]+D*a+bd[i]*b0;vd[i]=D*ad+bd[i]*b1;ac[i]=D*add+bd[i]*b2;}
    double H0=P[P_LIFT],D=.058-lift[2];{double u=.42,z0=lift[2],top=.058+H0,D2,x;if(ph<u){x=ph/u;D2=top-z0;}else if(ph<.55){x=1;D2=0;z0=top;}else{x=(ph-.55)/.45;u=.45;D2=.056-top;z0=top;}
     double k=M_PI/(u*Tst);pd[2]=z0+D2*.5*(1-cos(M_PI*x));vd[2]=D2*.5*k*sin(M_PI*x);ac[2]=D2*.5*k*k*cos(M_PI*x);}
    if(phi>=1){double ov=(phi-1)*Tst;pd[2]=.058-.8*ov;vd[2]=-.8;ac[2]=0;}
    F(i,3){sw_e[i]=ank[sw][i]-pd[i];sw_e[3+i]=vank[sw][i]-vd[i];}
    jacp(sw,6,ank[sw],J);double wz=ph<.5?12:ph<.6?15:60;
    {double tr=fmax((P[P_PHX]-phi)*Tst,.10);double A2[2];F(i,2){double y=ank[sw][i],a=6*(tgt[i]-y)/(tr*tr)-4*vank[sw][i]/tr;double am_=phi<.5?fmax(20,P[P_AMX]*hypot(tgt[0]-lift[0],tgt[1]-lift[1])/(Tst*Tst)):130;a=clampd(a,-am_,am_);A2[i]=a;}
     double af=cs*A2[0]+sn*A2[1],al_=0,bf=0,bl=0;F(i,2){double e=i?cs:-sn;al_+=e*(ac[i]+500*(pd[i]-ank[sw][i])+40*(vd[i]-vank[sw][i]));bl+=e*aank[sw][i];bf+=(i?sn:cs)*aank[sw][i];}
     double Jr[NV];F(j,NV)Jr[j]=cs*J[0][j]+sn*J[1][j];taskJ(Jr,af-bf,P[P_WSW]);F(j,NV)Jr[j]=-sn*J[0][j]+cs*J[1][j];taskJ(Jr,al_-bl,P[P_WLAT]);}
    taskJ(J[2],ac[2]+600*(pd[2]-ank[sw][2])+45*(vd[2]-vank[sw][2])-aank[sw][2],wz);
    jacw(sw,6,J);double fyw=atan2(Rf[sw][3],Rf[sw][0]);double toe=sw?-P[P_TIN]:P[P_TIN];double yd=liftyaw+wrap(psin+toe-liftyaw)*a,c=cos(fyw),s_=sin(fyw);
    double rol=atan2(Rf[sw][7],Rf[sw][8]),pit=-asin(clampd(Rf[sw][6],-1,1));int s1=sw;double Jr[NV];swp=pit;swr=rol;
    V3 xx={c,s_,0},yx={-s_,c,0},zz={0,0,1};double w1=xx[0]*wf[sw][0]+xx[1]*wf[sw][1],w2=yx[0]*wf[sw][0]+yx[1]*wf[sw][1];
    ROT(xx,-500*rol-40*w1,2) ROT(yx,-500*pit-40*w2,2) ROT(zz,400*wrap(yd-fyw)+36*(wrap(psin+toe-liftyaw)*ad-wf[sw][2]),1)
  }
  /* constraints */
  double TA[12][NM],ta0[12];
  F(i,12){F(j,n){double x=0;F(k,NV)x+=M[6+i][k]*T[k][j];if(j>=12)x-=Jc[j-12][6+i];TA[i][j]=x;}double x=hh[6+i];F(k,NV)x+=M[6+i][k]*t0[k];ta0[i]=x;}
  F(i,12){double lim=.985*TMAX[i%6];if(i%6==2)lim*=clampd(kf[i/6],.3,1);double*c=con(lim-ta0[i],100);F(j,n)c[j]=TA[i][j];c=con(lim+ta0[i],100);F(j,n)c[j]=-TA[i][j];}
  F(c,4*nf){int b=12+3*c;double mu=P[P_MU];con(0,30)[b+2]=-1;
    F(k,2)F(sg,2){double*r=con(0,30);r[b+k]=sg?-1:1;r[b+2]=-mu;}}
  if(nf==1)F(sg,2){double fz0=0;double*r=con(0,60);F(c,4){double x=rc[c][0]-cop[0],y=rc[c][1]-cop[1];r[12+3*c]=(sg?1:-1)*y;r[12+3*c+1]=(sg?-1:1)*x;r[12+3*c+2]=-P[P_MZ];}}
  F(i,12){double lo=QLO[i%6]+.02,hi=QHI[i%6]-.02;if(i%6==2)lo=.08;double kk=20,k1=40;if(i%6==1&&!k2&&i/6==st){kk=P[P_AKK];lo=QLO[1]+.005;}
    con(k1*(kk*(hi-q_[i])-dq_[i]),20)[i]=1;con(-k1*(kk*(lo-q_[i])-dq_[i]),20)[i]=-1;}
  int key=nf*10+st;int keepY=key==oldkey;oldkey=key;
  int it;static double HH[NM*NM],Yp[NM],CY[MC],CD[MC];
  if(!keepY)memset(Yp,0,sizeof Yp);
  F(k,nc){double v=-d_[k];F(j,n)v+=C[k][j]*Yp[j];CY[k]=v;}
  if(!keepY)F(k,nc)act[k]=0;
  for(it=0;it<25;it++){memcpy(HH,H,sizeof(double)*n*n);memcpy(Y,g_,sizeof(double)*n);
    F(k,nc)if(act[k]){double w=cw[k]*cw[k];F(i,n){double x=w*C[k][i];if(x==0)continue;F(j,i+1)HH[i*n+j]+=x*C[k][j];Y[i]+=x*d_[k];}}
    chol(HH,n);cholsolve(HH,n,Y);int ch=0;
    F(k,nc){double v=-d_[k];F(j,n)v+=C[k][j]*Y[j];CD[k]=v-CY[k];if((v>1e-9)!=act[k])ch++;}
    if(!ch){memcpy(Yp,Y,sizeof Y);break;}
    /* exact line search on the convex piecewise quadratic */
    double D[NM];F(i,n)D[i]=Y[i]-Yp[i];double q0=0,q1=0;
    F(i,n){double hy=0,hd=0;F(j,n){double hij=j<=i?H[i*n+j]:H[j*n+i];hy+=hij*Yp[j];hd+=hij*D[j];}q0+=D[i]*(hy-g_[i]);q1+=D[i]*hd;}
    double lo=0,hi=1.;F(b,34){double al=b==0?1.:.5*(lo+hi),f=q0+al*q1;F(k,nc){double v=CY[k]+al*CD[k];if(v>0)f+=cw[k]*cw[k]*v*CD[k];}if(f<=0){lo=al;if(b==0)break;}else hi=al;}
    double al=lo>0?lo:hi;F(i,n)Yp[i]+=al*D[i];F(k,nc){CY[k]+=al*CD[k];act[k]=CY[k]>1e-9;}
    if(it==24)memcpy(Y,Yp,sizeof Y);}
  qpit=it;
  F(i,NV){double x=t0[i];F(j,n)x+=T[i][j]*Y[j];qdd[i]=x;}
  int sat=-1;double worst=0;
  F(i,12){double x=ta0[i];F(j,n)x+=TA[i][j]*Y[j];tau[i]=x;double f=i%6==2?clampd(kf[i/6],.3,1.1):1;cmd[i]=clampd(x/(TMAX[i%6]*f),-1,1);if(fabs(cmd[i])>worst){worst=fabs(cmd[i]);sat=i;}if(isnan(cmd[i]))cmd[i]=0;}
  /* expected vertical com acceleration */
  double fzq=0,mzq=0;F(c,4){fzq+=Y[12+3*c+2];mzq+=(rc[c][0]-cop[0])*Y[13+3*c]-(rc[c][1]-cop[1])*Y[12+3*c];}
  double az=0;F(c,4*nf)az+=Y[12+3*c+2];az=az/mtot-G;
  F(i,63){vzh[i]=vzh[i+1];aeh[i]=aeh[i+1];}vzh[63]=vcom[2];aeh[63]=az;if(hc<1000)hc++;stticks++;
  double sf=0;
  if(mode==2&&nstep>2&&hc>28&&q_[6*st+2]>.35){double aa=(vzh[63]-vzh[49])/(14*DT),ae=0;F(i,14)ae+=aeh[63-4-i];ae/=14;sf=aa-ae;
    double lev=fabs(og[st][2][0]-copx)*fabs(cos(psi))+0;lev=fabs((og[st][2][0]-copx)*cos(psi)+(og[st][2][1]-copy_)*sin(psi));double tk=tau[6*st+2];
    if(fabs(tk)>60&&t>9.5){double rt=1+mtot*sf*lev/fabs(tk);double tg=clampd(kf[st]*clampd(rt,.3,1.5),.36,1.1);kf[st]+=.03*(tg-kf[st]);}}
  {double av=.5*(kf[0]+kf[1]);if(mode==2&&t>10&&fabs(kf[0]-kf[1])<.12){if(av<.93)trunkm=fmin(trunkm+DT*25*(.97-av),P[P_TM]+16);else if(av>1.05&&trunkm>P[P_TM])trunkm-=DT*2;}}
  if(mode==2){phi+=DT/Tst;tstep+=DT;}
  F(i,31){memcpy(hq[i],hq[i+1],96);memcpy(ha[i],ha[i+1],96);}F(i,12){hq[31][i]=s[25+i];ha[31][i]=qdd[6+i];}hn=mode==2&&tstep>0?hn+1:0;if(tstep<DT)hn=0;
  F(i,31)memcpy(hA[i],hA[i+1],144);F(i,18)hA[31][i]=clampd(qdd[i],-400,400);
  if(hn>30&&phi<.85){F(sf_,11)F(jj,2){int i=6*(1-st)+2+jj;double a=hq[31][i]-hq[21][i],p=0;F(k,10)p+=ha[30-sf_-k][i]*DT;Es[sf_]+=(a-p)*(a-p)-.0005*Es[sf_];}
    if(t>1.6){int b=0;F(k,11)if(Es[k]<Es[b])b=k;double x=b;if(b>0&&b<10){double u=Es[b-1],v=Es[b],w=Es[b+1];x+=.5*(u-w)/(u-2*v+w+1e-12);}lagD+=.004*(clampd(x,1,9)-lagD);}}
  if(hn>26)F(i,12){int lg=i/6;double (*r)=rg[lg==st][i%6];double a=(hq[31][i]-hq[21][i])/(10*DT),p=0;F(k,10)p+=ha[30-4-k][i]/10;r[0]+=a*p;r[1]+=p*p;r[2]+=a-p;r[3]+=1;}
  double db[]={mode,nstep,st,phi,errx,erry,off,Vset,sp,pb[2],zref,rpy[0],rpy[1],q_[6*st+1],q_[6*st+2],qpit,sat,worst,kf[0],kf[1],evt[3],evt[4],late,prog,sf,ank[1-st][2],wf[st][2],hypot(vank[st][0],vank[st][1]),steplen,be,evt[0],evt[1],evt[2],tstep,ank[st][2],wrap(psi-yaw),sw_e[0],sw_e[1],sw_e[2],sw_e[3],sw_e[4],sw_e[5],fzq,mzq,swp,swr,lagD,trunkm};
  F(i,(int)(sizeof db/sizeof*db))dbg[i]=db[i];
}
