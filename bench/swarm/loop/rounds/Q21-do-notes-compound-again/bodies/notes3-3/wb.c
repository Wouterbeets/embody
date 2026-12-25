#include <math.h>
#include <string.h>
#include <complex.h>
#define NB 7
#define NV 18
#define MX 42
#define MC 120
typedef double V3[3]; typedef double M3[3][3]; typedef double complex cd;
#undef I
static const cd I=_Complex_I;

#define DT 0.002
#define G 9.81
double P[64];
/* params */
enum {pV,pT,pW,pH,pPIV,pBUMP,pKC,pTOE,pACC,pTRIM,pLEAN,pWCOP,pWTR,pWYAW,pWSH,pWZ,pMU,pBOWSEP,pRMAX,pCLIMB,pRATIO,pTSTR,pWSR,pSHOVE,pPACE,pHEEL,pVWEAK,pTR,pWLAT,pPIVW,pHWEAK,pANKC,pLATM,pVDIST};
static const double LIM0[12]={90,140,180,180,110,80,90,140,180,180,110,80};
static double clampd(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void cross(const double*a,const double*b,double*c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(M3 R,const double*v,double*o){double a[3];for(int i=0;i<3;i++)a[i]=R[i][0]*v[0]+R[i][1]*v[1]+R[i][2]*v[2];memcpy(o,a,24);}
static void rot(M3 R,int ax,double q,M3 O){ /* O=R*Rot(ax,q) */
  double c=cos(q),s=sin(q);int a=(ax+1)%3,b=(ax+2)%3;M3 T;
  for(int i=0;i<3;i++){T[i][ax]=R[i][ax];T[i][a]=c*R[i][a]+s*R[i][b];T[i][b]=-s*R[i][a]+c*R[i][b];}
  memcpy(O,T,sizeof(M3));}
/* model results */
static double m[NB]={31,4.5,3,1.2,4.5,3,1.2};
static double Jv[NB][3][NV],Jw[NB][3][NV],av[NB][3],aw[NB][3],pc[NB][3],vc[NB][3],wb_[NB][3];
static double M[NV][NV],h[NV],com[3],vcom[3],mt,Lang[3];
static V3 ank[2],vank[2],wft[2];static M3 Rf[2];
static double Ja[2][6][NV],ba[2][6];static double cor[2][4][3];
static const double CX[4]={.145,.145,-.075,-.075},CY[4]={.05,-.05,.05,-.05};
static const int AX[6]={2,0,1,1,1,0};
static void model(const double*p,const double*v,const double*rpy,const double*wbody,const double*q,const double*dq,double trunkm){
  static const M3 I3={{1,0,0},{0,1,0},{0,0,1}};
  static double In[NB][3]={{1.1,1.0,.35},{.065,.065,.006},{.042,.042,.003},{.0015,.0055,.0065},{.065,.065,.006},{.042,.042,.003},{.0015,.0055,.0065}};
  m[0]=trunkm;M3 R0,RB[NB];memcpy(R0,I3,sizeof R0);rot(R0,2,rpy[2],R0);rot(R0,1,rpy[1],R0);rot(R0,0,rpy[0],R0);
  double w0[3];mv(R0,wbody,w0);
  memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);memset(Ja,0,sizeof Ja);
  for(int b=0;b<NB;b++)for(int i=0;i<3;i++){Jv[b][i][i]=1;Jw[b][i][3+i]=1;}
  memcpy(RB[0],R0,sizeof(M3));double r[3],loc[3]={0,0,.20},t1[3],t2[3];mv(R0,loc,r);
  for(int i=0;i<3;i++){pc[0][i]=p[i]+r[i];wb_[0][i]=w0[i];aw[0][i]=0;}
  cross(w0,r,t1);for(int i=0;i<3;i++)vc[0][i]=v[i]+t1[i];cross(w0,t1,av[0]);
  for(int L=0;L<2;L++){
    double o[3],vo[3],ao[3],w[3],al[3]={0,0,0};M3 R;memcpy(R,R0,sizeof R);memcpy(w,w0,24);
    double hl[3]={0,L?-.105:.105,-.06};mv(R0,hl,r);cross(w0,r,t1);cross(w0,t1,t2);
    for(int i=0;i<3;i++){o[i]=p[i]+r[i];vo[i]=v[i]+t1[i];ao[i]=t2[i];}
    double axs[6][3],org[6][3];
    for(int j=0;j<6;j++){
      int id=L*6+j;double a[3]={R[0][AX[j]],R[1][AX[j]],R[2][AX[j]]};
      memcpy(axs[j],a,24);memcpy(org[j],o,24);
      double ad[3]={a[0]*dq[id],a[1]*dq[id],a[2]*dq[id]};cross(w,ad,t1);
      for(int i=0;i<3;i++){al[i]+=t1[i];w[i]+=ad[i];}
      rot(R,AX[j],q[id],R);
      int bd=j==2?1:j==3?2:j==5?3:0;
      if(bd){int b=L*3+bd;double lc[3]={bd==3?.035:0,0,bd==3?-.035:-.2};
        mv(R,lc,r);cross(w,r,t1);cross(w,t1,t2);double t3[3];cross(al,r,t3);
        for(int i=0;i<3;i++){pc[b][i]=o[i]+r[i];vc[b][i]=vo[i]+t1[i];av[b][i]=ao[i]+t2[i]+t3[i];aw[b][i]=al[i];wb_[b][i]=w[i];}
        memcpy(RB[b],R,sizeof R);
        for(int k=0;k<=j;k++){double d[3],c[3];for(int i=0;i<3;i++)d[i]=pc[b][i]-org[k][i];cross(axs[k],d,c);
          for(int i=0;i<3;i++){Jv[b][i][6+L*6+k]=c[i];Jw[b][i][6+L*6+k]=axs[k][i];}}
        if(bd<3){double l2[3]={0,0,-.4};mv(R,l2,r);cross(w,r,t1);cross(w,t1,t2);cross(al,r,t3);
          for(int i=0;i<3;i++){o[i]+=r[i];vo[i]+=t1[i];ao[i]+=t2[i]+t3[i];}}
      }}
    memcpy(ank[L],o,24);memcpy(vank[L],vo,24);memcpy(wft[L],w,24);memcpy(Rf[L],R,sizeof R);
    for(int i=0;i<3;i++){Ja[L][i][i]=1;Ja[L][3+i][3+i]=1;ba[L][i]=ao[i];ba[L][3+i]=al[i];}
    double d[3];for(int i=0;i<3;i++)d[i]=o[i]-p[i];
    for(int k=0;k<3;k++){double e[3]={k==0,k==1,k==2},c[3];cross(e,d,c);for(int i=0;i<3;i++)Ja[L][i][3+k]=c[i];}
    for(int k=0;k<6;k++){double dd[3],c[3];for(int i=0;i<3;i++)dd[i]=o[i]-org[k][i];cross(axs[k],dd,c);
      for(int i=0;i<3;i++){Ja[L][i][6+L*6+k]=c[i];Ja[L][3+i][6+L*6+k]=axs[k][i];}}
    for(int k=0;k<4;k++){double lc[3]={CX[k],CY[k],-.06};mv(R,lc,cor[L][k]);}
  }
  for(int b=0;b<NB;b++)for(int k=0;k<3;k++){double e[3]={k==0,k==1,k==2},d[3],c[3];for(int i=0;i<3;i++)d[i]=pc[b][i]-p[i];cross(e,d,c);for(int i=0;i<3;i++)Jv[b][i][3+k]=c[i];}
  memset(M,0,sizeof M);memset(h,0,sizeof h);mt=0;memset(com,0,24);memset(vcom,0,24);
  for(int b=0;b<NB;b++){
    M3 I;for(int i=0;i<3;i++)for(int j=0;j<3;j++){I[i][j]=0;for(int k=0;k<3;k++)I[i][j]+=RB[b][i][k]*In[b][k]*RB[b][j][k];}
    double Iw[3],g[3],Ia[3];mv(I,wb_[b],Iw);cross(wb_[b],Iw,g);mv(I,aw[b],Ia);
    double IJ[3][NV];for(int i=0;i<3;i++)for(int c=0;c<NV;c++)IJ[i][c]=I[i][0]*Jw[b][0][c]+I[i][1]*Jw[b][1][c]+I[i][2]*Jw[b][2][c];
    for(int a=0;a<NV;a++){for(int c=0;c<=a;c++){double s=0;for(int i=0;i<3;i++)s+=m[b]*Jv[b][i][a]*Jv[b][i][c]+Jw[b][i][a]*IJ[i][c];M[a][c]+=s;}
      for(int i=0;i<3;i++)h[a]+=m[b]*Jv[b][i][a]*(av[b][i]+(i==2?G:0))+Jw[b][i][a]*(g[i]+Ia[i]);}
    mt+=m[b];for(int i=0;i<3;i++){com[i]+=m[b]*pc[b][i];vcom[i]+=m[b]*vc[b][i];}
  }
  for(int i=0;i<3;i++){com[i]/=mt;vcom[i]/=mt;}
  for(int a=0;a<NV;a++){for(int c=0;c<a;c++)M[c][a]=M[a][c];if(a>=6)M[a][a]+=.08;}
  /* store per body angular momentum about com-free: computed on demand */
  memset(Lang,0,24);
  for(int b=0;b<NB;b++){double wl[3],Iw[3];for(int k=0;k<3;k++){wl[k]=In[b][k]*(RB[b][0][k]*wb_[b][0]+RB[b][1][k]*wb_[b][1]+RB[b][2][k]*wb_[b][2]);}
    mv(RB[b],wl,Iw);double c[3];cross(pc[b],vc[b],c);for(int i=0;i<3;i++)Lang[i]+=Iw[i]+m[b]*c[i];}
}
static int chol(double*A,int n,int ld){for(int i=0;i<n;i++){for(int j=0;j<=i;j++){double s=A[i*ld+j];for(int k=0;k<j;k++)s-=A[i*ld+k]*A[j*ld+k];
   if(i==j){if(s<1e-14)s=1e-14;A[i*ld+i]=sqrt(s);}else A[i*ld+j]=s/A[j*ld+j];}}return 0;}
static void fsub(double*A,int n,int ld,double*b){for(int i=0;i<n;i++){double s=b[i];for(int k=0;k<i;k++)s-=A[i*ld+k]*b[k];b[i]=s/A[i*ld+i];}}
static void bsub(double*A,int n,int ld,double*b){for(int i=n-1;i>=0;i--){double s=b[i];for(int k=i+1;k<n;k++)s-=A[k*ld+i]*b[k];b[i]=s/A[i*ld+i];}}
/* QP */
static double H[MX][MX],gv[MX],C[MC][MX],dv[MC];static int n,mc,qpit;
static double D[MC][MX],Gm[MC][MC];
static void row(const double*a,double b,double w){double w2=w*w;for(int i=0;i<n;i++)if(a[i]!=0){double t=w2*a[i];for(int j=0;j<=i;j++)H[i][j]+=t*a[j];gv[i]+=t*b;}}
static void qp(double*x,int neq){
  chol(&H[0][0],n,MX);double y[MX];memcpy(y,gv,n*8);fsub(&H[0][0],n,MX,y);
  static double s[MC],u[MC];
  for(int i=0;i<mc;i++){memcpy(D[i],C[i],n*8);fsub(&H[0][0],n,MX,D[i]);double t=-dv[i];for(int k=0;k<n;k++)t+=D[i][k]*y[k];s[i]=t;}
  for(int i=0;i<mc;i++)for(int j=0;j<=i;j++){double t=0;for(int k=0;k<n;k++)t+=D[i][k]*D[j][k];Gm[i][j]=Gm[j][i]=t;}
  int A[MC],na=0;char act[MC]={0},ban[MC]={0};memset(u,0,sizeof u);
  static double K[MX+2][MX+2];int it;
  for(it=0;it<150;it++){
    int p=-1;double best=-1e-7;
    if(it<neq)p=it;else for(int i=neq;i<mc;i++)if(!act[i]&&!ban[i]){double v=s[i]/sqrt(Gm[i][i]+1e-12);if(v<best){best=v;p=i;}}
    if(p<0)break;
    if(na>=n){break;}
    double up=0;int guard=0;
    while(guard++<60){
      double r[MX+2];for(int i=0;i<na;i++){for(int j=0;j<=i;j++)K[i][j]=Gm[A[i]][A[j]];K[i][i]*=1+1e-11;r[i]=Gm[A[i]][p];}
      chol(&K[0][0],na,MX+2);fsub(&K[0][0],na,MX+2,r);bsub(&K[0][0],na,MX+2,r);
      double zn=Gm[p][p];for(int i=0;i<na;i++)zn-=Gm[A[i]][p]*r[i];
      double t1=1e300;int l=-1;for(int i=0;i<na;i++)if(A[i]>=neq&&r[i]>1e-12){double t=u[A[i]]/r[i];if(t<t1){t1=t;l=i;}}
      double t2=zn>1e-9*Gm[p][p]?-s[p]/zn:1e300;double t=t1<t2?t1:t2;
      if(t>1e200){ban[p]=1;up=0;goto next;}
      for(int i=0;i<na;i++)u[A[i]]-=t*r[i];up+=t;
      if(t2<1e200)for(int i=0;i<mc;i++){double z=Gm[i][p];for(int k=0;k<na;k++)z-=Gm[i][A[k]]*r[k];s[i]+=t*z;}
      if(t==t2){act[p]=1;A[na++]=p;u[p]=up;break;}
      act[A[l]]=0;u[A[l]]=0;for(int i=l;i<na-1;i++)A[i]=A[i+1];na--;
    }
    next:;
  }
  qpit=it;
  for(int k=0;k<na;k++)for(int i=0;i<n;i++)y[i]+=u[A[k]]*D[A[k]][i];
  bsub(&H[0][0],n,MX,y);memcpy(x,y,n*8);
}
/* controller state */
typedef struct{
 int mode;double t0;int st;double ts;double T;double Vs;double rs;double psis;double V,r,psi;double off;V3 p0;cd tgt;int tset;
 double str[2],dm;double zlow;double dist_t;double mode_w;int steps;double hr,td,ylp;double lastT;
}S;
static S s;static int inited=0;
static double biasr,biasp;static double hist[24][2];static int hn,hc;static double ir,ip;
static double azr[14],vzr[14],tkr[14];static int an;
static double prog,gx=1e9,gy,gd;static double lastt=-1;static double rawstr[2];static double tshove=-1;
#define PV(l) (P[pPIV]+(s.str[l]<.75?P[pPIVW]:0))
static cd ex(double a){return cos(a)+I*sin(a);}
static cd bvec(double V,double r,double T,double W,int st,double w){double E=exp(w*T);cd e=ex(r*T);double sg=st==0?1:-1;
  return V*T*ex(r*T/2)/(E-e)-I*sg*W/(E+e);}
void setp(const double*p,int k){memcpy(P,p,k*8);inited=0;}
static void resetwalk(double t,double yaw){double a=s.str[0],b=s.str[1],c=s.dm;memset(&s,0,sizeof s);s.str[0]=a;s.str[1]=b;s.dm=c;s.t0=t;s.psi=yaw;s.hr=0;an=0;hn=0;}
int act(const double*in,double*cmd,double*note){
  double t=in[0];double p[3],v[3],rpy[3],wb[3],q[12],dq[12];memcpy(p,in+1,24);memcpy(v,in+4,24);memcpy(rpy,in+7,24);memcpy(wb,in+10,24);memcpy(q,in+13,96);memcpy(dq,in+25,96);
  int ct[2]={in[37]>.5,in[38]>.5};double goal[2]={in[39],in[40]};int ok=in[41]>.5;
  if(!inited){memset(&s,0,sizeof s);s.str[0]=s.str[1]=1;biasr=biasp=0;hn=0;prog=0;gx=1e9;resetwalk(t,rpy[2]);inited=1;s.mode=0;}
  /* progress */
  double gdn=hypot(goal[0]-p[0],goal[1]-p[1]);if(goal[0]==gx&&goal[1]==gy)prog+=gd-gdn;gx=goal[0];gy=goal[1];gd=gdn;
  if(!ok){s.mode=9;for(int i=0;i<12;i++)cmd[i]=0;note[0]=-9;return 0;}
  if(s.mode==9){resetwalk(t,rpy[2]);s.mode=0;}
  /* imu bias */
  double rr=rpy[0]-biasr,rp=rpy[1]-biasp;
  {double tp=tan(rp),wr=wb[0]+tp*(sin(rr)*wb[1]+cos(rr)*wb[2]),wp=cos(rr)*wb[1]-sin(rr)*wb[2];ir+=wr*DT;ip+=wp*DT;
   int k=hn%24;hist[k][0]=rr-ir;hist[k][1]=rp-ip;hn++;
   if(hn>=24&&t>9.5){double d[2]={0,0},nw[2]={0,0},od[2]={0,0};for(int j=0;j<8;j++)for(int c=0;c<2;c++){nw[c]+=hist[(hn-1-j)%24][c]/8;od[c]+=hist[(hn-24+j)%24][c]/8;}
     d[0]=nw[0]-od[0];d[1]=nw[1]-od[1];
     if(fabs(d[0])>.015||fabs(d[1])>.015)hc++;else hc=0;
     if(hc>=10){biasr+=d[0];biasp+=d[1];rr-=d[0];rp-=d[1];hn=0;hc=0;}}
   else hc=0;}
  rpy[0]=rr;rpy[1]=rp;
  model(p,v,rpy,wb,q,dq,31+s.dm);
  double tw=t-s.t0;
  double hgt=com[2]>.5?com[2]:.5;double w=sqrt(G/hgt);
  int st=s.st,sw=1-st;double W=P[pW];
  /* navigation */
  double yaw=rpy[2];
  if(s.mode==0)s.psi=yaw;
  s.psi=yaw+clampd(wrap(s.psi-yaw),-.6,.6);
  s.ylp+=(wrap(yaw-s.psi)-s.ylp)*DT/.35;{double y=s.ylp,dz=.12;double ex_=y>dz?y-dz:y<-dz?y+dz:0;s.psi+=2.0*ex_*DT;}
  double be=wrap(atan2(goal[1]-p[1],goal[0]-p[0])-s.psi);
  double Vset=P[pV];
  int weak=(s.str[0]<.75||s.str[1]<.75);if(weak){double sm=fmin(s.str[0],s.str[1]);double vw=P[pVWEAK]+clampd((sm-.50)*2.,-.06,.12);if(Vset>vw)Vset=vw;}
  if(t>10&&P[pPACE]>0){double need=(81-prog)/fmax(40-t,.5)/P[pRATIO];if(Vset>need)Vset=fmax(need,1.0);}
  double spd=hypot(vcom[0],vcom[1]);int dist_=s.td>0&&t-s.td<.8;if(dist_&&s.str[0]>.75&&s.str[1]>.75)Vset*=P[pVDIST];
  double fac=clampd(1.08-.9*fabs(be),.45,1);double Vt=Vset*fac;
  if(fabs(be)>.6){double R=(gd*gd)/(2*gd*sin(fmin(fabs(be),1.57))+1e-6);/* circle through goal */double vm=P[pRMAX]*fmax(R,.4)*.7;if(Vt>vm)Vt=fmax(vm,.5);}
  if(s.mode==0)s.V=0;else{double dV=Vt-s.V;s.V+=clampd(dV,-2*DT,P[pACC]*DT);}
  double rm=P[pRMAX]+(1.0-P[pRMAX])*clampd((1.1-spd)/.4,0,1);double rt=clampd(2.5*be,-rm,rm);double rl=1.1/fmax(spd,.5);rt=clampd(rt,-rl,rl);if(s.mode==0)rt=0;
  if(s.mode==1&&s.steps<1)rt=0;if(dist_)rt*=.6;
  s.r+=clampd(rt-s.r,-2*DT,2*DT);s.psi+=s.r*DT;
  cd eh=ex(s.psi);
  /* DCM */
  cd cm=com[0]+I*com[1];
  cd xi,cop,xr=0,err=0;double href;double azd;cd piv=0;double fy=0;
  double swp[3]={0},swv[3]={0},swa[3]={0};double sfrac=0;
  if(s.mode==0){
    double Lx=Lang[0]-mt*(0*vcom[2]),Ly=Lang[1];(void)Lx;(void)Ly;
    xi=cm+(vcom[0]+I*vcom[1])/w;
    cd a0=ank[0][0]+I*ank[0][1],a1=ank[1][0]+I*ank[1][1];cd mid=(a0+a1)/2,lat=(a0-a1)/2;double hl=cabs(lat);cd ul=lat/hl;cd uf=-I*ul;
    cd pv=a0+P[pPIV]*uf;double b=2*hl/(exp(w*P[pT])+1);
    double k=clampd((tw-.1)/.2,0,1);
    cd des=mid+P[pPIV]*uf+k*(hl-b)*ul;(void)pv;
    cop=xi+1.5*(xi-des);
    cd c=(cop-mid)*conj(uf);cop=mid+uf*(clampd(creal(c),-.05,.12)+I*clampd(cimag(c),-hl-.03,hl+.03));
    err=xi-des;href=.915+(P[pH]-.915)*clampd(tw/.5,0,1);s.hr=href;
    if((tw>.55&&cabs(err)<.02)||tw>.9){s.mode=1;s.st=0;s.ts=0;s.T=P[pT];s.Vs=0;s.rs=0;s.psis=s.psi;s.V=0;s.r=0;memcpy(s.p0,ank[1],24);s.tset=0;s.steps=0;s.off=0;s.lastT=P[pT];an=0;}
  }
  if(s.mode==1){
    /* touchdown */
    st=s.st;sw=1-st;
    double fr=s.ts/s.T;cd as=ank[sw][0]+I*ank[sw][1];
    if((ct[sw]&&(fr>.93||(fr>.6&&cabs(as-s.tgt)<.22&&ank[sw][2]<.09)))||s.ts>s.T+.15){
      s.lastT=s.ts;s.st=sw;st=s.st;sw=1-st;s.ts=0;s.T=P[pT];s.Vs=s.V;s.rs=s.r;s.psis=s.psi;memcpy(s.p0,ank[sw],24);s.tset=0;s.steps++;an=0;}
    cd a=ank[st][0]+I*ank[st][1];fy=atan2(Rf[st][1][0],Rf[st][0][0]);cd ef=ex(fy);
    piv=a+PV(st)*ef;
    double sx=creal(a)+.0*creal(ef),sy=cimag(a);
    /* L about sole point */
    double Lx=Lang[0]-mt*(sy*vcom[2]-0*vcom[1]),Ly=Lang[1]-mt*(0*vcom[0]-sx*vcom[2]);
    xi=cm+(Ly-I*Lx)/(mt*hgt)/w;
    cd b=bvec(s.Vs,s.rs,P[pT]*P[pTR],W,st,w)*ex(s.psis);
    xr=piv+b*exp(w*s.ts);err=xi-xr;
    if(s.ts==0&&s.steps>2&&!dist_){s.off=clampd(s.off+.3*creal(err*conj(eh)),-.03,.05);}
    double toe=P[pTOE];if(s.str[st]<.75)toe-=P[pPIVW];
    #define COPR(e) ({cd _c=(P[pKC]*(e))*conj(ef);ef*(clampd(creal(_c),-P[pHEEL]-(PV(st)-P[pPIV]),toe)+I*clampd(cimag(_c),-.035,.035));})
    cd dc=COPR(err);cop=piv+dc;
    /* predict */
    double rem=fmax(s.T*P[pTR]-s.ts,0);cd e=err;double hs=rem/8;double g=exp(w*hs);
    for(int i=0;i<8;i++){cd c=COPR(e);e=c+(e-c)*g;}
    cd xe=piv+b*exp(w*(s.ts+rem))+e;
    if(cabs(err)>.13&&s.steps>3)s.td=t;double sg=sw==0?1:-1;cd hn2=ex(s.psi+s.r*rem);
    double heel=0;(void)heel;cd bn=bvec(s.V,s.r,P[pT]*P[pTR],W,sw,w)*hn2;
    cd tg=xe-bn+(s.off-PV(sw))*hn2;
    cd rel=(tg-a)*conj(hn2);double rx=clampd(creal(rel),-.45,.78),ry=clampd(cimag(rel)*sg,.13,P[pLATM]);{double rr2=hypot(rx,ry);if(rr2>.80&&rx>0)rx=sqrt(.64-ry*ry);}
    tg=a+(rx+I*sg*ry)*hn2;
    if(!s.tset){s.tgt=tg;s.tset=1;}else s.tgt+=(tg-s.tgt)/8;
    double dist=cabs(s.tgt-a);double Tn=P[pT];
    double k1=dist>P[pTSTR]?P[pTSTR]/dist:1,k2=ry>.34?.34/ry:1;k1=fmax(fmin(k1,k2),.8);
    if(fr<.7||s.ts==0)s.T+=clampd(Tn*k1-s.T,-.002,.002);
    double lo=clampd((dist-.64)*.5,0,.05);double hd=P[pH]-lo+(weak?P[pHWEAK]:0);
    s.hr+=clampd(hd-s.hr,-.4*DT,.3*DT);href=s.hr;
    /* swing path */
    double T=s.T,x=clampd(s.ts/T,0,1);sfrac=x;
    double sgm=.5-.5*cos(M_PI*x),sd=.5*M_PI/T*sin(M_PI*x),sdd=.5*M_PI*M_PI/T/T*cos(M_PI*x);if(x>=1)sd=sdd=0;
    cd p0=s.p0[0]+I*s.p0[1];cd dd=s.tgt-p0;
    cd ps=p0+dd*sgm,vs=dd*sd,acs=dd*sdd;
    double l0=cimag((p0-a)*conj(eh))*sg,l1=cimag((s.tgt-a)*conj(eh))*sg;double x0=creal((p0-a)*conj(eh)),x1=creal((s.tgt-a)*conj(eh));
    double fz_=x1-x0>.05?clampd(-x0/(x1-x0),0.2,.8):.5;double lm=l0+(l1-l0)*fz_;double bow=clampd(P[pBOWSEP]-lm,0,.14);
    double sn=sin(M_PI*x),cs=cos(M_PI*x);cd ob=I*sg*eh*bow;
    ps+=ob*sn*sn;vs+=ob*(2*sn*cs*M_PI/T);acs+=ob*(2*M_PI*M_PI/T/T*(cs*cs-sn*sn));if(x>=1){vs=0;acs=0;}
    double z0=s.p0[2],z1=.06-.008;double bp=P[pBUMP];
    double zz=z0+(z1-z0)*x*x*(3-2*x)+bp*sn*sn,zd=(z1-z0)*(6*x-6*x*x)/T+bp*2*sn*cs*M_PI/T,za=(z1-z0)*(6-12*x)/T/T+bp*2*M_PI*M_PI/T/T*(cs*cs-sn*sn);
    if(x>=1){zz=z1-.8*(s.ts-T);zd=-.8;za=0;}
    swp[0]=creal(ps);swp[1]=cimag(ps);swp[2]=zz;swv[0]=creal(vs);swv[1]=cimag(vs);swv[2]=zd;swa[0]=creal(acs);swa[1]=cimag(acs);swa[2]=za;
    s.ts+=DT;
  }
  /* vertical */
  {double cw=clampd(6.8*(href-p[2]),-.6,P[pCLIMB]);if(s.mode==0)cw=clampd(6.8*(href-p[2]),-.5,.3)-(tw<.5?.2:0);azd=clampd(22*(cw-vcom[2]),-8,9);}
  /* QP */
  int cf[2]={s.mode==0||st==0,s.mode==0||st==1};int nc=cf[0]+cf[1];n=18+12*nc;mc=0;
  memset(H,0,sizeof H);memset(gv,0,sizeof gv);memset(C,0,sizeof C);
  double a[MX];
  /* Jacobian transpose for forces: col list */
  static double JF[NV][24];static double cpw[8][3];int nf=0;
  for(int L=0;L<2;L++)if(cf[L])for(int k=0;k<4;k++){for(int i=0;i<3;i++)cpw[nf][i]=ank[L][i]+cor[L][k][i];
     for(int c=0;c<NV;c++){double jw[3]={Ja[L][3][c],Ja[L][4][c],Ja[L][5][c]},x[3];cross(jw,cor[L][k],x);for(int i=0;i<3;i++)JF[c][nf*3+i]=Ja[L][i][c]+x[i];}nf++;}
  for(int i=0;i<18;i++)H[i][i]+=1e-4;for(int i=18;i<n;i++)H[i][i]+=1e-4;
  for(int L=0;L<2;L++)if(cf[L])for(int i=0;i<6;i++){memset(a,0,sizeof a);memcpy(a,Ja[L][i],18*8);double vv=i<3?vank[L][i]:wft[L][i-3];
     double pe=0;if(i==2)pe=0;row(a,-20*vv-ba[L][i]-pe,P[pWSR]);}
  memset(a,0,sizeof a);for(int k=0;k<nf;k++)a[18+3*k+2]=1/mt;row(a,azd+G,P[pWZ]);
  for(int ax=0;ax<2;ax++){memset(a,0,sizeof a);double cc[2]={creal(cop),cimag(cop)};
     for(int k=0;k<nf;k++){a[18+3*k+2]=cpw[k][ax]-cc[ax];/* floor-plane moment */a[18+3*k+ax]=-(cpw[k][2]-0);}row(a,0,P[pWCOP]);}
  {double cy=cos(yaw),sy=sin(yaw);double er=rr,ep=rp-P[pLEAN];double e[3]={cy*er-sy*ep,sy*er+cy*ep,wrap(yaw-s.psi)};
   double w0[3];{double cr=cos(rr),sr=sin(rr),cp=cos(rp),sp=sin(rp);double x=cp*wb[0]+sp*(sr*wb[1]+cr*wb[2]),y=cr*wb[1]-sr*wb[2];w0[2]=-sp*wb[0]+cp*(sr*wb[1]+cr*wb[2]);w0[0]=cy*x-sy*y;w0[1]=sy*x+cy*y;}
   for(int i=0;i<3;i++){memset(a,0,sizeof a);a[3+i]=1;if(i<2)row(a,-160*e[i]-24*w0[i],P[pWTR]);else row(a,-100*e[2]-18*(w0[2]-s.r),P[pWYAW]);}}
  if(s.mode==1){
    double wz=2.2+1.7*sfrac;
    double ac3[3];
    for(int i=0;i<3;i++){double kp=i<2?500:600,kd=i<2?40:45;ac3[i]=clampd(swa[i]+kp*(swp[i]-ank[sw][i])+kd*(swv[i]-vank[sw][i]),-250,250)-ba[sw][i];}
    memset(a,0,sizeof a);memcpy(a,Ja[sw][2],18*8);row(a,ac3[2],wz);
    double ch=creal(eh),sh=cimag(eh);
    for(int i=0;i<18;i++)a[i]=ch*Ja[sw][0][i]+sh*Ja[sw][1][i];row(a,ch*ac3[0]+sh*ac3[1],P[pWSH]);
    for(int i=0;i<18;i++)a[i]=-sh*Ja[sw][0][i]+ch*Ja[sw][1][i];row(a,-sh*ac3[0]+ch*ac3[1],P[pWLAT]);
    /* orientation: flat, yaw to heading at landing */
    double psf=s.psi+s.r*(fmax(s.T-s.ts,0)+.5*s.T);double cf_=cos(psf),sf_=sin(psf);
    double zf[3]={Rf[sw][0][2],Rf[sw][1][2],Rf[sw][2][2]},up[3]={0,0,1},eo[3];cross(up,zf,eo);
    double yf=atan2(Rf[sw][1][0],Rf[sw][0][0]);eo[2]=wrap(yf-psf);(void)cf_;(void)sf_;
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,Ja[sw][3+i],18*8);row(a,clampd((i<2?-500:-300)*eo[i]-(i<2?40:32)*wft[sw][i],-250,250)-ba[sw][3+i],i<2?.7:.15);}
  }
  double lim[12];for(int i=0;i<12;i++){lim[i]=LIM0[i]*.99;if(i%6==3)lim[i]*=s.str[i/6];}
  for(int i=0;i<6;i++){memcpy(C[mc],M[i],18*8);for(int k=0;k<3*nf;k++)C[mc][18+k]=-JF[i][k];dv[mc]=-h[i];mc++;}
  for(int j=0;j<12;j++){double hh=h[6+j]+1.8*dq[j];for(int sgn=1;sgn>=-1;sgn-=2){for(int k=0;k<18;k++)C[mc][k]=sgn*M[6+j][k];for(int k=0;k<3*nf;k++)C[mc][18+k]=-sgn*JF[6+j][k];dv[mc]=-lim[j]-sgn*hh;mc++;}}
  cd e1=ex(fy);
  for(int k=0;k<nf;k++){int o=18+3*k;C[mc][o+2]=1;dv[mc++]=0;double mu=P[pMU];
    for(int j=0;j<8;j++){cd u=e1*ex(j*M_PI/4);double sn=1;C[mc][o]=sn*creal(u);C[mc][o+1]=sn*cimag(u);C[mc][o+2]=mu;dv[mc++]=0;}}
  for(int L=0;L<2;L++){C[mc][6+L*6+3]=1;dv[mc]=clampd(-900*(q[L*6+3]-.08)-60*dq[L*6+3],-1e4,300);mc++;
    for(int g=1;g>=-1;g-=2){C[mc][6+L*6]=-g;dv[mc]=clampd(-900*(.40-g*q[L*6])+60*g*dq[L*6],-1e4,300);mc++;}
    C[mc][6+L*6+4]=1;dv[mc]=clampd(-500*(q[L*6+4]+.765)-44*dq[L*6+4],-1e4,P[pANKC]);mc++;}
  double x[MX];qp(x,6);
  double sat=0;int satj=-1;
  double tk=0;
  for(int j=0;j<12;j++){double tau=h[6+j]+1.8*dq[j];for(int k=0;k<18;k++)tau+=M[6+j][k]*x[k];for(int k=0;k<3*nf;k++)tau-=JF[6+j][k]*x[18+k];
    double c=tau/(LIM0[j]*(j%6==3?s.str[j/6]:1));if(!(c==c))c=0;cmd[j]=clampd(c,-1,1);if(fabs(c)>sat){sat=fabs(c);satj=j;}if(j==st*6+3)tk=tau;}
  /* strength estimation */
  double raw=0;
  if(s.mode==1){
    double fzs=0;for(int k=0;k<nf;k++)fzs+=x[18+3*k+2];double aze=fzs/mt-G;
    int k=an%14;double vold=vzr[k];
    if(an>=14&&s.ts>.05&&q[st*6+3]>.3&&!ct[sw]){
      double am=(vcom[2]-vold)/(14*DT),ae=0,tm=0;for(int i=0;i<14;i++){ae+=azr[i]/14;tm+=tkr[i]/14;}
      static double Lm[NV][NV];memcpy(Lm,M,sizeof M);for(int i=6;i<18;i++)Lm[i][i]+=1.8*DT;chol(&Lm[0][0],18,18);
      double Y[7][NV];memset(Y,0,sizeof Y);for(int i=0;i<6;i++)memcpy(Y[i],Ja[st][i],18*8);Y[6][6+st*6+3]=1;for(int i=0;i<7;i++)fsub(&Lm[0][0],18,18,Y[i]);
      double K[6][6],rh[6];for(int i=0;i<6;i++){for(int j=0;j<6;j++){K[i][j]=0;for(int z=0;z<18;z++)K[i][j]+=Y[i][z]*Y[j][z];}rh[i]=0;for(int z=0;z<18;z++)rh[i]-=Y[i][z]*Y[6][z];}
      chol(&K[0][0],6,6);fsub(&K[0][0],6,6,rh);bsub(&K[0][0],6,6,rh);
      double sens=rh[2]/mt;
      if(fabs(tm)>40&&fabs(sens)>.02){raw=clampd(1+(am-ae)/(sens*tm),.2,1.8);
        rawstr[st]+=.03*(raw-rawstr[st]);
        if(t>9.9){s.str[st]=clampd(s.str[st]+.03*s.str[st]*(raw-1),.36,1.1);
          double mx=fmax(s.str[0],s.str[1]);if(mx<.96){s.dm=clampd(s.dm+.02,0,14);}else if(mx>1.04)s.dm=clampd(s.dm-.02,0,14);}}
    }
    vzr[k]=vcom[2];azr[k]=aze;tkr[k]=tk;an++;
  }
  cd er=err*conj(eh),tt=s.mode==1?(s.tgt-(ank[st][0]+I*ank[st][1]))*conj(eh):0,cr=s.mode==1?(cop-piv)*conj(eh):0;
  double nt[]={s.mode,st,s.ts,creal(er),cimag(er),creal(cr),cimag(cr),creal(tt),cimag(tt),fy,s.psi,s.V,s.r,spd,href,ank[sw][2]-swp[2],(ank[sw][0]-swp[0])*creal(eh)+(ank[sw][1]-swp[1])*cimag(eh),satj,sat,s.str[0],s.str[1],s.dm,s.off,rawstr[0],rawstr[1],biasr,biasp,s.lastT,qpit,hypot(vank[st][0],vank[st][1]),prog,ank[st][2],wft[st][2],azd,((ank[sw][1]-ank[st][1])*creal(eh)-(ank[sw][0]-ank[st][0])*cimag(eh))*(sw?-1:1)};
  memcpy(note,nt,sizeof nt);return sizeof nt/8;
}
