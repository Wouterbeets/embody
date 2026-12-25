#include <math.h>
#include <string.h>
#include <stdlib.h>
#define NV 18
#define NX 48
#define MI 100
#define G 9.81
typedef double V3[3]; typedef double M3[9];
static double sq(double a){return a*a;}
static double clamp(double x,double a,double b){return x<a?a:x>b?b:x;}
static void cross(const double*a,const double*b,double*c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const double*R,const double*v,double*o){double t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];memcpy(o,t,24);}
static void mm(const double*A,const double*B,double*C){double t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,t,72);}
static void rot(int ax,double a,double*R){double c=cos(a),s=sin(a);memset(R,0,72);
 if(ax==0){R[0]=1;R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}
 if(ax==1){R[4]=1;R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}
 if(ax==2){R[8]=1;R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
/* parameters */
enum{P_T,P_V,P_W,P_H,P_PIVX,P_CLR,P_KCOP,P_COPF,P_COPB,P_COPL,P_MU,P_WYAW,P_DLY,P_TRKZ,P_LMAX,P_PITCH,P_WSXY,P_WSZ,P_ACC,P_CLIMB,P_SPARE,P_TOR,P_HF,P_PASS,P_WLAT,NP};
static double P[32]={0.35,2.3,0.165,0.82,0.022,0.075,2.0,0.068,0.065,0.035,1.0,8,0.005,0.20,0.70,0.0,14,150,1.1,0.3,0.90,0.11,0.94,0.195,40};
void set_par(int i,double v){P[i]=v;}
/* ---- model ---- */
typedef struct{V3 p,v,ab;M3 R;V3 w,al;double m;V3 I;int leg,nj;}Body;
typedef struct{
 V3 x; M3 R; V3 v,w;
 V3 ax[12],jp[12]; Body b[7]; V3 ank[2]; V3 ankv[2],anka[2]; M3 Rf[2];
 double M[NV][NV],h[NV]; V3 c,vc,ac; double Jc[3][NV]; double mt;
 V3 sp[2];
}Model;
static double trunk_m=41.6; static double trunk_x=0.0;
static double cx=0;
static void ptacc(const double*a0,const double*al,const double*w,const double*r,double*o){V3 t,u;cross(w,r,t);cross(w,t,u);cross(al,r,t);for(int i=0;i<3;i++)o[i]=a0[i]+t[i]+u[i];}
static void ptvel(const double*v0,const double*w,const double*r,double*o){V3 t;cross(w,r,t);for(int i=0;i<3;i++)o[i]=v0[i]+t[i];}
/* chain k=0..5 : hy hr hp kn ap ar ; joint index 6*l+5-k */
static void jac(const Model*m,int leg,int nj,const double*P_,double Jv[3][NV],double Jw[3][NV]){
 memset(Jv,0,sizeof(double)*3*NV);memset(Jw,0,sizeof(double)*3*NV);
 V3 r;for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;r[i]=P_[i]-m->x[i];}
 Jv[0][4]=r[2];Jv[0][5]=-r[1];Jv[1][3]=-r[2];Jv[1][5]=r[0];Jv[2][3]=r[1];Jv[2][4]=-r[0];
 for(int k=0;k<nj;k++){int j=6*leg+5-k;V3 d,c;for(int i=0;i<3;i++)d[i]=P_[i]-m->jp[j][i];cross(m->ax[j],d,c);
  for(int i=0;i<3;i++){Jv[i][6+j]=c[i];Jw[i][6+j]=m->ax[j][i];}}
}
static void setbody(Body*b,const double*O,const double*vO,const double*aO,const double*R,const double*w,const double*al,const double*loc,double m,double Ix,double Iy,double Iz,int leg,int nj){
 V3 r;mv(R,loc,r);for(int i=0;i<3;i++)b->p[i]=O[i]+r[i];ptvel(vO,w,r,b->v);ptacc(aO,al,w,r,b->ab);
 memcpy(b->R,R,72);memcpy(b->w,w,24);memcpy(b->al,al,24);b->m=m;b->I[0]=Ix;b->I[1]=Iy;b->I[2]=Iz;b->leg=leg;b->nj=nj;}
static void iw(const Body*b,const double*w,double*o){V3 t;for(int i=0;i<3;i++)t[i]=(b->R[i]*w[0]+b->R[3+i]*w[1]+b->R[6+i]*w[2])*b->I[i];mv(b->R,t,o);}
void model(Model*m,const double*x,const double*v,const double*rpy,const double*wb,const double*q,const double*dq){
 M3 A,B;rot(2,rpy[2],A);rot(1,rpy[1],B);mm(A,B,A);rot(0,rpy[0],B);mm(A,B,m->R);
 memcpy(m->x,x,24);memcpy(m->v,v,24);mv(m->R,wb,m->w);
 V3 z={0,0,0};V3 loc={trunk_x,0,P[P_TRKZ]};double k=trunk_m/41.6;
 setbody(&m->b[0],x,v,z,m->R,m->w,z,loc,trunk_m,1.5*k,1.35*k,0.47*k,0,0);
 int axs[6]={2,0,1,1,1,0};
 for(int l=0;l<2;l++){
  V3 O,vO,aO,w,al;M3 R;V3 r={0,l?0.105:-0.105,-0.05};mv(m->R,r,r);
  for(int i=0;i<3;i++)O[i]=x[i]+r[i];ptvel(v,m->w,r,vO);ptacc(z,z,m->w,r,aO);memcpy(w,m->w,24);memcpy(al,z,24);memcpy(R,m->R,72);
  for(int kk=0;kk<6;kk++){int j=6*l+5-kk;V3 a={R[axs[kk]],R[3+axs[kk]],R[6+axs[kk]]};
   if(kk==3||kk==4){V3 lo={0,0,kk==3?-0.48:-0.36},rr;mv(R,lo,rr);V3 v2,a2;ptvel(vO,w,rr,v2);ptacc(aO,al,w,rr,a2);memcpy(vO,v2,24);memcpy(aO,a2,24);for(int i=0;i<3;i++)O[i]+=rr[i];}
   memcpy(m->ax[j],a,24);memcpy(m->jp[j],O,24);
   V3 ad={a[0]*dq[j],a[1]*dq[j],a[2]*dq[j]},c;cross(w,ad,c);for(int i=0;i<3;i++){al[i]+=c[i];w[i]+=ad[i];}
   rot(axs[kk],q[j],B);mm(R,B,R);
   if(kk==2){V3 lo={0,0,-0.24};setbody(&m->b[1+3*l],O,vO,aO,R,w,al,lo,6.1,6.1*.48*.48/12,6.1*.48*.48/12,0.01,l,3);}
   if(kk==3){V3 lo={0,0,-0.18};setbody(&m->b[2+3*l],O,vO,aO,R,w,al,lo,4.1,4.1*.36*.36/12,4.1*.36*.36/12,0.006,l,4);}
   if(kk==5){V3 lo={0.0235,0,-0.035};setbody(&m->b[3+3*l],O,vO,aO,R,w,al,lo,1.6,0.002,0.004,0.005,l,6);
     memcpy(m->ank[l],O,24);memcpy(m->ankv[l],vO,24);memcpy(m->anka[l],aO,24);memcpy(m->Rf[l],R,72);
     V3 s={P[P_PIVX],0,-0.06};mv(R,s,s);for(int i=0;i<3;i++)m->sp[l][i]=O[i]+s[i];}
  }}
 memset(m->M,0,sizeof m->M);memset(m->h,0,sizeof m->h);memset(m->Jc,0,sizeof m->Jc);m->mt=0;
 for(int i=0;i<3;i++)m->c[i]=m->vc[i]=m->ac[i]=0;
 for(int bi=0;bi<7;bi++){Body*b=&m->b[bi];double Jv[3][NV],Jw[3][NV],IJ[3][NV];jac(m,b->leg,b->nj,b->p,Jv,Jw);
  int lo=6+6*b->leg+6-b->nj,hi=6+6*b->leg+6;int idx[12],n=0;for(int i=0;i<6;i++)idx[n++]=i;if(bi)for(int i=lo;i<hi;i++)idx[n++]=i;
  for(int a=0;a<n;a++){V3 t={Jw[0][idx[a]],Jw[1][idx[a]],Jw[2][idx[a]]};iw(b,t,t);for(int i=0;i<3;i++)IJ[i][idx[a]]=t[i];}
  V3 Iw,gy,Ia;iw(b,b->w,Iw);cross(b->w,Iw,gy);iw(b,b->al,Ia);
  for(int a=0;a<n;a++){int ia=idx[a];for(int c=0;c<n;c++){int ic=idx[c];double s=0;for(int i=0;i<3;i++)s+=b->m*Jv[i][ia]*Jv[i][ic]+Jw[i][ia]*IJ[i][ic];m->M[ia][ic]+=s;}
   for(int i=0;i<3;i++){m->h[ia]+=Jv[i][ia]*b->m*(b->ab[i]+(i==2?G:0))+Jw[i][ia]*(Ia[i]+gy[i]);m->Jc[i][ia]+=b->m*Jv[i][ia];}}
  m->mt+=b->m;for(int i=0;i<3;i++){m->c[i]+=b->m*b->p[i];m->vc[i]+=b->m*b->v[i];m->ac[i]+=b->m*b->ab[i];}}
 for(int i=0;i<3;i++){m->c[i]/=m->mt;m->vc[i]/=m->mt;m->ac[i]/=m->mt;for(int j=0;j<NV;j++)m->Jc[i][j]/=m->mt;}
 for(int j=0;j<12;j++){m->M[6+j][6+j]+=0.08;m->h[6+j]+=1.8*dq[j];}
}
/* ---- Goldfarb-Idnani: min .5x'Hx+g'x, A[0..me) x = b, A[me..m) x >= b ---- */
static double Qh[NX][NX],Qg[NX],Qa[MI+6][NX],Qb[MI+6];static int Qn,Qme,Qm;
int qp(double*x,int*nact){
 int n=Qn;static double L[NX][NX],J[NX][NX],R[NX][NX];double d[NX],z[NX],r[NX],u[NX+1];int A[NX+1],q=0;char act[MI+6];memset(act,0,sizeof act);
 for(int j=0;j<n;j++){for(int i=j;i<n;i++){double s=Qh[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=1e-14)return -1;L[j][j]=sqrt(s);}else L[i][j]=s/L[j][j];}}
 /* J=L^-T : column c of J' ... compute Linv then J=Linv' */
 for(int c=0;c<n;c++){for(int i=0;i<c;i++)J[c][i]=0;for(int i=c;i<n;i++){double s=(i==c);for(int k=c;k<i;k++)s-=L[i][k]*J[c][k];J[c][i]=s/L[i][i];}}
 {double y[NX];for(int k=0;k<n;k++){y[k]=0;for(int i=0;i<n;i++)y[k]-=J[i][k]*Qg[i];}for(int i=0;i<n;i++){x[i]=0;for(int k=0;k<n;k++)x[i]+=J[i][k]*y[k];}}
 int it=0;
 for(;;){
  int p=-1;double sp=0;
  if(q<Qme&&it<Qme){p=it;}
  else{double worst=-1e-7;for(int i=Qme;i<Qm;i++)if(!act[i]){double s=-Qb[i];for(int k=0;k<n;k++)s+=Qa[i][k]*x[k];if(s<worst){worst=s;p=i;}}
   if(p<0){*nact=q;return it;}}
  sp=-Qb[p];for(int k=0;k<n;k++)sp+=Qa[p][k]*x[k];
  double up=0;double sg=1;if(p<Qme&&sp>0)sg=-1;
  double np[NX];for(int k=0;k<n;k++)np[k]=sg*Qa[p][k];sp*=sg;
  if(p<Qme){}
  for(;;){
   if(++it>300)return -2;
   for(int k=0;k<n;k++){d[k]=0;for(int i=0;i<n;i++)d[k]+=J[i][k]*np[i];}
   double zz=0;for(int i=0;i<n;i++){z[i]=0;for(int k=q;k<n;k++)z[i]+=J[i][k]*d[k];}
   for(int k=q;k<n;k++)zz+=d[k]*d[k];
   for(int i=q-1;i>=0;i--){double s=d[i];for(int k=i+1;k<q;k++)s-=R[i][k]*r[k];r[i]=s/R[i][i];}
   double t1=1e300;int l=-1;for(int i=0;i<q;i++)if(A[i]>=Qme&&r[i]>1e-12){double t=u[i]/r[i];if(t<t1){t1=t;l=i;}}
   double t2=zz>1e-13?-sp/zz:1e300;double t=t1<t2?t1:t2;
   if(t>=1e299){*nact=q;return -3;}
   for(int i=0;i<q;i++)u[i]-=t*r[i];up+=t;
   if(t2<1e299){for(int i=0;i<n;i++)x[i]+=t*z[i];sp+=t*zz;}
   if(t==t2&&t2<1e299){ /* add */
    for(int k=n-1;k>q;k--){double a=d[k-1],b=d[k];double h=hypot(a,b);if(h<1e-300)continue;double c=a/h,s=b/h;d[k-1]=h;d[k]=0;for(int i=0;i<n;i++){double t_=J[i][k-1],w=J[i][k];J[i][k-1]=c*t_+s*w;J[i][k]=-s*t_+c*w;}}
    for(int i=0;i<=q;i++)R[i][q]=d[i];A[q]=p;u[q]=up;act[p]=1;q++;break;}
   /* drop l */
   act[A[l]]=0;for(int i=l;i<q-1;i++){A[i]=A[i+1];u[i]=u[i+1];for(int k=0;k<q;k++)R[k][i]=R[k][i+1];}q--;
   for(int k=l;k<q;k++){double a=R[k][k],b=R[k+1][k];double h=hypot(a,b);if(h<1e-300)continue;double c=a/h,s=b/h;for(int j=k;j<q;j++){double t_=R[k][j],w=R[k+1][j];R[k][j]=c*t_+s*w;R[k+1][j]=-s*t_+c*w;}
    for(int i=0;i<n;i++){double t_=J[i][k],w=J[i][k+1];J[i][k]=c*t_+s*w;J[i][k+1]=-s*t_+c*w;}}
  }
  if(it<Qme)it=q; /* keep equality counter aligned */
 }
}
static void addrow(const double*a,double b,double w){for(int i=0;i<Qn;i++)if(a[i]!=0){double wa=w*a[i];Qg[i]-=wa*b;for(int j=0;j<=i;j++)Qh[i][j]+=wa*a[j];}}
static const double TL[12]={60,95,240,240,190,120,60,95,240,240,190,120};
/* ---- controller state ---- */
static Model m;
static struct{
 int init,mode,st;/*mode0 double,1 walk*/ double tm,ts,T; double psi,r,V,h,Vcap; double tgt[2],p0[3],yawf,yaw0; int tgtok;double off,offl; double zlow;
 double bias[2],gint[2],win[24][2];int wn,bcnt; double qdd[NV]; double kf[2]; double azh[32],vzh[32];int hn;double dm; double prog,lgx,lgy,ld;int haveg;double t0;double dist;int nst;double slowt;
 double e0[2];
}S;
double dbg[40];
void reset(void){memset(&S,0,sizeof S);S.kf[0]=S.kf[1]=1;trunk_m=41.6;}
static void bstart(double V,double r,double T,double w,int st,double*b){/* in frame of heading at step start */
 double E=exp(w*T),c=cos(r*T),s=sin(r*T),d0=V*T*cos(r*T/2),d1=V*T*sin(r*T/2);
 double a=E-c,bb=s;/* (E-Rot) = [a, s; -s, a] */ double det=a*a+bb*bb;b[0]=(a*d0-bb*d1)/det;b[1]=(bb*d0+a*d1)/det;
 double W=P[P_W];b[1]+=(st==1?-1:1)*W/(E+1);}
