#include <math.h>
#include <string.h>
#define NV 18
#define MAXN 42
#define MAXM 110
#define DT 0.002
static const double G0=9.81;
/* ---- parameters ---- */
enum {P_V,P_T,P_W,P_H,P_TMASS,P_TCZ,P_TCX,P_PRED,P_MU,P_COPF,P_COPB,P_COPL,P_PIV,P_SWH,P_LEAN,P_ACC,P_WYAW,P_PACE,P_PREDV,P_COPK,P_FZTW,P_RMAX,P_VMARG,P_CTW,P_WSW,P_WTR,P_KTR,P_DTR,P_WZ,P_TLF,P_PASS,P_DF,P_FCAP,P_N};
static double P[40]={2.2,0.31,0.20,0.80,41.6,0.20,0.0,0.006,0.5,0.062,0.065,0.035,0.025,0.10,0.0,1.25,1.0,81,0.0,2.0,0.0,0.7,0,0.05,4.0,20,160,24,200,0.9,0.28,15,2.5};
static const double TL[6]={120,190,240,240,95,60}; /* yaw roll pitch knee apitch aroll */
static const double QMIN[6]={-.436,-.489,-1.309,0.08,-.785,-.262},QMAX[6]={.436,.489,.96,2.007,.785,.262};
#define LT 0.48
#define LS 0.36
#define MT 6.1
#define MS 4.1
#define MF 1.6
typedef double M3[9];
static double clip(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void mm(const double*a,const double*b,double*c){double r[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)r[3*i+j]=a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];memcpy(c,r,72);}
static void mv(const double*a,double x,double y,double z,double*o){for(int i=0;i<3;i++)o[i]=a[3*i]*x+a[3*i+1]*y+a[3*i+2]*z;}
static void cr(const double*a,const double*b,double*o){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];o[0]=x;o[1]=y;o[2]=z;}
static void rot(int ax,double t,double*m){double c=cos(t),s=sin(t);memset(m,0,72);if(ax==0){m[0]=1;m[4]=c;m[5]=-s;m[7]=s;m[8]=c;}else if(ax==1){m[4]=1;m[0]=c;m[2]=s;m[6]=-s;m[8]=c;}else{m[8]=1;m[0]=c;m[1]=-s;m[3]=s;m[4]=c;}}
/* ---- kinematics & dynamics ---- */
typedef struct {double R[9],w[3],al[3],o[3],vo[3],ao[3];} Fr; /* frame with origin o */
static Fr trunk, th[2],sh[2],ft[2];
static double ax_[2][6][3], oj[2][6][3];
static double p0[3],Mx[NV][NV],hb[NV],mtot,com[3],vcom[3],azbias,Lw[3];
static double qd[NV];
static void ptkin(const Fr*f,const double*r,double*p,double*v,double*a){double t[3],u[3];cr(f->w,r,t);cr(f->w,t,u);double al[3];cr(f->al,r,al);for(int i=0;i<3;i++){p[i]=f->o[i]+r[i];v[i]=f->vo[i]+t[i];a[i]=f->ao[i]+al[i]+u[i];}}
/* Jacobian of point c on leg l up to joint k (k=0: trunk) */
static void jac(const double*c,int l,int k,double Jv[3][NV],double Jw[3][NV]){
  memset(Jv,0,sizeof(double)*3*NV);memset(Jw,0,sizeof(double)*3*NV);
  double r[3]={c[0]-p0[0],c[1]-p0[1],c[2]-p0[2]};
  for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;}
  Jv[0][4]=r[2];Jv[0][5]=-r[1];Jv[1][3]=-r[2];Jv[1][5]=r[0];Jv[2][3]=r[1];Jv[2][4]=-r[0];
  for(int j=0;j<k;j++){double d[3]={c[0]-oj[l][j][0],c[1]-oj[l][j][1],c[2]-oj[l][j][2]},t[3];cr(ax_[l][j],d,t);for(int i=0;i<3;i++){Jv[i][6+6*l+j]=t[i];Jw[i][6+6*l+j]=ax_[l][j][i];}}
}
static double bc[7][3],bvv[7][3],bm[7],bIw[7][3];
static int nb;
static void addbody(const Fr*f,double m,double cx,double cy,double cz,double Ix,double Iy,double Iz,int l,int k){
  double r[3],c[3],v[3],a[3],Jv[3][NV],Jw[3][NV],I[9],t[9],Rt[9];
  mv(f->R,cx,cy,cz,r);ptkin(f,r,c,v,a);jac(c,l,k,Jv,Jw);
  for(int i=0;i<3;i++)for(int j=0;j<3;j++){Rt[3*i+j]=f->R[3*j+i];}
  double D[9]={Ix,0,0,0,Iy,0,0,0,Iz};mm(f->R,D,t);mm(t,Rt,I);
  double Iw[3],n[3],Ial[3];mv(I,f->w[0],f->w[1],f->w[2],Iw);cr(f->w,Iw,n);mv(I,f->al[0],f->al[1],f->al[2],Ial);
  int idx[12],ni=6+k;for(int i=0;i<6;i++)idx[i]=i;for(int i=0;i<k;i++)idx[6+i]=6+6*l+i;
  double IJ[3][NV];for(int i=0;i<3;i++)for(int j=0;j<ni;j++){int J=idx[j];IJ[i][J]=I[3*i]*Jw[0][J]+I[3*i+1]*Jw[1][J]+I[3*i+2]*Jw[2][J];}
  for(int A=0;A<ni;A++){int i=idx[A];for(int B=0;B<ni;B++){int j=idx[B];double s=0;for(int q=0;q<3;q++)s+=m*Jv[q][i]*Jv[q][j]+Jw[q][i]*IJ[q][j];Mx[i][j]+=s;}
    for(int q=0;q<3;q++)hb[i]+=Jv[q][i]*m*(a[q]+(q==2?G0:0))+Jw[q][i]*(Ial[q]+n[q]);}
  for(int i=0;i<3;i++){com[i]+=m*c[i];vcom[i]+=m*v[i];bc[nb][i]=c[i];bvv[nb][i]=v[i];bIw[nb][i]=Iw[i];}
  azbias+=m*a[2];mtot+=m;bm[nb++]=m;
}
static double trunkm;
static void dynamics(const double*pos,const double*vel,const double*rpy,const double*gyro,const double*q,const double*dq){
  double Rx[9],Ry[9],Rz[9],t[9];
  rot(0,rpy[0],Rx);rot(1,rpy[1],Ry);rot(2,rpy[2],Rz);mm(Rz,Ry,t);mm(t,Rx,trunk.R);
  mv(trunk.R,gyro[0],gyro[1],gyro[2],trunk.w);
  for(int i=0;i<3;i++){trunk.al[i]=0;trunk.o[i]=p0[i]=pos[i];trunk.vo[i]=vel[i];trunk.ao[i]=0;qd[i]=vel[i];qd[3+i]=trunk.w[i];}
  for(int i=0;i<12;i++)qd[6+i]=dq[i];
  memset(Mx,0,sizeof Mx);memset(hb,0,sizeof hb);mtot=0;azbias=0;nb=0;memset(com,0,24);memset(vcom,0,24);
  double k=trunkm/41.6;
  addbody(&trunk,trunkm,P[P_TCX],0,P[P_TCZ],1.5*k,1.35*k,.69*k,0,0);
  for(int l=0;l<2;l++){
    double r[3],a[3];Fr f;mv(trunk.R,0,l==0?.105:-.105,-.05,r);f=trunk;ptkin(&trunk,r,f.o,f.vo,f.ao);
    static const int ax[6]={2,0,1,1,1,0};
    for(int j=0;j<6;j++){
      if(j==3||j==4){mv(f.R,0,0,j==3?-LT:-LS,r);Fr g=f;ptkin(&f,r,g.o,g.vo,g.ao);f=g;}
      for(int i=0;i<3;i++){a[i]=f.R[3*i+ax[j]];ax_[l][j][i]=a[i];oj[l][j][i]=f.o[i];}
      double d=dq[6*l+j],u[3]={a[0]*d,a[1]*d,a[2]*d},x[3];cr(f.w,u,x);
      for(int i=0;i<3;i++){f.al[i]+=x[i];f.w[i]+=u[i];}
      double Rj[9];rot(ax[j],q[6*l+j],Rj);mm(f.R,Rj,f.R);
      if(j==2){th[l]=f;addbody(&f,MT,0,0,-LT/2,.120,.120,.012,l,3);}
      if(j==3){sh[l]=f;addbody(&f,MS,0,0,-LS/2,.046,.046,.006,l,4);}
      if(j==5){ft[l]=f;addbody(&f,MF,.0235,0,-.035,.002,.0035,.0045,l,6);}
    }
  }
  for(int i=0;i<3;i++){com[i]/=mtot;vcom[i]/=mtot;} azbias/=mtot;
  for(int i=0;i<12;i++){Mx[6+i][6+i]+=.08;hb[6+i]+=1.8*dq[i];}
}
static void angmom(const double*p,double*L){L[0]=L[1]=L[2]=0;for(int b=0;b<nb;b++){double r[3]={bc[b][0]-p[0],bc[b][1]-p[1],bc[b][2]-p[2]},t[3];cr(r,bvv[b],t);for(int i=0;i<3;i++)L[i]+=bm[b]*t[i]+bIw[b][i];}}
/* ---- QP: min 1/2 x'Hx - g'x , C x >= d ---- */
static double H[MAXN][MAXN],gv[MAXN],C[MAXM][MAXN],dv[MAXM];static int N,Mc;
static void row(const double*a,double b,double w){int nz[MAXN],k=0;for(int i=0;i<N;i++)if(a[i]!=0)nz[k++]=i;for(int i=0;i<k;i++){double s=w*a[nz[i]];for(int j=0;j<k;j++)H[nz[i]][nz[j]]+=s*a[nz[j]];gv[nz[i]]+=s*b;}}
static int qpit;
static int solve(double*x){
  static double L[MAXN][MAXN],g[MAXM][MAXN];double y[MAXN];
  for(int i=0;i<N;i++)for(int j=0;j<=i;j++){double s=H[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=1e-14)s=1e-14;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}
  for(int i=0;i<N;i++){double s=gv[i];for(int k=0;k<i;k++)s-=L[i][k]*y[k];y[i]=s/L[i][i];}
  double nn[MAXM];
  for(int c=0;c<Mc;c++){double z=0;for(int i=0;i<N;i++){double s=C[c][i];for(int k=0;k<i;k++)s-=L[i][k]*g[c][k];g[c][i]=s/L[i][i];z+=g[c][i]*g[c][i];}nn[c]=sqrt(z)+1e-12;for(int i=0;i<N;i++)g[c][i]/=nn[c];}
  int A[MAXN+1],k=0,ban[MAXM];double u[MAXN+1];char in[MAXM];memset(in,0,sizeof in);memset(ban,0,sizeof ban);
  int it=0,bad=0;
  while(it<150){
    int p=-1;double worst=-1e-7;
    for(int c=0;c<Mc;c++)if(!in[c]&&!ban[c]){double s=-dv[c]/nn[c];for(int i=0;i<N;i++)s+=g[c][i]*y[i];if(s<worst){worst=s;p=c;}}
    if(p<0)break;
    double up=0;
    while(it<150){it++;
      double GG[MAXN][MAXN],r[MAXN],z[MAXN];
      for(int i=0;i<k;i++){for(int j=0;j<=i;j++){double s=0;for(int q=0;q<N;q++)s+=g[A[i]][q]*g[A[j]][q];GG[i][j]=s;}double s=0;for(int q=0;q<N;q++)s+=g[A[i]][q]*g[p][q];r[i]=s;}
      for(int i=0;i<k;i++)for(int j=0;j<=i;j++){double s=GG[i][j];for(int q=0;q<j;q++)s-=GG[i][q]*GG[j][q];if(i==j)GG[i][i]=sqrt(s>1e-12?s:1e-12);else GG[i][j]=s/GG[j][j];}
      for(int i=0;i<k;i++){double s=r[i];for(int q=0;q<i;q++)s-=GG[i][q]*r[q];r[i]=s/GG[i][i];}
      for(int i=k-1;i>=0;i--){double s=r[i];for(int q=i+1;q<k;q++)s-=GG[q][i]*r[q];r[i]=s/GG[i][i];}
      double zz=0,sp=-dv[p]/nn[p];
      for(int q=0;q<N;q++){z[q]=g[p][q];for(int i=0;i<k;i++)z[q]-=r[i]*g[A[i]][q];zz+=z[q]*z[q];sp+=g[p][q]*y[q];}
      double t1=1e300,t2=zz>1e-9?-sp/zz:1e300;int dr=-1;
      for(int i=0;i<k;i++)if(r[i]>1e-12&&u[i]/r[i]<t1){t1=u[i]/r[i];dr=i;}
      if(t1>1e299&&t2>1e299){ban[p]=1;bad++;break;}
      double t=t1<t2?t1:t2;
      if(t2<1e299)for(int q=0;q<N;q++)y[q]+=t*z[q];
      for(int i=0;i<k;i++)u[i]-=t*r[i];
      up+=t;
      if(t2<=t1){A[k]=p;u[k]=up;in[p]=1;k++;break;}
      in[A[dr]]=0;for(int i=dr;i<k-1;i++){A[i]=A[i+1];u[i]=u[i+1];}k--;
    }
    if(k>=N-1)break;
  }
  for(int i=N-1;i>=0;i--){double s=y[i];for(int q=i+1;q<N;q++)s-=L[q][i]*x[q];x[i]=s/L[i][i];}
  qpit=it;return bad;
}
/* ---- controller state ---- */
static int mode,st; /* mode 0 stand,1 walk */
static double tm,sst,Tst,psi,rr,V,offl,a0[2],tgt[2],lo[3],off,piv0[2],psi0,kf[2]={1,1},hist_vz[16],hist_ae[16],sg[16];static int nh;
static double prog,lastd,lgx=1e9,lgy,tilt[2],dw[24][2],intg[2];static int ndw,cntj,startst=0;static double zcap,Vs,dist_t,qdl[NV],bow;
static double lateh,tabs;static int nsteps;
double dbg[40];
void setp(int i,double v){P[i]=v;if(i==P_TMASS)trunkm=v;}
void reset(int full){mode=0;tm=0;sst=0;V=0.0;rr=0;ndw=0;cntj=0;nh=0;dist_t=0;psi=1e9;nsteps=0;memset(qdl,0,sizeof qdl);
  if(full){off=0;offl=0;kf[0]=kf[1]=1;tilt[0]=tilt[1]=0;prog=0;lgx=1e9;trunkm=P[P_TMASS];tabs=0;}}
