#include <math.h>
#include <string.h>
#include <complex.h>
#undef I
#define J_ _Complex_I
typedef double D;
#define NV 18
#define NX 42
#define MC 80
#define DT 0.002
#define G 9.81
#define PI 3.14159265358979
// ---- parameters (set from python)
D Vmax=2.1,T0=0.25,W0=0.18,ZP=0.84,LAT=0.010,LATV=0.008,POFF=0.010,CXF=0.084,CXB=0.057,HEEL=0.55,QAL=0.72,CY=0.036,KC=2.0,HB=0.065,
  MT=41.6,CT=0.237,IX=1.55,IY=1.25,IZ=0.45,MU=0.6,PITCH0=0.0,VTAR=1.86,VTW=1.52,KVA=0.08,VAMAX=0.6,KTB=0.006,TMIN=0.92,BANG=0.2,TZ=1.07,WLIM=40,OXMIN=-0.03,BOW=0.21,KTR=160,DTR=24,KHD=100,DHD=18,TTH=0.95,ZF=0.062,CX=0.0,HZ=0.05,TX=0.0,ACC=1.25,WMAX=0.7,ALAT=1.1,TWF=1.0,
  wSt=1e4,wCz=1000,wCop=2000,wTr=300,wHd=4,wSz=200,wSx=20,wSo=60,KSX=500,DSX=40,KSZ=600,DSZ=45,DST=20,
  KZ=6.8,DZ=22,CLIMB=0.3,OXMAX=0.12,PACE=81,VMIN=1.4,ADAPT=1,YLK=0.0,SMIN=0.16,TSH=0.35,ACCEPT=0.0,DEPTH=0.0,VWK=9,VSH=9;