static void rv(double a,const double*v,double*o){double c=cos(a),s=sin(a),x=c*v[0]-s*v[1],y=s*v[0]+c*v[1];o[0]=x;o[1]=y;}
/* in: t x y z v3 rpy w3 q12 dq12 cL cR gx gy ok */
int step(const double*in,double*u){
 double t=in[0];V3 x={in[1],in[2],in[3]},v={in[4],in[5],in[6]},rpy={in[7],in[8],in[9]},wb={in[10],in[11],in[12]};
 double q[12],dq[12];memcpy(q,in+13,96);memcpy(dq,in+25,96);int con[2]={in[38]>.5,in[37]>.5};double gx=in[39],gy=in[40];const double dt=0.002;
 if(in[41]<.5){S.init=0;for(int i=0;i<12;i++)u[i]=0;return 1;}
 /* tilt offset */
 {double cr=cos(rpy[0]),sr=sin(rpy[0]),tp=tan(rpy[1]-S.bias[1]);double rr=wb[0]+tp*(sr*wb[1]+cr*wb[2]),pr=cr*wb[1]-sr*wb[2];
  if(!S.init){S.wn=0;S.bcnt=0;}
  S.gint[0]+=rr*dt;S.gint[1]+=pr*dt;for(int i=0;i<23;i++){S.win[i][0]=S.win[i+1][0];S.win[i][1]=S.win[i+1][1];}
  S.win[23][0]=rpy[0]-S.gint[0];S.win[23][1]=rpy[1]-S.gint[1];if(S.wn<24)S.wn++;
  if(S.wn==24){double d[2];for(int k=0;k<2;k++){d[k]=0;for(int i=0;i<8;i++)d[k]+=(S.win[16+i][k]-S.win[i][k])/8;}
   if(fabs(d[0])>.02||fabs(d[1])>.02)S.bcnt++;else S.bcnt=0;
   if(S.bcnt>=12){S.bias[0]+=d[0];S.bias[1]+=d[1];S.wn=0;S.bcnt=0;}}
  rpy[0]-=S.bias[0];rpy[1]-=S.bias[1];}
 double bd=P[P_DLY];
 if(!S.init){memset(S.qdd,0,sizeof S.qdd);}
 for(int i=0;i<3;i++){x[i]+=v[i]*bd;v[i]+=S.qdd[i]*bd;}
 {rpy[0]+=wb[0]*bd;rpy[1]+=wb[1]*bd;rpy[2]+=wb[2]*bd;M3 R,A;rot(2,rpy[2],A);rot(1,rpy[1],R);mm(A,R,A);rot(0,rpy[0],R);mm(A,R,R);for(int i=0;i<3;i++)wb[i]+=bd*(R[i]*S.qdd[3]+R[3+i]*S.qdd[4]+R[6+i]*S.qdd[5]);}
 for(int j=0;j<12;j++){q[j]+=dq[j]*bd;dq[j]+=clamp(S.qdd[6+j],-300,300)*bd;}
 trunk_m=41.6+S.dm;
 model(&m,x,v,rpy,wb,q,dq);
 double fyaw[2];for(int l=0;l<2;l++)fyaw[l]=atan2(m.Rf[l][3],m.Rf[l][0]);
 if(!S.init){S.init=1;S.mode=0;S.tm=0;S.psi=rpy[2];S.r=0;S.V=0;S.h=x[2];S.T=P[P_T];S.st=0;S.off=0;S.offl=0;S.Vcap=1;S.zlow=0;S.hn=0;S.t0=t;S.haveg=0;}
 S.tm+=dt;
 /* navigation */
 double ex=gx-x[0],ey=gy-x[1],D=hypot(ex,ey),be=wrap(atan2(ey,ex)-S.psi);
 if(!S.haveg||gx!=S.lgx||gy!=S.lgy){S.haveg=1;S.lgx=gx;S.lgy=gy;S.ld=D;}
 S.prog+=S.ld-D;S.ld=D;
 {double rm=fmin(0.9,.85/fmax(S.V,.5));double rd=clamp(2.0*be,-rm,rm);if(S.mode==0)rd=0;S.r+=clamp(rd-S.r,-1.8*dt,1.8*dt);S.psi+=S.r*dt;}
 double w=sqrt(G/m.c[2]);
 double Vd=P[P_V];
 {double need=(81-S.prog)/fmax(40-t,.3);if(t>10)Vd=fmin(Vd,fmax(1.2,need/0.9));}
 double fb=1;{double bb=fabs(be)-asin(fmin(.65/fmax(D,.66),1));if(bb>.05){double rad=D/(2*sin(fmin(bb,1.57)));Vd=fmin(Vd,fmax(.5,sqrt(.65*rad)));}if(fabs(be)>.9)Vd=fmin(Vd,.75);}
 if(fmin(S.kf[0],S.kf[1])<.7)Vd=fmin(Vd,2.25);
 Vd*=fb;if(S.slowt>0){S.slowt-=dt;Vd=fmin(Vd,1.7);}
 if(S.mode==1)S.V+=clamp(Vd-S.V,-2.0*dt,P[P_ACC]*dt);
 int st=S.st,sw=1-st;
 double cop[2],xi[2],piv[2];double L[2]={0,0};
 double*pp=m.sp[st];piv[0]=pp[0];piv[1]=pp[1];
 {V3 Lw={0,0,0},pv={pp[0],pp[1],0};for(int b=0;b<7;b++){V3 r_,mvv,c_;for(int i=0;i<3;i++){r_[i]=m.b[b].p[i]-pv[i];mvv[i]=m.b[b].m*m.b[b].v[i];}cross(r_,mvv,c_);iw(&m.b[b],m.b[b].w,mvv);for(int i=0;i<3;i++)Lw[i]+=c_[i]+mvv[i];}
  double k=1/(m.mt*m.c[2]);xi[0]=m.c[0]+Lw[1]*k/w;xi[1]=m.c[1]-Lw[0]*k/w;}
 double err[2]={0,0},ef[2]={0,0};double accS[3]={0,0,0},angS[3];double swz=0;double tau=0;double sfwd=0;
 double href=P[P_H]+(fmin(S.kf[0],S.kf[1])<.7?.02:0);
 if(S.mode==0){
  double b[2];bstart(0,0,S.T,w,st,b);rv(S.psi,b,b);double ref[2]={piv[0]+b[0],piv[1]+b[1]};
  double k=6;for(int i=0;i<2;i++){err[i]=xi[i]-ref[i];cop[i]=xi[i]+k/w*err[i];}
  double c1[2]={(m.sp[0][0]+m.sp[1][0])/2,(m.sp[0][1]+m.sp[1][1])/2},dd[2]={cop[0]-c1[0],cop[1]-c1[1]};rv(-S.psi,dd,dd);dd[0]=clamp(dd[0],-.06,.06);dd[1]=clamp(dd[1],-.12,.12);rv(S.psi,dd,dd);cop[0]=c1[0]+dd[0];cop[1]=c1[1]+dd[1];
  if((S.tm>.3&&hypot(err[0],err[1])<.02)||S.tm>.9){S.mode=1;S.ts=0;S.tgtok=0;memcpy(S.p0,m.sp[sw],24);S.yaw0=fyaw[sw];S.nst=0;S.V=0.2;}
 }
 if(S.mode==1){
  S.ts+=dt;
  /* touchdown */
  double de=S.tgtok?hypot(m.sp[sw][0]-S.tgt[0],m.sp[sw][1]-S.tgt[1]):9;tau=S.ts/S.T;
  if((con[sw]&&(tau>.93||(tau>.6&&de<.15)))||S.ts>S.T+.12){
   dbg[20]=de;dbg[21]=S.ts;
   S.st=sw;sw=1-S.st;st=S.st;S.ts=0;S.T=P[P_T];S.nst++;
   double op[2]={piv[0],piv[1]};piv[0]=m.sp[st][0];piv[1]=m.sp[st][1];
   dbg[22]=hypot(piv[0]-op[0],piv[1]-op[1]);
   memcpy(S.p0,m.sp[sw],24);S.yaw0=fyaw[sw];S.tgtok=0;
   double b[2];bstart(S.V,S.r,S.T*P[P_SPARE],w,st,b);double e[2]={xi[0]-piv[0],xi[1]-piv[1]};rv(-S.psi,e,e);
   e[0]-=b[0];e[1]-=b[1];S.e0[0]=e[0];S.e0[1]=e[1];if(S.nst>2){S.off=clamp(S.off+.3*clamp(e[0],-.05,.05),-.12,.12);}
   tau=0;
  }
  double b[2],r=S.r;bstart(S.V,r,S.T*P[P_SPARE],w,st,b);
  double p0h=S.psi-r*S.ts;double br[2];rv(p0h,b,br);double g=exp(w*S.ts);
  double fy=fyaw[st];double kc=P[P_KCOP];
  double xx[2]={xi[0]-piv[0],xi[1]-piv[1]};double rem=fmax(S.T*P[P_SPARE]-S.ts,0);int N=8;double hh=rem/N;double cp[2];
  for(int i=0;i<=N;i++){double e[2]={xx[0]-br[0]*g,xx[1]-br[1]*g};if(i==0){err[0]=e[0];err[1]=e[1];}
   double c[2];rv(-fy,e,c);c[0]=clamp(kc*c[0],-P[P_COPB],P[P_COPF]);c[1]=clamp(kc*c[1],-P[P_COPL],P[P_COPL]);rv(fy,c,c);
   if(i==0){cp[0]=c[0];cp[1]=c[1];}if(i==N)break;double eh=exp(w*hh);for(int k=0;k<2;k++)xx[k]=c[k]+(xx[k]-c[k])*eh;g*=eh;}
  cop[0]=piv[0]+cp[0];cop[1]=piv[1]+cp[1];rv(-S.psi,err,ef);
  double nb[2];bstart(S.V,r,P[P_T]*P[P_SPARE],w,sw,nb);nb[0]-=S.off;double pe=S.psi+r*rem;rv(pe,nb,nb);
  double d[2]={xx[0]-nb[0],xx[1]-nb[1]};double sd=sw==1?1:-1;rv(-S.psi,d,d);
  double lat=clamp(sd*d[1],.12,.60);sfwd=clamp(d[0],-.5,.90);d[1]=sd*lat;d[0]=sfwd;
  double over=fmax((fabs(sfwd)-P[P_LMAX])/P[P_LMAX],(lat-.34)/.34);double Td=P[P_T]*clamp(1-fmax(over,1.2*(-sd*ef[1]-.07)),.76,1);S.T+=clamp(Td-S.T,-.2*dt/.02,.2*dt/.02);
  rv(S.psi,d,d);double nt[2]={piv[0]+d[0],piv[1]+d[1]};
  if(!S.tgtok){S.tgt[0]=nt[0];S.tgt[1]=nt[1];S.tgtok=1;}else for(int k=0;k<2;k++)S.tgt[k]+=(nt[k]-S.tgt[k])/8;
  double yt=pe+r*P[P_T]*.5;
  /* swing path */
  double T=S.T*P[P_HF],s_=clamp(S.ts/T,0,1),on=S.ts<T;double a=M_PI*s_,sp=(1-cos(a))/2,sv=on?M_PI/T*sin(a)/2:0,sa=on?M_PI*M_PI/T/T*cos(a)/2:0;
  double mid[2]={(S.p0[0]+S.tgt[0])/2-piv[0],(S.p0[1]+S.tgt[1])/2-piv[1]};rv(-S.psi,mid,mid);double bow=clamp(P[P_PASS]-sd*mid[1],0,.14);double bo[2]={0,sd*bow};rv(S.psi,bo,bo);
  double bs=sq(sin(a)),bv=on?M_PI/T*sin(2*a):0,ba=on?2*sq(M_PI/T)*cos(2*a):0;
  double T2=S.T;V3 pd,vd,ad,vs,ab,r_={m.sp[sw][0]-m.ank[sw][0],m.sp[sw][1]-m.ank[sw][1],m.sp[sw][2]-m.ank[sw][2]};
  Body*fb_=&m.b[3+3*sw];ptvel(m.ankv[sw],fb_->w,r_,vs);
  for(int k=0;k<2;k++){double dd=S.tgt[k]-S.p0[k];pd[k]=S.p0[k]+dd*sp+bo[k]*bs;vd[k]=dd*sv+bo[k]*bv;ad[k]=dd*sa+bo[k]*ba;}
  T=T2;s_=clamp(S.ts/T,0,1);on=S.ts<T;double H=P[P_CLR],z0=S.p0[2]*(1-sp);
  pd[2]=z0+H*16*sq(s_*(1-s_))-.006*s_*s_;vd[2]=on?(H*32*s_*(1-s_)*(1-2*s_)-.012*s_)/T:-.8;ad[2]=on?H*32*(1-6*s_+6*s_*s_)/T/T:0;
  if(!on)pd[2]=-.006-.8*(S.ts-T);
  for(int k=0;k<2;k++)accS[k]=ad[k]+500*(pd[k]-m.sp[sw][k])+40*(vd[k]-vs[k]);
  accS[2]=ad[2]+600*(pd[2]-m.sp[sw][2])+45*(vd[2]-vs[2]);
  double yd=S.yaw0+wrap(yt-S.yaw0)*sp;M3 Rd,Re;rot(2,yd,Rd);for(int i=0;i<3;i++)for(int j=0;j<3;j++){Re[3*i+j]=0;for(int k=0;k<3;k++)Re[3*i+j]+=m.Rf[sw][3*i+k]*Rd[3*j+k];}
  V3 er={(Re[7]-Re[5])/2,(Re[2]-Re[6])/2,(Re[3]-Re[1])/2};for(int k=0;k<3;k++)angS[k]=clamp(-500*er[k]-40*fb_->w[k],-250,250);
  S.zlow+=(clamp((fabs(sfwd)-.62)*.4,0,.06)-S.zlow)*.006;href-=S.zlow;
  dbg[23]=pd[0]-m.sp[sw][0];dbg[24]=pd[1]-m.sp[sw][1];dbg[25]=m.sp[sw][2];dbg[26]=pd[2];
  dbg[27]=hypot(xi[0]-piv[0],xi[1]-piv[1]);
  
 }
 S.h+=clamp(href-S.h,-.22*dt,.2*dt);
 /* ---- QP ---- */
 int nc=S.mode==0?2:1;int cl[2]={st,sw};int nf=12*nc;Qn=18+nf+4;Qme=6;
 for(int i=0;i<Qn;i++){Qg[i]=0;for(int j=0;j<Qn;j++)Qh[i][j]=0;}
 double row[NX];static double Jfc[12][3];static int fl[8];int k=0;V3 cr[8];double Jcr[8][3][NV],Jw[3][NV],Jv[3][NV];(void)Jfc;(void)fl;
 for(int c=0;c<nc;c++)for(int i=0;i<4;i++,k++){V3 lo={(i&1)?.095:-.048,(i&2)?.05:-.05,-.06};mv(m.Rf[cl[c]],lo,lo);for(int a=0;a<3;a++)cr[k][a]=m.ank[cl[c]][a]+lo[a];jac(&m,cl[c],6,cr[k],Jcr[k],Jw);}
 int ncr=k;
 /* full dynamics rows: M qdd + h - J'f */
 static double D_[NV][NX];memset(D_,0,sizeof D_);
 for(int i=0;i<NV;i++){for(int j=0;j<NV;j++)D_[i][j]=m.M[i][j];for(int c=0;c<ncr;c++)for(int a=0;a<3;a++)D_[i][18+3*c+a]=-Jcr[c][a][i];}
 Qm=0;for(int i=0;i<6;i++){memcpy(Qa[Qm],D_[i],sizeof(double)*Qn);Qb[Qm++]=-m.h[i];}
 double wsw=1;
 if(S.mode==1){int j=6*sw+2;if(q[j]<.45&&tau<.7){memset(row,0,sizeof row);row[6+j]=1;addrow(row,500*(.6-q[j])-15*dq[j],1.5*clamp((.45-q[j])/.3,0,1));}}
 for(int c=0;c<nc;c++){int l=cl[c];jac(&m,l,6,m.ank[l],Jv,Jw);Body*fb_=&m.b[3+3*l];
  V3 er={m.Rf[l][7],-m.Rf[l][6],0};
  for(int a=0;a<3;a++){memset(row,0,sizeof row);memcpy(row,Jv[a],sizeof(double)*NV);addrow(row,-20*m.ankv[l][a]-m.anka[l][a],1e4);
   memset(row,0,sizeof row);memcpy(row,Jw[a],sizeof(double)*NV);addrow(row,-20*fb_->w[a]-100*er[a]-fb_->al[a],a==2?300:300);}}
 /* com vertical */
 double vcl=clamp(6.8*(S.h-x[2]),-.5,P[P_CLIMB]);double azd=clamp(22*(vcl-m.vc[2]),-4,12);
 memset(row,0,sizeof row);memcpy(row,m.Jc[2],sizeof(double)*NV);addrow(row,azd-m.ac[2],1000);
 /* cop */
 {double s=w*w/(m.mt*G);for(int a=0;a<2;a++){memset(row,0,sizeof row);for(int c=0;c<ncr;c++)row[18+3*c+2]=s*(cr[c][a]-cop[a]);addrow(row,0,500);}}
 /* trunk */
 double wfac=hypot(err[0],err[1])>.10?.5:1;
 {M3 Rd,Re,A;rot(2,S.psi,Rd);rot(1,P[P_PITCH],A);mm(Rd,A,Rd);for(int i=0;i<3;i++)for(int j=0;j<3;j++){Re[3*i+j]=0;for(int k=0;k<3;k++)Re[3*i+j]+=m.R[3*i+k]*Rd[3*j+k];}
  V3 er={(Re[7]-Re[5])/2,(Re[2]-Re[6])/2,(Re[3]-Re[1])/2};
  for(int a=0;a<3;a++){memset(row,0,sizeof row);row[3+a]=1;addrow(row,a<2?-160*wfac*er[a]-24*m.w[a]:-100*er[a]-18*(m.w[a]-S.r),a<2?100:P[P_WYAW]);}
  dbg[28]=er[0];dbg[29]=er[1];dbg[30]=er[2];}
 if(S.mode==1){jac(&m,sw,6,m.sp[sw],Jv,Jw);Body*fb_=&m.b[3+3*sw];V3 r_,ab;for(int a=0;a<3;a++)r_[a]=m.sp[sw][a]-m.ank[sw][a];ptacc(m.anka[sw],fb_->al,fb_->w,r_,ab);
  for(int a=0;a<3;a++){memset(row,0,sizeof row);if(a==2){memcpy(row,Jv[a],sizeof(double)*NV);addrow(row,accS[a]-ab[a],P[P_WSZ]*(tau<.5?.6:1));}
   else{double c=cos(S.psi),s_=sin(S.psi),ux=a?-s_:c,uy=a?c:s_;for(int i=0;i<NV;i++)row[i]=ux*Jv[0][i]+uy*Jv[1][i];addrow(row,ux*(accS[0]-ab[0])+uy*(accS[1]-ab[1]),a?P[P_WLAT]:P[P_WSXY]);}
   memset(row,0,sizeof row);memcpy(row,Jw[a],sizeof(double)*NV);addrow(row,angS[a]-fb_->al[a],wsw);}}
 for(int i=0;i<18;i++)Qh[i][i]+=i<6?1e-3:2e-3;for(int i=18;i<18+nf;i++)Qh[i][i]+=2e-5;for(int i=18+nf;i<Qn;i++)Qh[i][i]+=i<18+nf+2?2000:200;
 /* inequalities */
 double lim[12];for(int j=0;j<12;j++){lim[j]=TL[j]*.99;}lim[2]*=fmin(S.kf[0],1);lim[8]*=fmin(S.kf[1],1);
 for(int j=0;j<12;j++){double iv=1/TL[j];for(int s=-1;s<=1;s+=2){for(int i=0;i<Qn;i++)Qa[Qm][i]=s*D_[6+j][i]*iv;Qb[Qm]=(-lim[j]-s*m.h[6+j])*iv;Qm++;}}
 double mu=P[P_MU];for(int c=0;c<ncr;c++)for(int a=0;a<2;a++)for(int s=-1;s<=1;s+=2){memset(Qa[Qm],0,sizeof Qa[0]);Qa[Qm][18+3*c+a]=s;Qa[Qm][18+3*c+2]=mu;Qb[Qm]=.2;Qm++;}
 for(int c=0;c<nc;c++)for(int s=-1;s<=1;s+=2){memset(Qa[Qm],0,sizeof Qa[0]);for(int i=4*c;i<4*c+4;i++){double rx=cr[i][0]-m.sp[cl[c]][0],ry=cr[i][1]-m.sp[cl[c]][1];Qa[Qm][18+3*i+2]=P[P_TOR];Qa[Qm][18+3*i]=-s*ry;Qa[Qm][18+3*i+1]=s*rx;}Qb[Qm]=0;Qm++;}
 for(int l=0;l<2;l++){memset(Qa[Qm],0,sizeof Qa[0]);int j=6*l+2;Qa[Qm][6+j]=.05;Qa[Qm][18+nf+l]=.05*10;Qb[Qm]=.05*clamp(900*(.09-q[j])-60*dq[j],-1e4,600);Qm++;}
 memset(Qa[Qm],0,sizeof Qa[0]);for(int i=0;i<ncr;i++)Qa[Qm][18+3*i+2]=.01;Qb[Qm++]=.01*.35*m.mt*G;
 {static const double hi[6]={.262,.785,9,9,.489,.436};static const int js[4]={0,1,4,5};
 for(int l=0;l<2;l++)if(S.mode==1&&l==sw)for(int k=0;k<4;k++)for(int s=-1;s<=1;s+=2){int j=6*l+js[k];double m_=hi[js[k]]-.02-s*q[j];if(m_>.25)continue;/* s=1 upper */
  memset(Qa[Qm],0,sizeof Qa[0]);Qa[Qm][6+j]=-s*.05;Qa[Qm][18+nf+2+l]=.05*10;Qb[Qm]=.05*clamp(-900*m_+60*s*dq[j],-1e4,600);Qm++;}}
 double X[NX];int na=0;int rc=qp(X,&na);
 if(rc==-1||rc==-2||!(fabs(X[0])<1e6)){dbg[0]=rc;return -1;}
 double sat=0;
 for(int j=0;j<12;j++){double tq=m.h[6+j];for(int i=0;i<Qn;i++)tq+=D_[6+j][i]*X[i];double kk=j==2?S.kf[0]:j==8?S.kf[1]:1;u[j]=clamp(tq/TL[j]/kk,-1,1);if(fabs(u[j])>.97)sat+=1<<j;S.qdd[6+j]=X[6+j];}
 for(int i=0;i<6;i++)S.qdd[i]=X[i];
 double az=m.ac[2];for(int i=0;i<NV;i++)az+=m.Jc[2][i]*X[i];
 dbg[0]=rc;dbg[1]=S.mode;dbg[2]=st;dbg[3]=S.ts;dbg[4]=ef[0];dbg[5]=ef[1];dbg[6]=S.V;dbg[7]=S.psi;dbg[8]=x[2];dbg[9]=S.h;dbg[10]=sat;dbg[11]=S.off;dbg[12]=fyaw[st];dbg[13]=S.kf[0];dbg[14]=S.kf[1];dbg[15]=S.dm;dbg[16]=S.bias[0];dbg[17]=S.bias[1];dbg[18]=sfwd;dbg[19]=S.T;dbg[31]=hypot(m.ankv[st][0],m.ankv[st][1]);dbg[32]=az;dbg[33]=S.prog;dbg[34]=u[st*6+2];
 /* knee strength and payload estimate */
 for(int i=0;i<31;i++){S.azh[i]=S.azh[i+1];S.vzh[i]=S.vzh[i+1];}S.azh[31]=az;S.vzh[31]=m.vc[2];S.hn++;
 {int kj=st*6+2;if(S.mode==1&&S.ts>.05&&S.hn>40&&q[kj]>.4&&!con[1-st]&&S.ts<S.T*.9){
   double me=(S.vzh[31]-S.vzh[17])/(14*dt),ex_=0;for(int i=0;i<14;i++)ex_+=S.azh[14+i]/14;double d=me-ex_;
   double td=0;td=fabs(u[kj]*TL[kj]*S.kf[st]);dbg[35]=d;
   if(td>50&&m.c[2]>.7){double lg=sqrt(.48*.48+.36*.36+2*.48*.36*cos(q[kj])),lev=.48*.36*sin(q[kj])/lg;
    double kt=clamp(S.kf[st]*(1+m.mt*d*lev/td),.3,1.15);S.kf[st]=clamp(S.kf[st]+.03*(kt-S.kf[st]),.36,1.08);}
   double c=1-fmax(S.kf[0],S.kf[1]);if(c>.04)S.dm=fmin(S.dm+25*c*dt,16);else if(c<-.04&&S.dm>0)S.dm=fmax(S.dm-10*dt*(-c),0);}}
 return 0;
}
/* tests */
int test(const double*x,const double*v,const double*rpy,const double*wb,const double*q,const double*dq,double*o){model(&m,x,v,rpy,wb,q,dq);memcpy(o,m.c,24);memcpy(o+3,m.vc,24);memcpy(o+6,m.ac,24);memcpy(o+9,m.sp,48);for(int i=0;i<3;i++)o[15+i]=m.w[i];double ke=0;double qd[18];memcpy(qd,v,24);memcpy(qd+3,m.w,24);memcpy(qd+6,dq,96);for(int i=0;i<18;i++)for(int j=0;j<18;j++)ke+=.5*qd[i]*m.M[i][j]*qd[j];o[18]=ke;double k2=0;for(int b=0;b<7;b++){V3 a;iw(&m.b[b],m.b[b].w,a);for(int i=0;i<3;i++)k2+=.5*(m.b[b].m*sq(m.b[b].v[i])+a[i]*m.b[b].w[i]);}for(int j=0;j<12;j++)k2+=.04*dq[j]*dq[j];o[19]=k2;return 0;}
/* returns KKT info of last QP */
double feas(const double*X){double w=0;for(int i=0;i<Qm;i++){double s=-Qb[i];for(int k=0;k<Qn;k++)s+=Qa[i][k]*X[k];if(i<Qme)s=-fabs(s);if(s<w)w=s;}return w;}
int qprand(int n,int me,int mi,const double*H,const double*g,const double*A,const double*b,double*x){Qn=n;Qme=me;Qm=me+mi;for(int i=0;i<n;i++){Qg[i]=g[i];for(int j=0;j<n;j++)Qh[i][j]=H[i*n+j];}for(int i=0;i<Qm;i++){Qb[i]=b[i];for(int j=0;j<n;j++)Qa[i][j]=A[i*n+j];}int na;return qp(x,&na);}