static void a0calc(double Vv,double r,double psiX,int stance,double T,double w,double*o){
  double E=exp(w*T),c=cos(r*T),s=sin(r*T),d=Vv*T;
  /* (E I - R)^-1 (d,0) */ double a=E-c,b=s,det=a*a+b*b;double fx=a*d/det,fy=b*d/det;
  fy+=(stance==0?-1:1)*(P[P_W]+.12*fabs(r))/(E+1);
  o[0]=cos(psiX)*fx-sin(psiX)*fy;o[1]=sin(psiX)*fx+cos(psiX)*fy;
}
static void coprule(const double*e,double yaw,double wide,double*o){double c=cos(yaw),s=sin(yaw),k=P[P_COPK];double ex=k*(c*e[0]+s*e[1]),ey=k*(-s*e[0]+c*e[1]);
  ex=clip(ex,-P[P_COPB],P[P_COPF]);ey=clip(ey,-P[P_COPL]*wide,P[P_COPL]*wide);o[0]=c*ex-s*ey;o[1]=s*ex+c*ey;}
static int gauss(double*A,double*b,int n){for(int i=0;i<n;i++){int p=i;for(int r=i+1;r<n;r++)if(fabs(A[r*n+i])>fabs(A[p*n+i]))p=r;if(fabs(A[p*n+i])<1e-12)return 0;if(p!=i){for(int c=0;c<n;c++){double t=A[i*n+c];A[i*n+c]=A[p*n+c];A[p*n+c]=t;}double t=b[i];b[i]=b[p];b[p]=t;}
  for(int r=i+1;r<n;r++){double f=A[r*n+i]/A[i*n+i];if(f==0)continue;for(int c=i;c<n;c++)A[r*n+c]-=f*A[i*n+c];b[r]-=f*b[i];}}
  for(int i=n-1;i>=0;i--){for(int c=i+1;c<n;c++)b[i]-=A[i*n+c]*b[c];b[i]/=A[i*n+i];}return 1;}