static const D TL[6]={60,95,240,240,190,120};
// ---- small vec
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mm(const D*A,const D*B,D*C){D T[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,T,72);}
static void mv(const D*A,const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=A[3*i]*v[0]+A[3*i+1]*v[1]+A[3*i+2]*v[2];memcpy(o,t,24);}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);D X[9]={1,0,0,0,c,-s,0,s,c},Y[9]={c,0,s,0,1,0,-s,0,c},Z[9]={c,-s,0,s,c,0,0,0,1};memcpy(R,ax==0?X:ax==1?Y:Z,72);}
// ---- model
typedef struct{D R[9],o[3],w[3],v[3],al[3],a[3];}Fr; // frame, origin, vel, bias acc
static D M[NV][NV],h[NV],Jcz[NV],Jcom[3][NV],com[3],vcom[3],acomb[3],mtot,Lw[3];
static Fr base,ft[2]; static D Jf[2][6][NV]; // foot (ankle) jac: lin, ang
static D axw[12][3],org[12][3];
static void addbody(const Fr*f,const D*cl,D m,const D*Il,int leg,int nj){
  D r[3],c[3],vc[3],ac[3],t[3],t2[3];mv(f->R,cl,r);
  for(int i=0;i<3;i++)c[i]=f->o[i]+r[i];
  cr(f->w,r,t);for(int i=0;i<3;i++)vc[i]=f->v[i]+t[i];
  cr(f->w,t,t2);cr(f->al,r,t);for(int i=0;i<3;i++)ac[i]=f->a[i]+t[i]+t2[i];
  static D Jv[3][NV],Jw[3][NV];memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);
  D d[3]={c[0]-base.o[0],c[1]-base.o[1],c[2]-base.o[2]};
  for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;D e[3]={0,0,0},x[3];e[i]=1;cr(e,d,x);for(int k=0;k<3;k++)Jv[k][3+i]=x[k];}
  int idx[12],n=0;for(int i=0;i<6;i++)idx[n++]=i;
  for(int j=0;j<nj;j++){int g=leg*6+5-j;D e[3]={c[0]-org[g][0],c[1]-org[g][1],c[2]-org[g][2]},x[3];cr(axw[g],e,x);
    for(int k=0;k<3;k++){Jv[k][6+g]=x[k];Jw[k][6+g]=axw[g][k];}idx[n++]=6+g;}
  D Iw[9],Rt[9],A[9];for(int i=0;i<3;i++)for(int k=0;k<3;k++){Rt[3*i+k]=f->R[3*k+i];A[3*i+k]=f->R[3*i+k]*Il[k];}mm(A,Rt,Iw);
  D Lb[3],wL[3],Ia[3];mv(Iw,f->w,Lb);cr(f->w,Lb,wL);mv(Iw,f->al,Ia);
  for(int p=0;p<n;p++){int i=idx[p];D IJ[3];for(int k=0;k<3;k++)IJ[k]=Iw[3*k]*Jw[0][i]+Iw[3*k+1]*Jw[1][i]+Iw[3*k+2]*Jw[2][i];
    for(int q=0;q<n;q++){int j=idx[q];D s=0;for(int k=0;k<3;k++)s+=m*Jv[k][i]*Jv[k][j]+IJ[k]*Jw[k][j];M[i][j]+=s;}
    for(int k=0;k<3;k++){h[i]+=m*Jv[k][i]*(ac[k]+(k==2?G:0))+Jw[k][i]*(Ia[k]+wL[k]);Jcom[k][i]+=m*Jv[k][i];}}
  mtot+=m;cr(c,vc,t);for(int k=0;k<3;k++){com[k]+=m*c[k];vcom[k]+=m*vc[k];acomb[k]+=m*ac[k];Lw[k]+=m*t[k]+Lb[k];}
}
static void child(Fr*f,const D*off,int ax,D q,D dq,int g){
  D r[3],t[3],t2[3];mv(f->R,off,r);cr(f->w,r,t);cr(f->w,t,t2);D u[3];cr(f->al,r,u);
  for(int i=0;i<3;i++){f->o[i]+=r[i];f->v[i]+=t[i];f->a[i]+=u[i]+t2[i];}
  if(ax<0)return;
  D a[3]={f->R[ax],f->R[3+ax],f->R[6+ax]};D ad[3]={a[0]*dq,a[1]*dq,a[2]*dq};cr(f->w,ad,t);
  for(int i=0;i<3;i++){f->al[i]+=t[i];f->w[i]+=ad[i];axw[g][i]=a[i];org[g][i]=f->o[i];}
  D Q[9];rot(ax,q,Q);mm(f->R,Q,f->R);
}
static D mtrunk;
static void model(const D*p,const D*v,const D*rpy,const D*wb,const D*q,const D*dq){
  memset(M,0,sizeof M);memset(h,0,sizeof h);memset(Jcom,0,sizeof Jcom);mtot=0;
  for(int k=0;k<3;k++)com[k]=vcom[k]=acomb[k]=Lw[k]=0;
  D A[9],B[9],C[9];rot(2,rpy[2],A);rot(1,rpy[1],B);rot(0,rpy[0],C);mm(A,B,A);mm(A,C,base.R);
  for(int i=0;i<3;i++){base.o[i]=p[i];base.v[i]=v[i];base.al[i]=base.a[i]=0;}mv(base.R,wb,base.w);
  D sc=mtrunk/41.6;D ct[3]={CX,0,CT},It[3]={IX*sc,IY*sc,IZ*sc};addbody(&base,ct,mtrunk,It,0,0);
  for(int l=0;l<2;l++){Fr f=base;int o=l*6;D z0[3]={0,0,0},hp[3]={TX,l?0.105:-0.105,-HZ};
    child(&f,hp,2,q[o+5],dq[o+5],o+5);child(&f,z0,0,q[o+4],dq[o+4],o+4);child(&f,z0,1,q[o+3],dq[o+3],o+3);
    D c1[3]={0,0,-0.24},I1[3]={.117,.117,.012};addbody(&f,c1,6.1,I1,l,3);
    D k[3]={0,0,-0.48};child(&f,k,1,q[o+2],dq[o+2],o+2);
    D c2[3]={0,0,-0.18},I2[3]={.044,.044,.006};addbody(&f,c2,4.1,I2,l,4);
    D an[3]={0,0,-0.36};child(&f,an,1,q[o+1],dq[o+1],o+1);child(&f,z0,0,q[o],dq[o],o);
    D c3[3]={.0235,0,-.035},I3[3]={.0025,.004,.005};addbody(&f,c3,1.6,I3,l,6);
    ft[l]=f;memset(Jf[l],0,sizeof Jf[l]);
    D d[3]={f.o[0]-p[0],f.o[1]-p[1],f.o[2]-p[2]};
    for(int i=0;i<3;i++){Jf[l][i][i]=1;Jf[l][3+i][3+i]=1;D e[3]={0,0,0},x[3];e[i]=1;cr(e,d,x);for(int k2=0;k2<3;k2++)Jf[l][k2][3+i]=x[k2];}
    for(int j=0;j<6;j++){D e[3]={f.o[0]-org[o+j][0],f.o[1]-org[o+j][1],f.o[2]-org[o+j][2]},x[3];cr(axw[o+j],e,x);for(int k2=0;k2<3;k2++){Jf[l][k2][6+o+j]=x[k2];Jf[l][3+k2][6+o+j]=axw[o+j][k2];}}
  }
  for(int j=0;j<12;j++){M[6+j][6+j]+=0.08;h[6+j]+=1.8*dq[j];}
  for(int k=0;k<3;k++){com[k]/=mtot;vcom[k]/=mtot;acomb[k]/=mtot;for(int i=0;i<NV;i++)Jcom[k][i]/=mtot;}
}
// ---- QP  min .5x'Hx+g'x, first me rows equality C x + c = 0, rest >=0 (Goldfarb-Idnani)
static D H[NX][NX],g_[NX],Cn[MC][NX],c0[MC];static int nx,nc,me;
static D JJ[NX][NX],Rr[NX][NX];
static int addc(D*d,int*iq){for(int j=nx-1;j>*iq;j--){D a=d[j-1],b=d[j],r=hypot(a,b);if(r<1e-300)continue;D c=a/r,s=b/r;d[j-1]=r;d[j]=0;
    for(int k=0;k<nx;k++){D u=JJ[k][j-1],v=JJ[k][j];JJ[k][j-1]=c*u+s*v;JJ[k][j]=-s*u+c*v;}}
  if(fabs(d[*iq])<1e-11)return 0;for(int i=0;i<=*iq;i++)Rr[i][*iq]=d[i];(*iq)++;return 1;}
