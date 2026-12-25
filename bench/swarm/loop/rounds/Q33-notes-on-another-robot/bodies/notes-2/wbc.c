#include <math.h>
#include <string.h>
#include <stdlib.h>
#define NV 18
#define NX 42
typedef double V3[3]; typedef double M3[3][3];
#define PARAMS \
X(V,2.1) X(T,0.30) X(W,0.20) X(H,0.86) X(accV,1.25) X(piv,0.025) X(kcop,2.0) X(cb,0.068) X(cf,0.066) X(cl,0.042) \
X(hs,0.075) X(vtd,0.35) X(tp,0.006) X(tv,0.004) X(mu,0.8) X(tw,0.15) X(mt,41.6) X(zt,0.20) X(xt,0.0) X(Ix,1.5) X(Iy,1.35) X(Iz,0.47) \
X(wtau,0.003) X(kpt,160) X(kdt,24) X(kpy,100) X(kdy,18) X(wyaw,1) X(wtr,20) X(wsw,3) X(wso,2) X(pass,0.19) X(vcap,0.3) X(smax,0.72) X(smid,0.66) \
X(offg,0.3) X(weak,1) X(turn,0.7) X(alat,1.1) X(dly,5) X(pace,1) X(kest,0.05) X(offlo,-0.06) X(offhi,0.12) X(wcop,120) X(Vshove,9) X(Vw,1.9) X(hw,0.02) X(ref,1) X(toe,0.0) X(vdist,0.75) X(vstep,0.18) X(vmin,1.6) X(rslew,2.0) X(rgain,2.5) X(azmax,7) X(wzl,45) X(wcz,70) X(ndrop,0.54) X(kdrop,0.4)
#define X(n,v) static double P_##n=v;
PARAMS
#undef X
int set_param(const char*n,double v){
#define X(a,b) if(!strcmp(n,#a)){P_##a=v;return 1;}
PARAMS
#undef X
return 0;}
static const double LIM[12]={60,95,240,240,190,120,60,95,240,240,190,120};
#define D2R (M_PI/180)
static const double QLO[12]={-15*D2R,-45*D2R,0.08,-75*D2R,-28*D2R,-25*D2R,-15*D2R,-45*D2R,0.08,-75*D2R,-28*D2R,-25*D2R};
static const double QHI[12]={15*D2R,45*D2R,115*D2R,55*D2R,28*D2R,25*D2R,15*D2R,45*D2R,115*D2R,55*D2R,28*D2R,25*D2R};
static const double G=9.81, SOLE=0.06;
static double clampd(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void cross(const V3 a,const V3 b,V3 c){V3 r={a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};memcpy(c,r,sizeof r);}
static double dot(const V3 a,const V3 b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static void mv(M3 A,const V3 v,V3 o){V3 r;for(int i=0;i<3;i++)r[i]=A[i][0]*v[0]+A[i][1]*v[1]+A[i][2]*v[2];memcpy(o,r,sizeof r);}
static void mm(M3 A,M3 B,M3 C){M3 R;for(int i=0;i<3;i++)for(int j=0;j<3;j++)R[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,R,sizeof R);}
static void rot(int ax,double a,M3 R){double c=cos(a),s=sin(a);int i=(ax+1)%3,j=(ax+2)%3;memset(R,0,sizeof(M3));R[ax][ax]=1;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
/* ---- model ---- */
typedef struct{ double m; V3 c; double Jv[3][NV],Jw[3][NV]; V3 v,w,ab,wb; M3 I; } Body;
static Body B[7];
static struct{ V3 p,v,w,ab,wb; M3 R; double Jv[3][NV],Jw[3][NV]; } F[2]; /* ankle frames, 0=right 1=left */
static double Mm[NV][NV],hh[NV],Jc[3][NV]; static V3 com,comv,comb; static double mtot; static double qd[NV];
static double payload=0;
static void setI(Body*b,M3 R,double a,double bb,double c){double d[3]={a,bb,c};for(int i=0;i<3;i++)for(int j=0;j<3;j++){b->I[i][j]=0;for(int k=0;k<3;k++)b->I[i][j]+=R[i][k]*d[k]*R[j][k];}}
static void model(const double*pos,const double*vel,const double*rpy,const double*wbody,const double*q,const double*dq){
  M3 Rb,Ra; rot(2,rpy[2],Rb);rot(1,rpy[1],Ra);mm(Rb,Ra,Rb);rot(0,rpy[0],Ra);mm(Rb,Ra,Rb);
  V3 w0;mv(Rb,wbody,w0);
  for(int i=0;i<3;i++){qd[i]=vel[i];qd[3+i]=w0[i];} for(int i=0;i<12;i++)qd[6+i]=dq[i];
  memset(B,0,sizeof B);
  Body*b=&B[0]; b->m=P_mt+payload; V3 l={P_xt,0,P_zt},r,t; mv(Rb,l,r);
  double s=b->m/P_mt; setI(b,Rb,P_Ix*s,P_Iy*s,P_Iz*s);
  #define PT(r_,JV,JW,vv,ab_,al,ww,pv,pa) 
  for(int i=0;i<3;i++){b->c[i]=pos[i]+r[i];b->Jv[i][i]=1;b->Jw[i][3+i]=1;b->w[i]=w0[i];}
  /* w x r columns: d/dw = e x r */
  for(int k=0;k<3;k++){V3 e={0,0,0};e[k]=1;cross(e,r,t);for(int i=0;i<3;i++)b->Jv[i][3+k]=t[i];}
  cross(w0,r,t);for(int i=0;i<3;i++)b->v[i]=vel[i]+t[i];cross(w0,t,b->ab);
  for(int L=0;L<2;L++){
    int o=6+6*L; double Jv[3][NV]={{0}},Jw[3][NV]={{0}}; V3 p,v,w,a,al={0,0,0}; M3 R; memcpy(R,Rb,sizeof R); memcpy(w,w0,sizeof w);
    V3 h={0,L?0.105:-0.105,-0.05}; mv(Rb,h,r);
    for(int i=0;i<3;i++){p[i]=pos[i]+r[i];Jv[i][i]=1;Jw[i][3+i]=1;}
    for(int k=0;k<3;k++){V3 e={0,0,0};e[k]=1;cross(e,r,t);for(int i=0;i<3;i++)Jv[i][3+k]=t[i];}
    cross(w0,r,t);for(int i=0;i<3;i++)v[i]=vel[i]+t[i];cross(w0,t,a);
    static const int ax[6]={2,0,1,1,1,0}, ji[6]={5,4,3,2,1,0};
    static const double ms[3]={6.1,4.1,1.6}; static const V3 cs[3]={{0,0,-0.24},{0,0,-0.18},{0.0235,0,-0.035}}; static const V3 ls[2]={{0,0,-0.48},{0,0,-0.36}};
    static const double Is[3][3]={{0.12,0.12,0.012},{0.046,0.046,0.006},{0.003,0.005,0.005}};
    for(int j=0;j<6;j++){
      int c=o+ji[j]; V3 e={R[0][ax[j]],R[1][ax[j]],R[2][ax[j]]}; V3 ed={e[0]*qd[c],e[1]*qd[c],e[2]*qd[c]};
      cross(w,ed,t); for(int i=0;i<3;i++){al[i]+=t[i];Jw[i][c]=e[i];} for(int i=0;i<3;i++)w[i]+=ed[i];
      rot(ax[j],q[6*L+ji[j]],Ra);mm(R,Ra,R);
      int bi=j==2?0:j==3?1:j==5?2:-1; if(bi<0)continue;
      for(int pass=0;pass<2;pass++){ /* 0: com of the link, 1: move on to the next joint */
        if(pass==1&&bi==2)break;
        mv(R,pass?ls[bi]:cs[bi],r);
        double Jn[3][NV]; memcpy(Jn,Jv,sizeof Jn);
        for(int k=0;k<NV;k++){V3 jw={Jw[0][k],Jw[1][k],Jw[2][k]};if(k<3)continue;cross(jw,r,t);for(int i=0;i<3;i++)Jn[i][k]+=t[i];}
        V3 wr,wwr,ar;cross(w,r,wr);cross(w,wr,wwr);cross(al,r,ar);
        if(!pass){Body*b=&B[1+3*L+bi];b->m=ms[bi];memcpy(b->Jv,Jn,sizeof Jn);memcpy(b->Jw,Jw,sizeof Jw);setI(b,R,Is[bi][0],Is[bi][1],Is[bi][2]);
          for(int i=0;i<3;i++){b->c[i]=p[i]+r[i];b->v[i]=v[i]+wr[i];b->ab[i]=a[i]+ar[i]+wwr[i];b->w[i]=w[i];b->wb[i]=al[i];}}
        else{memcpy(Jv,Jn,sizeof Jn);for(int i=0;i<3;i++){p[i]+=r[i];v[i]+=wr[i];a[i]+=ar[i]+wwr[i];}}
      }
    }
    memcpy(F[L].p,p,sizeof p);memcpy(F[L].v,v,sizeof v);memcpy(F[L].w,w,sizeof w);memcpy(F[L].ab,a,sizeof a);memcpy(F[L].wb,al,sizeof al);memcpy(F[L].R,R,sizeof R);memcpy(F[L].Jv,Jv,sizeof Jv);memcpy(F[L].Jw,Jw,sizeof Jw);
  }
  memset(Mm,0,sizeof Mm);memset(hh,0,sizeof hh);memset(Jc,0,sizeof Jc);mtot=0;for(int i=0;i<3;i++)com[i]=comv[i]=comb[i]=0;
  for(int n=0;n<7;n++){b=&B[n];mtot+=b->m;V3 Iw,g,ia;mv(b->I,b->w,Iw);cross(b->w,Iw,g);mv(b->I,b->wb,ia);
    double IJ[3][NV];for(int i=0;i<3;i++)for(int k=0;k<NV;k++)IJ[i][k]=b->I[i][0]*b->Jw[0][k]+b->I[i][1]*b->Jw[1][k]+b->I[i][2]*b->Jw[2][k];
    for(int i=0;i<3;i++){com[i]+=b->m*b->c[i];comv[i]+=b->m*b->v[i];comb[i]+=b->m*b->ab[i];for(int k=0;k<NV;k++)Jc[i][k]+=b->m*b->Jv[i][k];}
    for(int r_=0;r_<NV;r_++){double s=0;for(int i=0;i<3;i++)s+=b->Jv[i][r_]*b->m*(b->ab[i]+(i==2?G:0))+b->Jw[i][r_]*(ia[i]+g[i]);hh[r_]+=s;
      for(int c=0;c<=r_;c++){double s2=0;for(int i=0;i<3;i++)s2+=b->m*b->Jv[i][r_]*b->Jv[i][c]+b->Jw[i][r_]*IJ[i][c];Mm[r_][c]+=s2;}}}
  for(int r_=0;r_<NV;r_++)for(int c=0;c<r_;c++)Mm[c][r_]=Mm[r_][c];
  for(int i=0;i<3;i++){com[i]/=mtot;comv[i]/=mtot;comb[i]/=mtot;for(int k=0;k<NV;k++)Jc[i][k]/=mtot;}
  for(int i=6;i<NV;i++){Mm[i][i]+=0.08;hh[i]+=1.8*qd[i];}
}
static void angmom(const V3 p,V3 L){L[0]=L[1]=L[2]=0;for(int n=0;n<7;n++){V3 r={B[n].c[0]-p[0],B[n].c[1]-p[1],B[n].c[2]-p[2]},t,iw;cross(r,B[n].v,t);mv(B[n].I,B[n].w,iw);for(int i=0;i<3;i++)L[i]+=B[n].m*t[i]+iw[i];}}
/* ---- QP ---- */
static double H[NX][NX],gg[NX]; static int nx;
static void addrow(const double*a,double b,double w){double w2=w*w;int id[NX],n=0;for(int i=0;i<nx;i++)if(a[i]!=0)id[n++]=i;
  for(int i=0;i<n;i++){double s=w2*a[id[i]];gg[id[i]]+=s*b;for(int j=0;j<=i;j++)H[id[i]][id[j]]+=s*a[id[j]];}}
#define MAXI 110
static double Ai[MAXI][NX],bi_[MAXI],wi_[MAXI];static int ni; static char act_[MAXI]; static int lastni=-1;
static double*ineq(double b,double w){double*r=Ai[ni];memset(r,0,sizeof(double)*NX);bi_[ni]=b;wi_[ni]=w;ni++;return r;} /* a x <= b */
static int chol(double A[NX][NX],double*x,int n){static double L[NX][NX];
  for(int i=0;i<n;i++)for(int j=0;j<=i;j++){double s=A[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=1e-12)return 0;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}
  for(int i=0;i<n;i++){double s=x[i];for(int k=0;k<i;k++)s-=L[i][k]*x[k];x[i]=s/L[i][i];}
  for(int i=n-1;i>=0;i--){double s=x[i];for(int k=i+1;k<n;k++)s-=L[k][i]*x[k];x[i]=s/L[i][i];}return 1;}
static double X_[NX]; static int iters;
static int lastnx=0;
/* convex piecewise-quadratic: Newton on the active set with an exact line search, so it always converges */
static int solve(void){static double H0[NX][NX],g0[NX];memcpy(H0,H,sizeof H);memcpy(g0,gg,sizeof gg);
  static double x[NX],ax[MAXI],ad[MAXI]; if(nx!=lastnx||lastni<0){memset(x,0,sizeof x);}else memcpy(x,X_,sizeof x); lastnx=nx;lastni=ni;
  for(int i=0;i<ni;i++){double s=-bi_[i];for(int k=0;k<nx;k++)s+=Ai[i][k]*x[k];ax[i]=s;}
  for(iters=1;iters<=25;iters++){memcpy(H,H0,sizeof H);memcpy(gg,g0,sizeof gg);for(int i=0;i<ni;i++){act_[i]=ax[i]>0;if(act_[i])addrow(Ai[i],bi_[i],wi_[i]);}
    double y[NX],d[NX];memcpy(y,gg,sizeof y);if(!chol(H,y,nx))return 0;
    int same=1;for(int k=0;k<nx;k++)d[k]=y[k]-x[k];
    for(int i=0;i<ni;i++){double s=0;for(int k=0;k<nx;k++)s+=Ai[i][k]*d[k];ad[i]=s;int n=ax[i]+s>0;if(n!=act_[i]&&fabs(ax[i]+s)>1e-6)same=0;}
    double al=1; if(!same){
      double c1=0,c0=0;for(int i=0;i<nx;i++){double hx=0,hd=0;for(int k=0;k<nx;k++){double h=i>=k?H0[i][k]:H0[k][i];hx+=h*x[k];hd+=h*d[k];}c0+=d[i]*(hx-g0[i]);c1+=d[i]*hd;}
      double lo=0,hi=1;for(int b=0;b<30;b++){double m=b==0?1:0.5*(lo+hi),g=c0+c1*m;for(int i=0;i<ni;i++){double v=ax[i]+m*ad[i];if(v>0)g+=wi_[i]*wi_[i]*v*ad[i];}
        if(b==0){if(g<=0){lo=1;break;}continue;}if(g>0)hi=m;else lo=m;}
      al=lo>0?lo:hi;}
    for(int k=0;k<nx;k++)x[k]+=al*d[k];for(int i=0;i<ni;i++)ax[i]+=al*ad[i];
    if(same)break;}
  memcpy(X_,x,sizeof x);return 1;}
/* ---- controller state ---- */
static int mode; /*0 stand 1 walk*/ static double tm0; static int st; static double t0,Tst,psi,psik,rate,Vc,refx,refy,off,lift[3],liftyaw,tgx,tgy; static int tginit;
static double prog,gx=1e9,gy,gd; static double kf[2]={1,1}; static double azq[64],vzq[64]; static int nq; static double lastdd[NV]; static double tauk,sens; static double tkq[64],seq_[64];
static double vlow=0; /* speed given up after big balance errors: some floors only carry less */ static double dist2=-9,distT=-9,tstart,nsteps,zf; static double exm,eym; static int havedd; static double lateT; static double hbase=0.955;
void init(void){mode=0;tm0=-1;havedd=0;st=0;Vc=0;rate=0;off=0;nq=0;prog=0;gx=1e9;kf[0]=kf[1]=1;payload=0;lastni=-1;distT=-9;dist2=-9;vlow=0;nsteps=0;}
static void refstart(double V,double T,double w,double r,int s,double*x,double*y){ /* in the heading frame; s: stance 0 right 1 left */
  double E=exp(w*T),c=cos(r*T),q=sin(r*T),sd=s?-1:1; /* other leg is at +y for right stance */
  double a=V*T*cos(r*T/2),b=V*T*sin(r*T/2),d1=E-c,d2=-q,n=d1*d1+d2*d2; *x=(a*d1+b*d2)/n;*y=(b*d1-a*d2)/n;
  a=-sd*P_W*sin(r*T/2);b=sd*P_W*cos(r*T/2);d1=E+c;d2=q;n=d1*d1+d2*d2;*x+=(a*d1+b*d2)/n;*y+=(b*d1-a*d2)/n;}
static void begin(double t,int s,double w){mode=1;st=s;t0=t;psik=psi;Tst=P_T;refstart(Vc,P_T,w,rate,s,&refx,&refy);int o=1-s;for(int i=0;i<3;i++)lift[i]=F[o].p[i];liftyaw=atan2(F[o].R[1][0],F[o].R[0][0]);tginit=0;nsteps++;}
/* in: t,pos3,vel3,rpy3,gyro3,q12,dq12,contact2(L,R),goal2  -> cmd 12, note */
int step(const double*in,double*cmd,double*note,int down){
  double t=in[0]; const double*c2=in+37,*goal=in+39; int con[2]={c2[1]>0.5,c2[0]>0.5};
  if(down){if(tm0>=0)vlow=fmin(vlow+0.25,P_V-P_vmin);mode=0;tm0=-1;Vc=0;rate=0;havedd=0;nq=0;memset(cmd,0,96);return 0;}
  double pos[3],vel[3],rpy[3],gy_[3],q[12],dq[12];
  double cr=cos(in[7]),sr=sin(in[7]),cp=cos(in[8]),tpit=tan(in[8]);
  double tv=havedd?P_tv:0,tp=P_tp;
  for(int i=0;i<3;i++){vel[i]=in[4+i]+tv*lastdd[i];pos[i]=in[1+i]+tp*in[4+i];gy_[i]=in[10+i];}
  double wz=(sr*gy_[1]+cr*gy_[2])/cp; rpy[0]=in[7]+tp*(gy_[0]+tpit*(sr*gy_[1]+cr*gy_[2]));rpy[1]=in[8]+tp*(cr*gy_[1]-sr*gy_[2]);rpy[2]=in[9]+tp*wz;
  for(int i=0;i<12;i++){q[i]=in[13+i]+tp*in[25+i];dq[i]=in[25+i]+tv*lastdd[6+i];}
  model(pos,vel,rpy,gy_,q,dq);
  double dt=0.002;
  /* route */
  double dx=goal[0]-pos[0],dy=goal[1]-pos[1],dist=hypot(dx,dy);
  if(fabs(goal[0]-gx)+fabs(goal[1]-gy)>0.3){gx=goal[0];gy=goal[1];}else prog+=gd-dist; gd=dist;
  if(tm0<0){tm0=t;psi=rpy[2];mode=0;rate=0;Vc=0;hbase=pos[2];if(!(prog>0))prog=0;}
  double berr=wrap(atan2(dy,dx)-psi);
  vlow=fmax(0,vlow-0.004*dt);double Vs=P_V-vlow; if(t<distT+1.0)Vs*=0.92;if(t<dist2+1.0)Vs*=P_vdist; double kmin=fmin(kf[0],kf[1]); if(kmin<0.75&&Vs>P_Vw)Vs=P_Vw;
  if(P_pace>0&&t>10&&t<40){double need=(81-prog)/(40.0-t+0.01)/0.9;Vs=fmin(Vs,fmax(need,1.2));}
  double ab=fabs(berr);Vs*=clampd(1.15-0.6*ab,0.45,1);
  if(ab>0.6&&P_turn>0){double rad=fmax(dist-0.75,0.3)/(2*fmax(sin(fmin(ab,1.57)),0.3));Vs=fmin(Vs,fmax(0.6,rad*P_turn));}
  double rm=fmin(P_turn,P_alat/fmax(Vc,0.5)),rd=clampd(P_rgain*berr,-rm,rm);
  if(t<distT+0.5)rd*=0.5;
  if(mode==0)rd=0; rate+=clampd(rd-rate,-P_rslew*dt,P_rslew*dt);psi=wrap(psi+rate*dt);
  double w=sqrt(G/fmax(com[2],0.4));
  if(mode==1)Vc+=clampd(Vs-Vc,-2.0*dt,P_accV*dt);
  /* capture point about the stance sole (or between the feet) */
  V3 pv; if(mode==0){for(int i=0;i<2;i++)pv[i]=0.5*(F[0].p[i]+F[1].p[i]);}else{pv[0]=F[st].p[0];pv[1]=F[st].p[1];} pv[2]=0;
  V3 Lm;angmom(pv,Lm);double hc=com[2],ux=Lm[1]/(mtot*hc),uy=-Lm[0]/(mtot*hc),xx=com[0]+ux/w,xy=com[1]+uy/w;
  /* touchdown */
  if(mode==1){int sw=1-st;double s=(t-t0)/Tst;double d=hypot(F[sw].p[0]-tgx,F[sw].p[1]-tgy);
    int td=(con[sw]&&(s>0.93||(s>0.6&&d<0.22&&F[sw].v[2]<0.1)))||t-t0>Tst+0.15;
    if(td){lateT=t-t0;double cs=cos(psik),sn=sin(psik);double ef=cs*exm+sn*eym;if(t>distT+0.6)off=clampd(off+P_offg*clampd(ef,-0.05,0.05),P_offlo,P_offhi);begin(t,sw,w);
      pv[0]=F[st].p[0];pv[1]=F[st].p[1];angmom(pv,Lm);ux=Lm[1]/(mtot*hc);uy=-Lm[0]/(mtot*hc);xx=com[0]+ux/w;xy=com[1]+uy/w;}
  }
  double copx,copy,zref=P_H,ex=0,ey=0; {static double hwf=0;if(mode==0)hwf=0;hwf+=clampd((kmin<0.75?P_hw:0)-hwf,-0.04*dt,0.02*dt);zref+=hwf;}
  double cs=cos(psi),sn=sin(psi);
  if(mode==0){double tt=t-tm0;double a=clampd(tt/0.5,0,1);a=a*a*(3-2*a);zref=hbase+(P_H-hbase)*a;
    int s0=0;double E=exp(w*P_T),b=clampd((tt-0.2)/0.35,0,1);b=b*b*(3-2*b);double wd=fabs(-sn*(F[1].p[0]-F[0].p[0])+cs*(F[1].p[1]-F[0].p[1]));
    double lat=-(wd/2-P_W/(E+1))*b; double fx=P_piv+0.03*b; double rx=pv[0]+cs*fx-sn*lat,ry=pv[1]+sn*fx+cs*lat; (void)s0;
    ex=xx-rx;ey=xy-ry;copx=xx+1.5*ex;copy=xy+1.5*ey;
    double u=cs*(copx-pv[0])+sn*(copy-pv[1]),v=-sn*(copx-pv[0])+cs*(copy-pv[1]);u=clampd(u,-0.045,0.09);v=clampd(v,-wd/2-0.04,wd/2+0.04);copx=pv[0]+cs*u-sn*v;copy=pv[1]+sn*u+cs*v;
    if(tt>0.6){Vc=0.3;begin(t,0,w);}
  }
  double nT=0,cfs=cos(liftyaw); (void)cfs;
  double swp[3],swv[3]={0,0,0},swa[3]={0,0,0},yawt=psi,yawr=0;
  if(mode==1){
    double ck=cos(psik),sk=sin(psik),fy=atan2(F[st].R[1][0],F[st].R[0][0]),cy=cos(fy),sy=sin(fy);
    double tt=t-t0,px=F[st].p[0]+cy*P_piv,py=F[st].p[1]+sy*P_piv;
    double g=exp(w*fmin(tt,P_T+0.05));double rx=(ck*refx-sk*refy)*g,ry=(sk*refx+ck*refy)*g;
    ex=xx-px-rx;ey=xy-py-ry;
    double cfw=P_cf;
    if(kf[st]<0.75)cfw=fmin(cfw,0.055);
    double e1=cy*ex+sy*ey,e2=-sy*ex+cy*ey,d1=clampd(P_kcop*e1,-P_cb,cfw),d2=clampd(P_kcop*e2,-P_cl,P_cl);
    copx=px+cy*d1-sy*d2;copy=py+sy*d1+cy*d2;exm=ex;eym=ey;
    if(hypot(ex,ey)>0.10&&t>tm0+3)distT=t; if(hypot(ex,ey)>0.16&&t>tm0+1.5){if(t>dist2+1.0)vlow=fmin(vlow+P_vstep,P_V-P_vmin);dist2=t;}
    /* foot target, shortening the step when the footprint is too far */
    double bx=0,by=0;int sd=st?-1:1;double Tn=Tst; int lock=tt>0.75*Tst;
    for(int k=0;k<5;k++){double T=lock?Tst:P_T*(1-0.05*k);double rem=fmax(T-tt,0.0);double a1=e1,a2=e2;int n=12;double h=rem/n;
      for(int i=0;i<n;i++){a1+=h*w*(a1-clampd(P_kcop*a1,-P_cb,cfw));a2+=h*w*(a2-clampd(P_kcop*a2,-P_cl,P_cl));}
      double ge=exp(w*fmin(tt+rem,P_T+0.05));double zx=px+(ck*refx-sk*refy)*ge+cy*a1-sy*a2,zy=py+(sk*refx+ck*refy)*ge+sy*a1+cy*a2;
      double pn=psi+rate*rem,nx_,ny_;refstart(Vc,P_T,w,rate,1-st,&nx_,&ny_);double cn=cos(pn),s_=sin(pn);
      bx=zx-(cn*nx_-s_*ny_)+ck*off-cn*P_piv;by=zy-(s_*nx_+cn*ny_)+sk*off-s_*P_piv;yawt=pn;
      double u=ck*(bx-F[st].p[0])+sk*(by-F[st].p[1]),v=sd*(-sk*(bx-F[st].p[0])+ck*(by-F[st].p[1]));Tn=T;
      double uu=clampd(u,-0.45,P_smax),vv=clampd(v,0.12,0.42);
      bx=F[st].p[0]+ck*uu-sk*sd*vv;by=F[st].p[1]+sk*uu+ck*sd*vv;nT=u;
      if(lock||(u<P_smid&&v<0.32))break;}
    Tst+=0.2*(Tn-Tst);
    if(!tginit){tgx=bx;tgy=by;tginit=1;}else{tgx+=0.12*(bx-tgx);tgy+=0.12*(by-tgy);}
    zref-=clampd((nT-P_ndrop)*P_kdrop,0,0.04);
    double s=clampd(tt/Tst,0,1),sdot=1/Tst,c_=0.5*(1-cos(M_PI*s)),cd=0.5*M_PI*sin(M_PI*s)*sdot,cdd=0.5*M_PI*M_PI*cos(M_PI*s)*sdot*sdot;if(s>=1){cd=cdd=0;}
    double lx=tgx-lift[0],ly=tgy-lift[1];swp[0]=lift[0]+c_*lx;swp[1]=lift[1]+c_*ly;swv[0]=cd*lx;swv[1]=cd*ly;swa[0]=cdd*lx;swa[1]=cdd*ly;
    /* bow around the stance leg */
    {double v0=sd*(-sk*(lift[0]-F[st].p[0])+ck*(lift[1]-F[st].p[1])),v1=sd*(-sk*(tgx-F[st].p[0])+ck*(tgy-F[st].p[1]));double bow=clampd(P_pass-0.5*(v0+v1),0,0.14)*sd;
     double b=sin(M_PI*s),bb=b*b,bd=M_PI*sin(2*M_PI*s)*sdot,bdd=2*M_PI*M_PI*cos(2*M_PI*s)*sdot*sdot;if(s>=1)bd=bdd=0;
     swp[0]-=sk*bow*bb;swp[1]+=ck*bow*bb;swv[0]-=sk*bow*bd;swv[1]+=ck*bow*bd;swa[0]-=sk*bow*bdd;swa[1]+=ck*bow*bdd;}
    double z0=lift[2]-SOLE; if(z0<0)z0=0; double z,zd,zdd;
    if(s<0.5){double b=sin(M_PI*s);z=z0+(P_hs-z0)*b*b;zd=(P_hs-z0)*M_PI*sin(2*M_PI*s)*sdot;zdd=(P_hs-z0)*2*M_PI*M_PI*cos(2*M_PI*s)*sdot*sdot;}
    else if(s<1){double u=(s-0.5)*2,ud=2*sdot,m1=-P_vtd/ud; double u2=u*u,u3=u2*u; z=P_hs*(2*u3-3*u2+1)+m1*(u3-u2);zd=(P_hs*(6*u2-6*u)+m1*(3*u2-2*u))*ud;zdd=(P_hs*(12*u-6)+m1*(6*u-2))*ud*ud;}
    else{z=-0.8*(tt-Tst);zd=-0.8;zdd=0;if(z<-0.06)z=-0.06;}
    swp[2]=z+SOLE;swv[2]=zd;swa[2]=zdd;
    yawt=wrap(yawt+sd*P_toe);double dyaw=wrap(yawt-liftyaw);yawr=cd*dyaw;yawt=liftyaw+c_*dyaw;
  }
  /* ---- assemble ---- */
  int ns=mode==0?2:1,fs[2];fs[0]=mode==0?0:st;fs[1]=1; nx=NV+12*ns; memset(H,0,sizeof H);memset(gg,0,sizeof gg);ni=0;
  static double Jf[24][NV];V3 cp_[8];
  for(int n=0;n<ns;n++)for(int k=0;k<4;k++){int f=fs[n];V3 l={k&1?0.1:-0.053,k&2?0.055:-0.055,-SOLE},r,tt_;mv(F[f].R,l,r);int j=4*n+k;for(int i=0;i<3;i++)cp_[j][i]=F[f].p[i]+r[i];
    for(int c=0;c<NV;c++){V3 jw={F[f].Jw[0][c],F[f].Jw[1][c],F[f].Jw[2][c]};cross(jw,r,tt_);for(int i=0;i<3;i++)Jf[3*j+i][c]=F[f].Jv[i][c]+tt_[i];}}
  int nf=4*ns; double a[NX];
  for(int i=0;i<6;i++){memset(a,0,sizeof a);for(int c=0;c<NV;c++)a[c]=Mm[i][c];for(int j=0;j<3*nf;j++)a[NV+j]=-Jf[j][i];addrow(a,-hh[i],1000/mtot);}
  for(int n=0;n<ns;n++){int f=fs[n];for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,F[f].Jv[i],sizeof(double)*NV);addrow(a,-F[f].ab[i]-20*F[f].v[i],300);
      memset(a,0,sizeof a);memcpy(a,F[f].Jw[i],sizeof(double)*NV);double e=0;if(i<2){V3 zc={F[f].R[0][2],F[f].R[1][2],F[f].R[2][2]},ez={0,0,1},er;cross(zc,ez,er);e=100*er[i];}addrow(a,-F[f].wb[i]-20*F[f].w[i]+e,300*0.3);}}
  double vzd=clampd(6.8*(zref-pos[2]),-0.6,P_vcap),az=clampd(22*(vzd-comv[2]),-7,P_azmax);
  memset(a,0,sizeof a);memcpy(a,Jc[2],sizeof(double)*NV);addrow(a,az-comb[2],P_wcz);
  for(int i=0;i<2;i++){memset(a,0,sizeof a);for(int j=0;j<nf;j++)a[NV+3*j+2]=(cp_[j][i]-(i?copy:copx))/mtot;addrow(a,0,P_wcop);}
  { double soft=(t<distT+0.3)?0.7:1; double er=-rpy[0],ep=-rpy[1],eyaw=wrap(psi-rpy[2]),c=cos(rpy[2]),s=sin(rpy[2]);double wx=c*er-s*ep,wy=s*er+c*ep;
    memset(a,0,sizeof a);a[3]=1;addrow(a,soft*P_kpt*wx-P_kdt*qd[3],P_wtr);a[3]=0;a[4]=1;addrow(a,soft*P_kpt*wy-P_kdt*qd[4],P_wtr);a[4]=0;a[5]=1;addrow(a,P_kpy*eyaw+P_kdy*(rate-qd[5]),P_wyaw);}
  if(mode==1){int f=1-st;double s=(t-t0)/Tst;
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,F[f].Jv[i],sizeof(double)*NV);double kp=i==2?600:500,kd=i==2?45:40;double acc=clampd(swa[i]+kp*(swp[i]-F[f].p[i])+kd*(swv[i]-F[f].v[i]),-150,150);addrow(a,acc-F[f].ab[i],i==2?(s<0.5?8:P_wzl):P_wsw);}
    M3 Rd,Rt,E;rot(2,yawt,Rd);for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[i][j]=F[f].R[j][i];mm(Rd,Rt,E);V3 e={0.5*(E[2][1]-E[1][2]),0.5*(E[0][2]-E[2][0]),0.5*(E[1][0]-E[0][1])};
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,F[f].Jw[i],sizeof(double)*NV);double acc=600*e[i]+45*((i==2?yawr:0)-F[f].w[i]);addrow(a,clampd(acc,-300,300)-F[f].wb[i],i==2?0.3*P_wso:P_wso*0.5);}
  }
  for(int i=0;i<NV;i++){H[i][i]+=i<6?1e-4:4e-4;}
  for(int i=0;i<3*nf;i++)H[NV+i][NV+i]+=1e-5;
  double lim[12];for(int i=0;i<12;i++)lim[i]=LIM[i]*0.99;lim[2]*=kf[0];lim[8]*=kf[1];
  static double Tr[12][NX];
  for(int j=0;j<12;j++){double*r=Tr[j];memset(r,0,sizeof(double)*NX);for(int c=0;c<NV;c++)r[c]=Mm[6+j][c];for(int k=0;k<3*nf;k++)r[NV+k]=-Jf[k][6+j];
    addrow(r,-hh[6+j],P_wtau*100/LIM[j]);
    double*u=ineq(lim[j]-hh[6+j],20);memcpy(u,r,sizeof(double)*NX);u=ineq(lim[j]+hh[6+j],20);for(int k=0;k<NX;k++)u[k]=-r[k];}
  for(int j=0;j<nf;j++){double*u;for(int k=0;k<4;k++){u=ineq(0,20);u[NV+3*j+(k&1)]=k&2?1:-1;u[NV+3*j+2]=-P_mu;}u=ineq(0,20);u[NV+3*j+2]=-1;}
  if(ns==1)for(int k=0;k<2;k++){double sg=k?1:-1;double*u=ineq(0,30);for(int j=0;j<4;j++){u[NV+3*j]=-sg*(cp_[j][1]-copy);u[NV+3*j+1]=sg*(cp_[j][0]-copx);u[NV+3*j+2]=-P_tw;}}
  for(int j=0;j<12;j++){double wj=(j%6==2)?20:4;double*u=ineq(-(6000*(QLO[j]-q[j])-150*dq[j]),wj);u[6+j]=-1;u=ineq(6000*(QHI[j]-q[j])-150*dq[j],wj);u[6+j]=1;}
  int ok=solve(); if(!ok){lastni=-1;return 2;}
  double tau[12],fz=0;for(int j=0;j<12;j++){double s=hh[6+j];for(int k=0;k<nx;k++)s+=Tr[j][k]*X_[k];tau[j]=s;cmd[j]=clampd(s/(LIM[j]*((j%6==2)?kf[j/6]:1)),-1,1);} for(int j=0;j<nf;j++)fz+=X_[NV+3*j+2];
  memcpy(lastdd,X_,sizeof lastdd);havedd=1;
  /* knee strength */
  double azs=comb[2];for(int c=0;c<NV;c++)azs+=Jc[2][c]*X_[c];
  { int i=nq&63; azq[i]=azs; vzq[i]=comv[2]-tv*(azs-comb[2]); tkq[i]=tau[6*st+2]; nq++;
    if(mode==1&&P_weak>0&&t-t0>0.05+0.014&&nq>40&&t-t0<Tst&&q[6*st+2]>0.35&&!con[1-st]){
      /* sensitivity of the vertical acceleration to the knee torque, stance foot fixed */
      static int cnt;static double sn_=0.01; if(cnt++%4==0){double A[NX][NX];memset(A,0,sizeof A);double x[NX]={0};
        for(int r=0;r<NV;r++)for(int c=0;c<NV;c++)A[r][c]=Mm[r][c];
        for(int n=0;n<6;n++){double*J=n<3?F[st].Jv[n]:F[st].Jw[n-3];for(int r=0;r<NV;r++)for(int c=0;c<NV;c++)A[r][c]+=1e5*J[r]*J[c];}
        x[6+6*st+2]=1;if(chol(A,x,NV)){sn_=0;for(int c=0;c<NV;c++)sn_+=Jc[2][c]*x[c];}}
      int D=(int)P_dly,N=14;double am=0,tk=0;for(int k=0;k<N;k++){am+=azq[(nq-1-D-k)&63]/N;tk+=tkq[(nq-1-D-k)&63]/N;}
      double meas=(vzq[(nq-1)&63]-vzq[(nq-1-N)&63])/(N*dt); sens=sn_; tauk=tk;
      if(tk<-50&&sn_<-0.002){double tg=clampd(kf[st]*(tk+(meas-am)/sn_)/tk,0.3,1.25);kf[st]+=P_kest*(tg-kf[st]);kf[st]=clampd(kf[st],0.36,1.1);}
    }
    double cm=fmax(kf[0],kf[1]);if(nsteps>12&&mode==1){if(cm<0.95){payload=clampd(payload+0.01*(0.95-cm)*10,0,14);if(payload<14){kf[0]+=0.0005;kf[1]+=0.0005;}}else if(cm>1.03)payload=clampd(payload-0.01,0,14);}
  }
  { static double vh[64][NV],ah[64][NV]; int i=(nq-1)&63; for(int c=0;c<NV;c++){vh[i][c]=qd[c]-tv*0;ah[i][c]=X_[c];}
    int D=(int)P_dly,N=14; for(int c=0;c<NV;c++){double am=0;for(int k=0;k<N;k++)am+=ah[(nq-1-D-k)&63][c]/N;note[40+c]=nq>40?(vh[i][c]-vh[(nq-1-N)&63][c])/(N*dt)-am:0;}
    for(int j=0;j<12;j++)note[58+j]=tau[j]; double cx=0,cy_=0;for(int j=0;j<nf;j++){cx+=cp_[j][0]*X_[NV+3*j+2];cy_+=cp_[j][1]*X_[NV+3*j+2];}
    cx=cx/fz-F[st].p[0];cy_=cy_/fz-F[st].p[1];note[70]=cx*cos(psi)+cy_*sin(psi);note[71]=-cx*sin(psi)+cy_*cos(psi);note[72]=(copx-F[st].p[0])*cos(psi)+(copy-F[st].p[1])*sin(psi);note[73]=comv[2];note[74]=az; }
  double*o=note;int sw=1-st;
  *o++=mode?1+st:0;*o++=t-t0;*o++=ex*cos(psi)+ey*sin(psi);*o++=-ex*sin(psi)+ey*cos(psi);*o++=Vc;*o++=ux*cos(psi)+uy*sin(psi);*o++=pos[2];*o++=zref;*o++=off;*o++=lateT;
  *o++=F[sw].p[2]-SOLE;*o++=mode?swp[2]-SOLE:0;*o++=mode?hypot(F[sw].p[0]-swp[0],F[sw].p[1]-swp[1]):0;*o++=nT;*o++=F[st].w[2];*o++=hypot(F[st].v[0],F[st].v[1]);
  int m=0;{int nt=24,nfr=nt+5*nf,ntw=nfr+(ns==1?2:0);for(int i=0;i<ni;i++)if(act_[i])m|=i<nt?1:i<nfr?((i-nt)%5==4?4:2):i<ntw?8:((i-ntw)/2%6==2?16:32<<((i-ntw)/2%6));}*o++=m;*o++=fz/(mtot*G);*o++=kf[0];*o++=kf[1];*o++=payload;*o++=iters;*o++=prog;*o++=wrap(psi-rpy[2]);*o++=F[st].p[2]-SOLE;*o++=berr;
  return 0;}
void dbg(double*o){for(int i=0;i<3;i++){o[i]=com[i];o[3+i]=comv[i];o[6+i]=F[0].p[i];o[9+i]=F[1].p[i];o[12+i]=X_[i];}for(int i=0;i<24;i++)o[15+i]=X_[NV+i];}
void getM(double*M,double*h){memcpy(M,Mm,sizeof Mm);memcpy(h,hh,sizeof hh);}

void tmodel(double*a,double*b,double*c,double*d,double*e,double*f){model(a,b,c,d,e,f);}
void dbg2(double*o,int*a,double*v){for(int i=0;i<NX;i++)o[i]=X_[i];*a=ni;for(int i=0;i<ni;i++){double s=-bi_[i];for(int k=0;k<nx;k++)s+=Ai[i][k]*X_[k];v[i]=s;}}