/* in: pos3 vel3 rpy3 gyro3 q12 dq12 (internal order) contact2 goal2 ; out: 12 torque cmds internal order */
void step(const double*in,double*out){
  double pos[3],vel[3],rpy[3],gy[3],q[12],dq[12];const double*ct=in+36,*goal=in+38;
  memcpy(pos,in,24);memcpy(vel,in+3,24);memcpy(rpy,in+6,24);memcpy(gy,in+9,24);memcpy(q,in+12,96);memcpy(dq,in+24,96);
  tm+=DT;tabs+=DT;
  /* tilt jump detection */
  double rl=rpy[0]-tilt[0],pt=rpy[1]-tilt[1];
  double rd=gy[0]+(gy[1]*sin(rl)+gy[2]*cos(rl))*tan(pt),pd=gy[1]*cos(rl)-gy[2]*sin(rl);
  if(ndw==0){intg[0]=rl;intg[1]=pt;}else{intg[0]+=rd*DT;intg[1]+=pd*DT;}
  if(ndw>=24)memmove(dw,dw+1,sizeof(double)*46),ndw=23;
  dw[ndw][0]=rl-intg[0];dw[ndw][1]=pt-intg[1];ndw++;
  if(ndw==24){double d[2];int big=0;for(int k=0;k<2;k++){double a=0,b=0;for(int i=0;i<8;i++){a+=dw[i][k]/8;b+=dw[16+i][k]/8;}d[k]=b-a;if(fabs(d[k])>.02)big=1;}
    if(big)cntj++;else cntj=0;
    if(cntj>=9){tilt[0]+=d[0];tilt[1]+=d[1];cntj=0;ndw=0;}}
  rl=rpy[0]-tilt[0];pt=rpy[1]-tilt[1];
  /* pending jump: use the integral */
  if(ndw>=20&&fabs(dw[ndw-1][0]-dw[0][0])+fabs(dw[ndw-1][1]-dw[0][1])>.025){rl=intg[0]+dw[0][0];pt=intg[1]+dw[0][1];}
  rpy[0]=rl;rpy[1]=pt;
  double pr=P[P_PRED];
  for(int i=0;i<3;i++)pos[i]+=vel[i]*pr;for(int i=0;i<12;i++)q[i]+=dq[i]*pr;rpy[0]+=rd*pr;rpy[1]+=pd*pr;rpy[2]+=gy[2]*pr;
  if(P[P_PREDV]>0)for(int i=0;i<12;i++)dq[i]+=clip(qdl[6+i],-150,150)*P[P_PREDV];
  dynamics(pos,vel,rpy,gy,q,dq);
  if(psi>1e8){psi=rpy[2];}
  /* progress */
  double gx=goal[0]-pos[0],gyy=goal[1]-pos[1],dist=hypot(gx,gyy);
  if(goal[0]!=lgx||goal[1]!=lgy){lastd=dist;lgx=goal[0];lgy=goal[1];}
  prog+=lastd-dist;lastd=dist;
  /* pace & heading */
  double be=wrap(atan2(gyy,gx)-psi),spd=hypot(vcom[0],vcom[1]);
  double rm=fmin(P[P_RMAX],1.1/fmax(spd,.5));
  double cxe=0;
  double Vd=P[P_V]*clip(1.15-.6*fabs(be),.45,1);
  if(fabs(be)>.6){double Rr=fmax(.75,(dist*dist-.75*.75)/(2*fmax(dist*fabs(sin(be))-.75*0+.75,.1)));Vd=fmin(Vd,fmax(.5,Rr*rm*1.1));}
  if(tabs>10&&P[P_PACE]>0){double need=(P[P_PACE]-prog)/fmax(40-tabs,.5);Vd=fmin(Vd,fmax(1.2,need*1.1+.1));}
  if(dist_t>0){dist_t-=DT;Vd*=.85;rm*=.6;}
  if(kf[0]<.75||kf[1]<.75)Vd=fmin(Vd,P[P_V]*.95);
  double rdes=clip(2.5*be,-rm,rm);
  if(mode==1){rr+=clip(rdes-rr,-2*DT,2*DT);psi=wrap(psi+rr*DT);double ey=wrap(psi-rpy[2]);if(fabs(ey)>.9)psi=wrap(rpy[2]+(ey>0?.9:-.9));V+=clip(Vd-V,-2.0*DT,P[P_ACC]*DT);}
  else rr=0;
  /* balance */
  double *an[2]={ft[0].o,ft[1].o};
  double yawf[2];for(int l=0;l<2;l++)yawf[l]=atan2(ft[l].R[3],ft[l].R[0]);
  if(mode==1){ /* touchdown? */
    int sw=1-st;double ph=sst/Tst;double dd=hypot(an[sw][0]-tgt[0],an[sw][1]-tgt[1]);
    static int gc=0;double lz=9;for(int i=0;i<4;i++){double r[3];mv(ft[sw].R,i&1?.1:-.053,i&2?.055:-.055,-.06,r);double z=r[2]+an[sw][2];if(z<lz)lz=z;}
    if(sst<.05)gc=0;if(lz<dbg[6]+.004)gc++;else if(gc>0)gc--;
    if((ct[sw]>.5&&(ph>.85||(ph>.6&&dd<.22&&an[sw][2]<.09)))||(ph>.85&&gc>=5)||sst>Tst+.15){gc=0;
      lateh=sst;
      /* learn forward offset */
      st=sw;sst=0;nsteps++;memcpy(lo,an[1-st],24);nh=0;tgt[0]=1e9;
      cxe=1;
    }
  }
  double hc,zg,sole[3];
  {static double zf=0;if(tabs<.004)zf=0;double lz=9;for(int l=0;l<2;l++){if(mode==1&&l!=st)continue;for(int i=0;i<4;i++){double r[3];mv(ft[l].R,i&1?.1:-.053,i&2?.055:-.055,-.06,r);double z=r[2]+an[l][2];if(z<lz)lz=z;}}
   if(mode==0||sst>.04)zf+=.01*(clip(lz,-.02,.02)-zf);zg=zf;}
  if(mode==0){sole[0]=.5*(an[0][0]+an[1][0]);sole[1]=.5*(an[0][1]+an[1][1]);sole[2]=zg;}
  else{sole[0]=an[st][0];sole[1]=an[st][1];sole[2]=zg;}
  hc=com[2]-zg;double hh=clip(hc,.6,.95),w=sqrt(G0/hh);
  angmom(sole,Lw);double ve[2]={Lw[1]/(mtot*hh),-Lw[0]/(mtot*hh)};
  double xi[2]={com[0]+ve[0]/w,com[1]+ve[1]/w},cop[2],e[2]={0,0};
  double cf=cos(psi),sf=sin(psi);
  double pivs[2][2];for(int l=0;l<2;l++){pivs[l][0]=an[l][0]+P[P_PIV]*cos(yawf[l]);pivs[l][1]=an[l][1]+P[P_PIV]*sin(yawf[l]);}
  double Hr=P[P_H];
  if(kf[0]<.75||kf[1]<.75)Hr+=.02;
  if(mode==0){
    double a=clip((tm-.05)/.4,0,1);a=a*a*(3-2*a);
    st=startst;double mid[2]={.5*(pivs[0][0]+pivs[1][0]),.5*(pivs[0][1]+pivs[1][1])},end[2],aa[2];
    a0calc(.3,0,psi,st,P[P_T]*P[P_TLF],w,aa);end[0]=pivs[st][0]+aa[0];end[1]=pivs[st][1]+aa[1]*.85;
    double rf[2];for(int i=0;i<2;i++){rf[i]=mid[i]+(end[i]-mid[i])*a;e[i]=xi[i]-rf[i];cop[i]=rf[i]+2.5*e[i];}
    Hr=.93+(P[P_H]-.93)*clip(tm/.55,0,1);
    double lat=-sf*e[0]+cf*e[1],fw=cf*e[0]+sf*e[1];
    if(tm>.55&&((fabs(lat)<.015&&fabs(fw)<.04)||tm>1.1)){mode=1;sst=0;V=.5;memcpy(lo,an[1-st],24);tgt[0]=1e9;cxe=2;}
  }
  double sgn=(1-st)==0?1:-1; /* swing side: left + */
  double tvel[2]={0,0};
  double ph=0;
  if(mode==1){
    if(cxe>0){Tst=P[P_T];psi0=psi;a0calc(V,rr,psi,st,Tst*P[P_TLF],w,a0);}
    if(cxe==1&&nsteps>5){double pe=cf*(xi[0]-pivs[st][0]-a0[0])+sf*(xi[1]-pivs[st][1]-a0[1])-0.0,k=(exp(w*Tst*P[P_TLF])-1)/(Tst*P[P_TLF]);
      double de=pe>.05?pe-.05:pe<-.05?pe+.05:0;if(de!=0){V=clip(V+clip(.6*de*k,-.7,.35),.5,P[P_V]+.35);a0calc(V,rr,psi,st,Tst*P[P_TLF],w,a0);}}
    double g=exp(w*sst);double rf[2]={pivs[st][0]+a0[0]*g,pivs[st][1]+a0[1]*g};
    e[0]=xi[0]-rf[0];e[1]=xi[1]-rf[1];
    double fe=cf*e[0]+sf*e[1];
    if(cxe==1&&nsteps>2)off=clip(off+.2*clip(fe,-.1,.1),-.12,.12),offl=clip(offl+.12*clip(-sf*e[0]+cf*e[1],-.1,.1),-.08,.08);
    if(hypot(e[0],e[1])>.17&&nsteps>3)dist_t=1.0;
    double cs[2];double sv=P[P_COPF];if(kf[st]<.75)P[P_COPF]=.05;coprule(e,yawf[st],1,cs);
    cop[0]=pivs[st][0]+cs[0];cop[1]=pivs[st][1]+cs[1];
    double rem=fmax(Tst*P[P_TLF]-sst,0);double ee[2]={e[0],e[1]};int ns=12;double hs=rem/ns;
    for(int i=0;i<ns;i++){double c2[2];coprule(ee,yawf[st],1,c2);for(int j=0;j<2;j++)ee[j]+=(ee[j]-c2[j])*w*hs;}
    P[P_COPF]=sv;
    g=exp(w*(sst+rem));double ptd=psi+rr*rem,an_[2];a0calc(V,rr,ptd,1-st,P[P_T]*P[P_TLF],w,an_);
    double c=cos(ptd),s=sin(ptd);double tx=pivs[st][0]+a0[0]*g+ee[0]-an_[0]+(off-P[P_PIV])*c-offl*s-an[st][0],ty=pivs[st][1]+a0[1]*g+ee[1]-an_[1]+(off-P[P_PIV])*s+offl*c-an[st][1];
    double fx=c*tx+s*ty,fy=-s*tx+c*ty;fx=clip(fx,-.45,.82);fy=sgn*clip(sgn*fy,fx>.25?.07:.13,.50);
    double Tw=P[P_T];if(fx>.70)Tw*=clip(.70/fx,.8,1);if(fabs(fy)>.40)Tw*=clip(.40/fabs(fy),.85,1);if(sst<.7*Tst)Tst+=clip(Tw-Tst,-.002,.002);
    if(fx>.62)Hr-=clip((fx-.62)*.4,0,.05);
    double nx=an[st][0]+c*fx-s*fy,ny=an[st][1]+s*fx+c*fy;
    if(tgt[0]>1e8){tgt[0]=nx;tgt[1]=ny;}else{tgt[0]+=(nx-tgt[0])/8;tgt[1]+=(ny-tgt[1])/8;}
    ph=sst/Tst;sst+=DT;
  }
  dbg[0]=mode?st:-1;dbg[1]=sst;dbg[2]=cf*e[0]+sf*e[1];dbg[3]=-sf*e[0]+cf*e[1];dbg[4]=cf*ve[0]+sf*ve[1];dbg[5]=pos[2]-zg;dbg[6]=zg;dbg[7]=V;dbg[8]=psi-rpy[2];dbg[9]=off;dbg[10]=kf[0];dbg[11]=kf[1];dbg[12]=trunkm;dbg[13]=rpy[0];dbg[14]=rpy[1];dbg[15]=lateh;
  /* ---------- QP ---------- */
  int nc=mode==0?8:4;N=NV+3*nc;Mc=0;memset(H,0,sizeof H);memset(gv,0,sizeof gv);memset(C,0,sizeof C);
  const double FS=100;
  double Jf[2][3][NV],Jfw[2][3][NV],cp[8][3],Jc[8][3][NV],tmp[3][NV];int cl[8];
  for(int l=0;l<2;l++)jac(an[l],l,6,Jf[l],Jfw[l]);
  {int k=0;for(int l=0;l<2;l++){if(mode==1&&l!=st)continue;for(int i=0;i<4;i++){double r[3];mv(ft[l].R,i&1?.097:-.050,i&2?.052:-.052,-.06,r);for(int j=0;j<3;j++)cp[k][j]=an[l][j]+r[j];jac(cp[k],l,6,Jc[k],tmp);cl[k]=l;k++;}}}
  double a[MAXN];
  for(int i=0;i<N;i++)H[i][i]+=i<NV?1e-4:1e-3;
  for(int i=0;i<6;i++){double sc=i<3?1/mtot:1/8.;for(int j=0;j<NV;j++)a[j]=Mx[i][j]*sc;for(int k=0;k<nc;k++)for(int j=0;j<3;j++)a[NV+3*k+j]=-Jc[k][j][i]*FS*sc;row(a,-hb[i]*sc,3e4);}
  for(int l=0;l<2;l++){if(mode==1&&l!=st)continue;
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,Jf[l][i],sizeof(double)*NV);row(a,-ft[l].ao[i]-P[P_DF]*ft[l].vo[i],300);
      memcpy(a,Jfw[l][i],sizeof(double)*NV);row(a,-ft[l].al[i]+(i==2?clip(-P[P_DF]*ft[l].w[i],-40,40):-P[P_DF]*ft[l].w[i]),i==2?40:20);}}
  double zr=Hr-(pos[2]-zg);double vzr=clip(6.8*zr,-.5,.30),azd=clip(22*(vzr-vcom[2]),-8,10);
  memset(a,0,sizeof a);for(int j=0;j<NV;j++)a[j]=Mx[2][j]/mtot;for(int j=6;j<NV;j++)a[j]=Mx[2][j]/mtot;row(a,azd-azbias,P[P_WZ]);
  for(int d=0;d<2;d++){memset(a,0,sizeof a);for(int k=0;k<nc;k++)a[NV+3*k+2]=(cp[k][d]-cop[d])*FS/mtot*w*w/G0*G0;row(a,0,30/ (1.0));}
  {double Rd[9],t1[9],t2[9],Rt[9],S[9];rot(2,psi,t1);rot(1,P[P_LEAN],t2);mm(t1,t2,Rd);for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[3*i+j]=trunk.R[3*j+i];mm(Rd,Rt,S);
    double er[3]={.5*(S[7]-S[5]),.5*(S[2]-S[6]),.5*(S[3]-S[1])};double ws[3]={0,0,rr};
    for(int i=0;i<3;i++){memset(a,0,sizeof a);a[3+i]=1;double kp=i<2?P[P_KTR]:100,kd=i<2?P[P_DTR]:18;row(a,kp*er[i]+kd*(ws[i]-trunk.w[i]),i==0?20:i==1?P[P_WTR]:P[P_WYAW]);}}
  if(mode==1){int sw=1-st;double f=clip(ph,0,1),T=Tst;
    double sg0=.5*(1-cos(M_PI*f)),sg1=f<1?.5*M_PI/T*sin(M_PI*f):0,sg2=f<1?.5*M_PI*M_PI/T/T*cos(M_PI*f):0;
    double dx=tgt[0]-lo[0],dy=tgt[1]-lo[1];
    /* bow */
    double c=cos(psi),s=sin(psi);double la=sgn*(-s*(lo[0]-an[st][0])+c*(lo[1]-an[st][1])),lb=sgn*(-s*(tgt[0]-an[st][0])+c*(tgt[1]-an[st][1]));
    double bo=sgn*clip(P[P_PASS]-.5*(la+lb),0,.16);
    double B=sin(M_PI*f),b0=bo*B*B,b1=f<1?bo*M_PI/T*sin(2*M_PI*f):0,b2=f<1?bo*2*M_PI*M_PI/T/T*cos(2*M_PI*f):0;
    double rx[3],rv[3],ra[3];
    rx[0]=lo[0]+dx*sg0-s*b0;rx[1]=lo[1]+dy*sg0+c*b0;rv[0]=dx*sg1-s*b1;rv[1]=dy*sg1+c*b1;ra[0]=dx*sg2-s*b2;ra[1]=dy*sg2+c*b2;
    double Hs=P[P_SWH],z1=zg+.052,g=f*(1-f);
    rx[2]=lo[2]+(z1-lo[2])*sg0+16*Hs*g*g;rv[2]=(z1-lo[2])*sg1+32*Hs*g*(1-2*f)/T;ra[2]=(z1-lo[2])*sg2+32*Hs*((1-2*f)*(1-2*f)-2*g)/T/T;
    if(ph>=1){rx[2]-=.8*(sst-T);rv[2]=-.8;ra[2]=0;}
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,Jf[sw][i],sizeof(double)*NV);double kp=i<2?500:600,kd=i<2?40:45;
      double des=ra[i]+kp*(rx[i]-an[sw][i])+kd*(rv[i]-ft[sw].vo[i]);row(a,des-ft[sw].ao[i],i<2?P[P_WSW]:15);}
    dbg[16]=rx[0]-an[sw][0];dbg[17]=rx[1]-an[sw][1];dbg[18]=rx[2]-an[sw][2];
    double Rd[9],Rt[9],S[9];rot(2,psi+rr*fmax(T-sst,0),Rd);for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[3*i+j]=ft[sw].R[3*j+i];mm(Rd,Rt,S);
    double er[3]={.5*(S[7]-S[5]),.5*(S[2]-S[6]),.5*(S[3]-S[1])};
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,Jfw[sw][i],sizeof(double)*NV);row(a,500*er[i]+40*((i==2?rr:0)-ft[sw].w[i])-ft[sw].al[i],i<2?.5:.2);}
  }
  /* inequalities */
  for(int i=0;i<12;i++){int l=i/6,j=i%6;double lim=TL[j]*.98*(j==3?fmin(kf[l],1):1);double*c=C[Mc];
    for(int k=0;k<NV;k++)c[k]=Mx[6+i][k];for(int k=0;k<nc;k++)if(cl[k]==l)for(int d=0;d<3;d++)c[NV+3*k+d]=-Jc[k][d][6+i]*FS;
    dv[Mc]=-lim-hb[6+i];for(int k=0;k<N;k++)C[Mc+1][k]=-c[k];dv[Mc+1]=-lim+hb[6+i];Mc+=2;}
  for(int k=0;k<nc;k++){double mu=P[P_MU];C[Mc][NV+3*k+2]=1;dv[Mc++]=0;for(int d=0;d<2;d++)for(int s=-1;s<=1;s+=2){C[Mc][NV+3*k+2]=mu;C[Mc][NV+3*k+d]=s;dv[Mc++]=0;}}
  if(mode==1)for(int s=-1;s<=1;s+=2){for(int k=0;k<nc;k++){double rx=cp[k][0]-(an[st][0]+.0235*cos(yawf[st])),ry=cp[k][1]-(an[st][1]+.0235*sin(yawf[st]));C[Mc][NV+3*k]=-s*ry;C[Mc][NV+3*k+1]=s*rx;C[Mc][NV+3*k+2]=P[P_CTW];}dv[Mc++]=0;}
  for(int k=0;k<nc;k++)C[Mc][NV+3*k+2]=-1;dv[Mc++]=-mtot*(G0+fmax(azd,0)+P[P_FCAP])/FS;
  for(int l=0;l<2;l++)for(int j=0;j<6;j++){int i=6*l+j;double m=.25;
    double vlo=400*(QMIN[j]+(j==3?0:.03)-q[i])-40*dq[i],vhi=400*(QMAX[j]-.03-q[i])-40*dq[i];
    if(q[i]<QMIN[j]+m||dq[i]<-5){C[Mc][6+i]=1;dv[Mc++]=clip(vlo,-1e4,300);}
    if(q[i]>QMAX[j]-m||dq[i]>5){C[Mc][6+i]=-1;dv[Mc++]=-clip(vhi,-300,1e4);}}
  double x[MAXN];int bad=solve(x);dbg[19]=qpit;dbg[20]=bad;
  double tau[12];int satm=0;
  for(int i=0;i<12;i++){double s=hb[6+i];for(int k=0;k<NV;k++)s+=Mx[6+i][k]*x[k];for(int k=0;k<nc;k++)for(int d=0;d<3;d++)s-=Jc[k][d][6+i]*FS*x[NV+3*k+d];tau[i]=s;int l=i/6,j=i%6;double u=s/TL[j];if(j==3)u/=kf[l];if(fabs(u)>.97)satm|=1<<i;out[i]=isfinite(u)?clip(u,-1,1):0;}
  memcpy(qdl,x,sizeof qdl);dbg[21]=satm;
  double ftot=0,cx=0,cy=0;for(int k=0;k<nc;k++){double f=x[NV+3*k+2];ftot+=f;cx+=f*cp[k][0];cy+=f*cp[k][1];}
  dbg[22]=ftot*FS;{double l0=cx/fmax(ftot,.01)-an[st][0],l1=cy/fmax(ftot,.01)-an[st][1];dbg[23]=cf*l0+sf*l1;dbg[24]=-sf*l0+cf*l1;}
  dbg[25]=wrap(yawf[st]-psi);dbg[26]=ft[st].w[2];dbg[27]=hypot(ft[st].vo[0],ft[st].vo[1]);dbg[28]=vcom[2];dbg[33]=offl;dbg[31]=q[6*st+3];dbg[32]=tau[6*st+3];
  {static double Ix,Iy,Ip,ps[2];if(cxe>0){Ix=Iy=0;Ip=0;}else if(mode==1){
     /* moment about (moving) sole point: dL = m g x - Fz cop - m v_p x v_com terms */
     Iy+=DT*(mtot*G0*(com[0]-sole[0])-ftot*FS*(cx/fmax(ftot,.01)-an[st][0]) );
     Ix+=DT*(-mtot*G0*(com[1]-sole[1])+ftot*FS*(cy/fmax(ftot,.01)-an[st][1]));Ip+=DT*G0*mtot;}
   static double I3,I4;I3+=x[3]*DT;I4+=x[4]*DT;(void)ps;}
   {int sw=1-(mode?st:0);double lowz=9;for(int i=0;i<4;i++){double r[3];mv(ft[sw].R,i&1?.1:-.053,i&2?.055:-.055,-.06,r);double z=r[2]+an[sw][2]-zg;if(z<lowz)lowz=z;}
   dbg[34]=lowz;dbg[35]=q[6*sw+4];dbg[36]=q[6*sw+3];dbg[37]=asin(clip(-ft[sw].R[6],-1,1));dbg[38]=q[6*sw+2];
   {double dn=1e9;double A0=th[0].o[0];(void)A0;/* shin-shin horizontal gap at swing ankle/knee heights */
     for(int k=0;k<=10;k++){double pa[3];for(int i=0;i<3;i++)pa[i]=sh[sw].o[i]+(an[sw][i]-sh[sw].o[i])*k/10.;for(int j=0;j<=10;j++){double d2=0;for(int i=0;i<3;i++){double b=sh[1-sw].o[i]+(an[1-sw][i]-sh[1-sw].o[i])*j/10.;d2+=(pa[i]-b)*(pa[i]-b);}if(d2<dn)dn=d2;}}dbg[39]=sqrt(dn);}}
  /* weak knee */
  dbg[29]=dbg[30]=0;
  if(mode==1){double az=azbias;for(int j=0;j<NV;j++)az+=Mx[2][j]/mtot*x[j];
    double A[24*24],b[24];memset(A,0,sizeof A);memset(b,0,sizeof b);int ki=6+6*st+3;
    for(int i=0;i<NV;i++)for(int j=0;j<NV;j++)A[i*24+j]=Mx[i][j];for(int c=0;c<3;c++)for(int j=0;j<NV;j++){A[(18+c)*24+j]=Jf[st][c][j];A[j*24+18+c]=-Jf[st][c][j];A[(21+c)*24+j]=Jfw[st][c][j];A[j*24+21+c]=-Jfw[st][c][j];}
    b[ki]=1;double gk=0;if(gauss(A,b,24))for(int j=0;j<NV;j++)gk+=Mx[2][j]/mtot*b[j];
    if(nh==16){memmove(hist_vz,hist_vz+1,120);memmove(hist_ae,hist_ae+1,120);memmove(sg,sg+1,120);nh=15;}
    hist_vz[nh]=vcom[2];hist_ae[nh]=az;sg[nh]=gk*tau[6*st+3];nh++;
    if(nh==16&&sst>.05+.03&&q[6*st+3]>.35){double am=(hist_vz[15]-hist_vz[1])/(14*DT),ae=0,gg=0;for(int i=0;i<12;i++){ae+=hist_ae[i]/12;gg+=sg[i]/12;}
      dbg[29]=am-ae;dbg[30]=gg;
      if(gg>4){double r=1+(am-ae)/gg;double fi=clip(kf[st]*r,.3,1.15);kf[st]+=.03*(fi-kf[st]);kf[st]=clip(kf[st],.36,1.0);}}
  }
}