static void delc(int*A,D*u,int*iq,int l){int q=-1;for(int i=me;i<*iq;i++)if(A[i]==l){q=i;break;}if(q<0)return;
  for(int i=q;i<*iq-1;i++){A[i]=A[i+1];u[i]=u[i+1];for(int k=0;k<nx;k++)Rr[k][i]=Rr[k][i+1];}
  u[*iq-1]=u[*iq];A[*iq-1]=A[*iq];(*iq)--;
  for(int j=q;j<*iq;j++){D a=Rr[j][j],b=Rr[j+1][j],r=hypot(a,b);if(r<1e-300)continue;D c=a/r,s=b/r;
    for(int k=j;k<*iq;k++){D x=Rr[j][k],y=Rr[j+1][k];Rr[j][k]=c*x+s*y;Rr[j+1][k]=-s*x+c*y;}
    for(int k=0;k<nx;k++){D x=JJ[k][j],y=JJ[k][j+1];JJ[k][j]=c*x+s*y;JJ[k][j+1]=-s*x+c*y;}}}
int qpit;
static int qp(D*x){static D L[NX][NX];D d[NX+1],z[NX],r[NX+1],u[MC+1];int A[MC+1],iq=0;char act[MC]={0};int n=nx;
  for(int i=0;i<n;i++)for(int j=0;j<=i;j++){D s=H[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=0)return -1;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}
  // JJ = L^-T : JJ[i][j] = (L^-1)[j][i]
  memset(JJ,0,sizeof JJ);for(int c=0;c<n;c++){for(int i=c;i<n;i++){D s=(i==c);for(int k=c;k<i;k++)s-=L[i][k]*JJ[c][k];JJ[c][i]=s/L[i][i];}}
  D y[NX];for(int j=0;j<n;j++){D s=0;for(int k=0;k<=j;k++)s+=JJ[k][j]*g_[k];y[j]=-s;}
  for(int i=0;i<n;i++){D s=0;for(int j=i;j<n;j++)s+=JJ[i][j]*y[j];x[i]=s;}
  memset(Rr,0,sizeof Rr);qpit=0;
  #define CD for(int j=0;j<n;j++)d[j]=0;for(int k=0;k<n;k++){D a=np[k];if(a!=0)for(int j=0;j<n;j++)d[j]+=JJ[k][j]*a;}\
    for(int i=0;i<n;i++){D s=0;for(int j=iq;j<n;j++)s+=JJ[i][j]*d[j];z[i]=s;}\
    for(int i=iq-1;i>=0;i--){D s=d[i];for(int j=i+1;j<iq;j++)s-=Rr[i][j]*r[j];r[i]=s/Rr[i][i];}
  for(int e=0;e<me;e++){D*np=Cn[e];CD D zz=0,zn=0,s=c0[e];for(int i=0;i<n;i++){zz+=z[i]*z[i];zn+=z[i]*np[i];s+=np[i]*x[i];}
    D t=zz>1e-18?-s/zn:0;for(int i=0;i<n;i++)x[i]+=t*z[i];u[iq]=t;for(int k=0;k<iq;k++)u[k]-=t*r[k];A[iq]=e;if(!addc(d,&iq))return -2;}
  for(int it=0;it<150;it++){int ip=-1;D ss=-1e-7;for(int i=me;i<nc;i++)if(!act[i]){D s=c0[i];for(int k=0;k<n;k++)s+=Cn[i][k]*x[k];if(s<ss){ss=s;ip=i;}}
    if(ip<0)return 0;D*np=Cn[ip];u[iq]=0;A[iq]=ip;
    for(int in=0;in<150;in++){qpit++;CD D t1=1e300;int l=-1;for(int k=me;k<iq;k++)if(r[k]>1e-14&&u[k]/r[k]<t1){t1=u[k]/r[k];l=A[k];}
      D zz=0,zn=0,s=c0[ip];for(int i=0;i<n;i++){zz+=z[i]*z[i];zn+=z[i]*np[i];s+=np[i]*x[i];}
      D t2=zz>1e-16?-s/zn:1e300;D t=t1<t2?t1:t2;if(t>=1e299)return -3;
      if(t2>=1e299){for(int k=0;k<iq;k++)u[k]-=t*r[k];u[iq]+=t;act[l]=0;delc(A,u,&iq,l);continue;}
      for(int i=0;i<n;i++)x[i]+=t*z[i];for(int k=0;k<iq;k++)u[k]-=t*r[k];u[iq]+=t;
      if(t==t2){act[ip]=1;if(!addc(d,&iq)){return -4;}break;}
      act[l]=0;delc(A,u,&iq,l);}}
  return 1;}
static void task(const D*row,int off,int n,D rhs,D w){ // w*(row.x - rhs)^2, row starts at var off
  for(int i=0;i<n;i++){D a=w*row[i];if(a==0)continue;g_[off+i]-=a*rhs;for(int j=0;j<n;j++)H[off+i][off+j]+=a*row[j];}}
// ---- controller state
static int mode,st,stepn,hasq,fellt;static D ts,T,psi0,V,rr,ox,oy,psi,ttot,prog,lastd,gx0,gy0,kf[2],wobble,tstart;
static D vavg,Vadj,px0,py0;static int wkp,isdown;static double complex A0,tgt;static int tgtok;static D p0s[3],qh[8][NV];static int qi;
static D vzb[16],aze[16];static int nzb,vzi;static D tb[2],ow[24][2];static int on_,ocnt,oi_;static D ig[2];static D plast;
D dbg[40];
static D cl(D x,D a,D b){return x<a?a:x>b?b:x;}
static D wrap(D a){while(a>PI)a-=2*PI;while(a<-PI)a+=2*PI;return a;}
static void restart(void){vavg=0;Vadj=fmin(Vadj,0)-(fellt?.1:0);mode=0;ts=0;V=0.3;rr=0;stepn=0;tgtok=0;hasq=0;memset(qh,0,sizeof qh);nzb=0;on_=0;ocnt=0;wobble=0;}
void reset(void){memset(&dbg,0,sizeof dbg);restart();mtrunk=MT;kf[0]=kf[1]=1;ox=oy=0;ttot=0;prog=0;lastd=-1;tb[0]=tb[1]=0;gx0=1e9;fellt=0;psi=1e9;Vadj=0;wkp=0;}
static double complex refstart(D sgn,D E,D V,D r,D T,D W){ // start capture point relative to pivot, sgn=+1: stance right
  double complex ro=cexp(J_*r*T),hf=cexp(J_*r*T/2);double complex sa=(V*T+J_*sgn*W)*hf,sb=(V*T-J_*sgn*W)*hf;return (E*sa+ro*sb)/(E*E-ro*ro);}
// in: x y z vx vy vz r p y wx wy wz q12 dq12 cL cR gx gy ok ; out cmd12
int step(const D*in,D*out){
  ttot+=DT;for(int i=0;i<12;i++)out[i]=0;
  if(in[40]<0.5){if(!isdown){fellt=1;restart();isdown=1;}else{D va=Vadj;restart();Vadj=va;}psi=1e9;return 1;}isdown=0;
  D p[3],v[3],rpy[3],w[3],q[12],dq[12];memcpy(p,in,24);memcpy(v,in+3,24);memcpy(rpy,in+6,24);memcpy(w,in+9,24);memcpy(q,in+12,96);memcpy(dq,in+24,96);
  int con[2]={in[37]>0.5,in[36]>0.5}; // [right,left]
  // tilt jump detector
  {D sr=sin(rpy[0]-tb[0]),cr_=cos(rpy[0]-tb[0]),tp=tan(rpy[1]-tb[1]);D rd=w[0]+tp*(sr*w[1]+cr_*w[2]),pd=cr_*w[1]-sr*w[2];
   if(on_==0){ig[0]=rpy[0];ig[1]=rpy[1];}else{ig[0]+=rd*DT;ig[1]+=pd*DT;}
   ow[on_%24][0]=rpy[0]-ig[0];ow[on_%24][1]=rpy[1]-ig[1];on_++;
   if(on_>=24){D a[2]={0,0},b[2]={0,0};for(int k=0;k<8;k++)for(int c=0;c<2;c++){a[c]+=ow[(on_-1-k)%24][c]/8;b[c]+=ow[(on_-24+k)%24][c]/8;}
     if(hypot(a[0]-b[0],a[1]-b[1])>0.024)ocnt++;else ocnt=0;
     if(ocnt>=9){tb[0]+=a[0]-b[0];tb[1]+=a[1]-b[1];on_=0;ocnt=0;}}
   rpy[0]-=tb[0];rpy[1]-=tb[1];}
  // latency prediction
  {D a[NV]={0};int n=(int)(LATV/DT+.5);for(int k=0;k<n;k++)for(int i=0;i<NV;i++)a[i]+=qh[(qi+8-k)%8][i]*DT;
   for(int i=0;i<3;i++){v[i]+=a[i];}for(int i=0;i<12;i++)dq[i]+=a[6+i];
   for(int i=0;i<3;i++)p[i]+=LAT*v[i];for(int i=0;i<12;i++)q[i]+=LAT*dq[i];
   D sr=sin(rpy[0]),cr_=cos(rpy[0]),tp=tan(rpy[1]);D rd=w[0]+tp*(sr*w[1]+cr_*w[2]),pd=cr_*w[1]-sr*w[2],yd=(sr*w[1]+cr_*w[2])/cos(rpy[1]);
   rpy[0]+=LAT*rd;rpy[1]+=LAT*pd;rpy[2]+=LAT*yd;}
  model(p,v,rpy,w,q,dq);
  if(psi>1e8)psi=rpy[2];
  // progress and pace
  D gx=in[38],gy=in[39],dg=hypot(gx-p[0],gy-p[1]);
  if(hypot(gx-gx0,gy-gy0)>0.5){gx0=gx;gy0=gy;lastd=dg;}else{prog+=lastd-dg;lastd=dg;}
  D be=wrap(atan2(gy-p[1],gx-p[0])-psi);
  D om=sqrt(G/(com[2]>0.6?com[2]:0.6));
  if(mode==1&&ts>.05&&ts<.15&&con[st]){D cy=cos(rpy[2]),sy_=sin(rpy[2]),zx=ft[st].R[2],zy=ft[st].R[5];D tp=zx*cy+zy*sy_,tr=zx*sy_-zy*cy;
    if(fabs(tp)<.2&&fabs(tr)<.2){tb[0]+=KTB*cl(tr,-.06,.06);tb[1]+=KTB*cl(tp,-.06,.06);}}
  // yaw plan
  D Vn=V>0.5?V:0.5;D rmax=fmin(WMAX,ALAT/Vn);D rd=cl(2.5*be,-rmax,rmax);if(mode==0)rd=0;if(wobble>0)rd*=0.6;
  rr+=cl(rd-rr,-2*DT,2*DT);psi=wrap(psi+rr*DT);{D e=wrap(psi-rpy[2]);if(fabs(e)>0.7)psi=wrap(rpy[2]+cl(e,-.7,.7));}
  int wk_=kf[0]<0.75||kf[1]<0.75;if(wk_!=wkp){wkp=wk_;Vadj=0;}D Vt=((wk_?VWK:Vmax)+Vadj)*cl(1.15-0.6*fabs(be),0.45,1);if(fabs(be)>0.6){D R=fmax(0.3,(dg-0.0)/(2*fmax(sin(fmin(fabs(be),1.57)),.3))+0.3);Vt=fmin(Vt,fmax(0.5,R*WMAX));}
  if(ttot>10){D need=(PACE-prog)/fmax(40-ttot,0.5)/0.7;Vt=fmin(Vt,fmax(need,VMIN));}
  
  if(wobble>0){Vt=fmin(Vt,0.85*Vmax);wobble-=DT;}
  if(mode==1)V+=cl(Vt-V,-2*DT,(V>1.5?.7:1)*ACC*DT);
  // capture point
  D sx=0,sy=0;
  if(mode==0){sx=(ft[0].o[0]+ft[1].o[0])/2;sy=(ft[0].o[1]+ft[1].o[1])/2;}else{sx=ft[st].o[0];sy=ft[st].o[1];}
  D pc[3]={sx,sy,0},Lp[3],t3[3];D mv3[3]={mtot*vcom[0],mtot*vcom[1],mtot*vcom[2]};cr(pc,mv3,t3);for(int k=0;k<3;k++)Lp[k]=Lw[k]-t3[k];
  // Lp includes vertical-velocity term; remove it so v is horizontal
  D hz=com[2];D vx=(Lp[1]+(com[0]-sx)*mtot*vcom[2])/(mtot*hz),vy=(-Lp[0]+(com[1]-sy)*mtot*vcom[2])/(mtot*hz);
  double complex xi=(com[0]+vx/om)+J_*(com[1]+vy/om),cop,e=0;
  D zref=ZP,E=exp(om*T0),len=0;int sw=1-st;
  ts+=DT;
  if(mode==0){
    if(ts<=DT*1.5){D bb=be;st=bb>0?1:0; st=0;plast=p[2];psi=rpy[2];}
    double complex ch=cexp(J_*psi);
    D sg=st==0?1:-1;double complex mid=sx+J_*sy,piv=ft[st].o[0]+J_*ft[st].o[1]+POFF*ch;
    double complex goal=piv+ch*refstart(sg,E,V,0,T0,W0);
    D s=cl((ts-0.25)/TSH,0,1);double complex r0=mid+POFF*ch,ref=r0+(goal-r0)*s;double complex rdot=(s>0&&s<1)?(goal-r0)/TSH:0;
    e=xi-ref;cop=xi+1.5*e-rdot/om;
    // clamp within support in heading frame about middle
    double complex cc=(cop-r0)*conj(ch);cop=r0+ch*(cl(creal(cc),-.06,.06)+J_*cl(cimag(cc),-.13,.13));
    zref=plast+(ZP-plast)*cl(ts/0.5,0,1);
    D lat=cimag((xi-piv)*conj(ch))*sg;
    if(ts>0.3+TSH&&(lat<W0/(E+1)+0.012||ts>1.6)){mode=1;goto newstep;}
  }else if(0){
newstep: ts=0;T=T0;psi0=psi;tgtok=0;sw=1-st;for(int k=0;k<3;k++)p0s[k]=ft[sw].o[k];stepn++;A0=refstart(st==0?1:-1,E,V,rr,T0,W0);
  }
  double complex newa=0;D psin=psi;
  if(mode==1){
    // touchdown?
    D tau=ts/T;D dd=tgtok?hypot(ft[sw].o[0]-creal(tgt),ft[sw].o[1]-cimag(tgt)):9;
    if((con[sw]&&(tau>0.93||(tau>0.6&&dd<0.22&&ft[sw].o[2]<0.085)))||ts>T+0.15){
      D tl=ts;{D vs=((p[0]-px0)*cos(psi)+(p[1]-py0)*sin(psi))/ts;px0=p[0];py0=p[1];vavg=stepn<3?vs:vavg+.3*(vs-vavg);
        if(stepn>10&&fabs(be)<.35&&wobble<=0&&fabs(V-Vt)<.08)Vadj=cl(Vadj+KVA*(((kf[0]<.75||kf[1]<.75)?VTW:VTAR)-vavg),-.5,VAMAX);}
      st=sw;sw=1-st;double complex piv=ft[st].o[0]+J_*ft[st].o[1]+POFF*cexp(J_*psi);
      ts=0;T=T0;psi0=psi;tgtok=0;for(int k=0;k<3;k++)p0s[k]=ft[sw].o[k];stepn++;A0=refstart(st==0?1:-1,E,V,rr,T0,W0);
      e=(xi-piv)*conj(cexp(J_*psi0))-A0;if(stepn>2)ox=cl(ox+0.3*cl(creal(e),-.1,.1),OXMIN,OXMAX);
      dbg[20]=creal(e);dbg[21]=cimag(e);dbg[22]=tl;tau=0;
      if((creal(e)>.11||creal(e)<-.25||fabs(cimag(e))>.11)&&stepn>4)wobble=0.8;
    }
    D sg=st==0?1:-1;double complex ch=cexp(J_*psi0);double complex piv=ft[st].o[0]+J_*ft[st].o[1]+POFF*ch;
    E=exp(om*T);double complex rel=(xi-piv)*conj(ch);e=rel-A0*exp(om*ts);
    D dxm=CXF;if(kf[st]<0.7)dxm=fmin(dxm,.055);
    D ux=cl(KC*creal(e),-CXB,dxm),uy=cl(KC*cimag(e),-CY,CY);cop=piv+ch*(ux+J_*uy);
    double complex ee=e;D tr=fmax(T-ts,0),dt=tr/12;for(int k=0;k<12;k++)ee+=dt*om*(ee-(cl(KC*creal(ee),-CXB,dxm)+J_*cl(KC*cimag(ee),-CY,CY)));
    double complex xT=A0*E+ee,ro=cexp(J_*rr*T);D Va=V+ACCEPT*cl(creal(ee)/ (T/(E-1)),-1,1);
    newa=refstart(-sg,exp(om*T0),Va,rr,T0,W0);
    double complex np=xT-ro*newa+(ox-POFF)*ro+POFF; // next ankle rel. to this ankle
    D fx=cl(creal(np),-.6,.95),fy=cimag(np)*sg;fy=cl(fy,SMIN,.50);len=fx;
    if(ts<0.7*T){D c=fmin(.66/fmax(fabs(fx),.1),.32/fmax(fy,.05));D Tn=T0*cl(c,TMIN,1);T+=(Tn-T)*.05;}
    double complex nt=ft[st].o[0]+J_*ft[st].o[1]+ch*(fx+J_*sg*fy);
    if(!tgtok){tgt=nt;tgtok=1;}else tgt+=(nt-tgt)*0.12;
    psin=psi0+rr*T;
    zref=ZP-cl((len-.55)*.35,0,.06);if(kf[st]<.7)zref+=.02;
  }
  // ---- build QP
  int feet[2],nf=0;if(mode==0){feet[nf++]=0;feet[nf++]=1;}else feet[nf++]=st;
  nx=18+12*nf;memset(H,0,sizeof H);memset(g_,0,sizeof g_);memset(Cn,0,sizeof Cn);
  const D FS=100;
  for(int i=0;i<18;i++)H[i][i]=1e-3;for(int i=18;i<nx;i++)H[i][i]=(i%3==2)?2e-2:4e-2;
  D cpt[8][3];int nk=0;for(int f=0;f<nf;f++)for(int c=0;c<4;c++){D l[3]={(c&1)?.098:-.051,(c&2)?.053:-.053,-.06};mv(ft[feet[f]].R,l,cpt[nk]);for(int k=0;k<3;k++)cpt[nk][k]+=ft[feet[f]].o[k];nk++;}
  // contact jac transposed, in rows JcT[18][12nf]
  static D Jt[NV][24];memset(Jt,0,sizeof Jt);
  for(int c=0;c<nk;c++){int f=feet[c/4];D d[3];for(int k=0;k<3;k++)d[k]=cpt[c][k]-ft[f].o[k];
    for(int i=0;i<NV;i++){D a[3]={Jf[f][3][i],Jf[f][4][i],Jf[f][5][i]},x[3];cr(a,d,x);for(int k=0;k<3;k++)Jt[i][3*c+k]=(Jf[f][k][i]+x[k])*FS;}}
  me=6;nc=6;
  for(int i=0;i<6;i++){D s=i<3?0.02:0.05;for(int j=0;j<18;j++)Cn[i][j]=M[i][j]*s;for(int j=0;j<3*nk;j++)Cn[i][18+j]=-Jt[i][j]*s;c0[i]=h[i]*s;}
  D lim[12];
  for(int j=0;j<12;j++){D L=TL[j%6]*0.985;if(j%6==2)L*=fmin(kf[j/6],1);lim[j]=L;
    for(int sgn=-1;sgn<=1;sgn+=2){D s=sgn/L;for(int k=0;k<18;k++)Cn[nc][k]=-s*M[6+j][k];for(int k=0;k<3*nk;k++)Cn[nc][18+k]=s*Jt[6+j][k];c0[nc]=1-s*h[6+j];nc++;}}
  D mu=MU*.72;for(int c=0;c<nk;c++){int b=18+3*c;Cn[nc][b+2]=1;c0[nc++]=0;for(int a=0;a<2;a++)for(int s=-1;s<=1;s+=2){Cn[nc][b+2]=mu;Cn[nc][b+a]=s;c0[nc++]=0;}}
  // stance feet
  for(int f=0;f<nf;f++){int fi=feet[f];Fr*F=&ft[fi];int late=mode==1&&ts>HEEL*T;D l[3]={late?.092:0,0,late?-.06:0},d[3],wv[3],ac[3],aw[3];mv(F->R,l,d);
    cr(F->w,d,wv);cr(F->w,wv,ac);cr(F->al,d,aw);
    for(int k=0;k<3;k++){D row[18];for(int i=0;i<18;i++){D a[3]={Jf[fi][3][i],Jf[fi][4][i],Jf[fi][5][i]},x[3];cr(a,d,x);row[i]=Jf[fi][k][i]+x[k];}
      task(row,0,18,-F->a[k]-ac[k]-aw[k]-DST*(F->v[k]+wv[k]),wSt);
      // rotation: in foot axes, pitch is soft late in the step
      D ax[3]={F->R[k],F->R[3+k],F->R[6+k]};D rw[18];D rh=0;for(int i=0;i<18;i++)rw[i]=ax[0]*Jf[fi][3][i]+ax[1]*Jf[fi][4][i]+ax[2]*Jf[fi][5][i];
      for(int i=0;i<3;i++)rh+=ax[i]*(-F->al[i]-DST*F->w[i]);task(rw,0,18,rh,(late&&k==1)?10:wSt*.02);}}
  for(int l=0;l<2;l++){int j=l*6+1;if(q[j]<-QAL+.04){D row[18]={0};row[6+j]=1;D a=500*(-QAL-q[j])-35*dq[j];if(a>0||q[j]<-QAL)task(row,0,18,cl(a,-100,250),150);}}
  // com height
  D vzr=KZ*(zref-p[2]);vzr=cl(vzr,-.5,CLIMB);D azd=cl(DZ*(vzr-vcom[2]),-7,12);task(Jcom[2],0,18,azd-acomb[2],wCz);
  // cop
  {D rx[24]={0},ry[24]={0};D s=FS/(mtot*hz);for(int c=0;c<nk;c++){D X=cpt[c][0]-creal(cop),Y=cpt[c][1]-cimag(cop),Z=cpt[c][2];
     ry[3*c]=Z*s;ry[3*c+2]=-X*s;rx[3*c+1]=-Z*s;rx[3*c+2]=Y*s;}task(rx,18,3*nk,0,wCop);task(ry,18,3*nk,0,wCop);}
  // trunk
  {D cy=cos(rpy[2]),sy_=sin(rpy[2]);D er=-rpy[0],ep=PITCH0-rpy[1];D ew[3]={cy*er-sy_*ep,sy_*er+cy*ep,wrap(psi-rpy[2])};D wk=wobble>0?.7:1;
   for(int k=0;k<3;k++){D row[18]={0};row[3+k]=1;D wd=k==2?rr:0;D al=k<2?KTR*wk*ew[k]-DTR*base.w[k]:KHD*ew[k]-DHD*(base.w[k]-wd);task(row,0,18,al,k<2?wTr:wHd);}}
  D zsw=0;
  if(mode==1){D tau=cl(ts/T,0,1);Fr*F=&ft[sw];D sg=st==0?1:-1;double complex ch=cexp(J_*psi0);
    D th=cl(tau/TTH,0,1),Th=T*TTH,s=(1-cos(PI*th))/2,sd=th<1?PI/2*sin(PI*th)/Th:0,sdd=th<1?PI*PI/2*cos(PI*th)/Th/Th:0;
    if(BANG>0){const D c=1-BANG,A=1/(.25-BANG*BANG/12.);D u=th<.5?th:1-th,sg2=th<.5?1:-1,m=(1-BANG)/2,ss,sv,sa;c;
      if(u<=m){ss=A*u*u/2;sv=A*u;sa=A;}else{D w_=u-m;ss=A*(m*m/2+m*w_+w_*w_/2-w_*w_*w_/(3*BANG));sv=A*(m+w_-w_*w_/BANG);sa=A*(1-2*w_/BANG);}
      if(th>=1)sa=0;s=th<.5?ss:1-ss;sd=th<1?sv/Th:0;sdd=sg2*sa/Th/Th;}
    double complex P0=p0s[0]+J_*p0s[1],S=ft[st].o[0]+J_*ft[st].o[1];
    double complex dl=tgt-P0;D m0=cimag((P0-S)*conj(ch))*sg,m1=cimag((tgt-S)*conj(ch))*sg;D bow=cl(BOW-(m0+m1)/2,0,.14)*sg;
    double complex Bw=ch*J_*bow;D bp=sin(PI*th)*sin(PI*th),bv=th<1?PI*sin(2*PI*th)/Th:0,ba=th<1?2*PI*PI*cos(2*PI*th)/Th/Th:0;
    double complex pd=P0+dl*s+Bw*bp,vd=dl*sd+Bw*bv,ad=dl*sdd+Bw*ba;
    D zd,zv,za;D tz=cl(ts/(T*TZ),0,1),b=sin(PI*tz);D z0=p0s[2]*(1-s)+ZF*s;zd=z0+HB*b*b;zv=HB*PI*sin(2*PI*tz)/(T*TZ)+(ZF-p0s[2])*sd;za=HB*2*PI*PI*cos(2*PI*tz)/T/T/TZ/TZ;
    if(ts>T*TZ){zd=ZF-.8*(ts-T*TZ);zv=-.8;za=0;}
    zsw=zd;
    D ax=creal(ad)+KSX*(creal(pd)-F->o[0])+DSX*(creal(vd)-F->v[0]),ay=cimag(ad)+KSX*(cimag(pd)-F->o[1])+DSX*(cimag(vd)-F->v[1]),az=za+KSZ*(zd-F->o[2])+DSZ*(zv-F->v[2]);
    D am=hypot(ax,ay);if(am>150){ax*=150/am;ay*=150/am;}az=cl(az,-120,120);
    task(Jf[sw][0],0,18,ax-F->a[0],wSx);task(Jf[sw][1],0,18,ay-F->a[1],wSx);task(Jf[sw][2],0,18,az-F->a[2],wSz*(.4+.6*tau));
    // foot orientation: z axis up, yaw to psin
    D ez[3]={F->R[2],F->R[5],F->R[8]},up[3]={0,0,1},er[3];cr(ez,up,er);er[2]=wrap(psin-atan2(F->R[3],F->R[0]));
    for(int k=0;k<3;k++){D al=cl(400*er[k]-36*(F->w[k]-(k==2?rr:0)),-250,250);task(Jf[sw][3+k],0,18,al-F->al[k],(k==2?wSo*.3:wSo)*(.2+1.8*tau*tau));}
    dbg[23]=hypot(creal(pd)-F->o[0],cimag(pd)-F->o[1]);
  }
  for(int l=0;l<2;l++){int j=l*6+2;if(q[j]<.11){D row[18]={0};row[6+j]=1;task(row,0,18,400*(.13-q[j])-30*dq[j],mode==1&&l==sw?20:20);}}
  for(int l=0;l<2;l++){static const int jl[3]={0,4,5};const D lm[3]={.215,.45,.39};for(int i=0;i<3;i++){int j=l*6+jl[i];D sg=q[j]>0?1:-1,ov=fabs(q[j])+.03*sg*dq[j]-lm[i];
    if(ov>0&&mode==1){D row[18]={0};row[6+j]=1;D a=-sg*(400*(fabs(q[j])-lm[i]))-30*dq[j];task(row,0,18,cl(a,-200,200),WLIM*(i==0?.3:1));}}}
  D x[NX];int rc=qp(x);dbg[30]=rc;dbg[31]=qpit;
  if(rc<0||!isfinite(x[0])){dbg[32]+=1;for(int j=0;j<12;j++)out[j]=cl(-dq[j]*2/TL[j%6],-1,1);return 0;}
  D sat=0;
  for(int j=0;j<12;j++){D t=h[6+j];for(int k=0;k<18;k++)t+=M[6+j][k]*x[k];for(int k=0;k<3*nk;k++)t-=Jt[6+j][k]*x[18+k];
    D c=t/TL[j%6];if(j%6==2)c/=kf[j/6];if(fabs(t)>.98*lim[j])sat+=(1<<j);out[j]=cl(c,-1,1);}
  qi=(qi+1)%8;memcpy(qh[qi],x,18*8);
  // strength estimate
  D aze_=acomb[2];for(int k=0;k<18;k++)aze_+=Jcom[2][k]*x[k];
  vzi=(vzi+1)%16;{D rv=0;for(int i=0;i<1;i++)rv=vcom[2];vzb[vzi]=rv;aze[vzi]=aze_;}
  if(ADAPT>0&&mode==1&&ts>.05+14*DT&&q[st*6+2]>.35&&ttot>9){D ae=0;for(int k=4;k<14+4&&k<16;k++)ae+=aze[(vzi+16-k)%16];ae/=12;
    D aa=(vzb[vzi]-vzb[(vzi+16-12)%16])/(12*DT);D ra=cl((aa+G)/fmax(ae+G,3),.3,1.5);
    dbg[24]=ra;
    kf[st]=cl(kf[st]*(1+.03*ADAPT*(ra-1)),.36,1.1);
    D mn=fmin(kf[0],kf[1]),mx=fmax(kf[0],kf[1]);
    if(mx<.97&&mx-mn<.12&&stepn>4){mtrunk=fmin(mtrunk+.01*(1-mx)*10,MT+16);kf[0]*=1.0005;kf[1]*=1.0005;}
  }
  dbg[0]=ts;dbg[1]=st;dbg[2]=creal(e);dbg[3]=cimag(e);dbg[4]=V;dbg[5]=rr;dbg[6]=psi;dbg[7]=hypot(vcom[0],vcom[1]);dbg[8]=vcom[2];dbg[9]=zref;dbg[10]=ft[sw].o[2];dbg[11]=zsw;
  dbg[12]=atan2(ft[st].R[3],ft[st].R[0]);dbg[13]=sat;dbg[14]=len;dbg[15]=ox;dbg[16]=kf[0];dbg[17]=kf[1];dbg[18]=mtrunk;dbg[19]=prog;dbg[25]=T;dbg[26]=tb[0];dbg[27]=tb[1];dbg[28]=ft[st].o[2];dbg[29]=mode;
  dbg[33]=ft[st].R[2];dbg[34]=ft[st].R[5];dbg[35]=hypot(ft[st].v[0],ft[st].v[1]);dbg[36]=vavg;dbg[37]=com[2];
  return 0;}
void getM(D*o){memcpy(o,M,sizeof M);memcpy(o+324,h,sizeof h);memcpy(o+342,com,24);memcpy(o+345,ft[0].o,24);memcpy(o+348,ft[1].o,24);memcpy(o+351,Lw,24);o[354]=mtot;}

void modelonly(const D*in,D*o){if(mtrunk==0)mtrunk=MT;mtrunk=MT;model(in,in+3,in+6,in+9,in+12,in+24);getM(o);memcpy(o+355,Jf,sizeof Jf);memcpy(o+355+216,base.w,24);memcpy(o+574,ft[0].v,24);memcpy(o+577,ft[1].v,24);}
