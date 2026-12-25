#include <math.h>
#include <string.h>
#include <stdlib.h>
#define N 18
#define DT 0.002
typedef double V[3]; typedef double M3[3][3];
static double P[64]; /* params */
enum{P_T,P_H,P_VMAX,P_W,P_LIFT,P_MU,P_MT,P_CZ,P_CX,P_IXX,P_IYY,P_IZZ,P_KCOP,P_LEAN,P_ACC,P_WCOM,P_WZ,P_WR,P_WY,P_WSW,P_WSO,P_WST,P_KPR,P_KDR,P_KPZ,P_KDZ,P_KPS,P_KDS,P_YR,P_DX,P_REG,P_CPX0,P_CPX1,P_CPY,P_HIPZ,P_TOE,P_HOLD,P_DS,P_KSW,P_KIV,P_TB,P_ALAT,P_LATMIN,P_LATMAX,P_AL,P_KN0,P_KN1,P_GAP,P_REACH,P_RLEG,P_FAST,P_KKN,P_WKN,P_GON,P_MISC};
void setp(int i,double v){P[i]=v;}
static void cr(const double*a,const double*b,double*c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(M3 R,const double*a,double*c){double t[3];for(int i=0;i<3;i++)t[i]=R[i][0]*a[0]+R[i][1]*a[1]+R[i][2]*a[2];memcpy(c,t,24);}
static void mm(M3 A,M3 B,M3 C){M3 t;for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,t,72);}
static void rot(int ax,double q,M3 R){double c=cos(q),s=sin(q);memset(R,0,72);int a=(ax+1)%3,b=(ax+2)%3;R[ax][ax]=1;R[a][a]=c;R[b][b]=c;R[a][b]=-s;R[b][a]=s;}
/* model outputs */
static double M[N][N],h[N],Jc[3][N],cb[3],com[3],vcom[3],mtot;
static double Jf[2][6][N],bf[2][6];static V pf[2],vf[2],wf[2];static M3 Rf[2],Rb;static V hip[2];
static const int AX[6]={2,0,1,1,1,0};
static void addbody(double m,const double I[3],M3 R,const double*o,const double*wo,const double*ao,const double*al,const double*c,double Jo[3][N],double Jw[3][N]){
  V r;mv(R,c,r);double J[3][N];
  for(int j=0;j<N;j++){V w={Jw[0][j],Jw[1][j],Jw[2][j]},t;cr(w,r,t);for(int i=0;i<3;i++)J[i][j]=Jo[i][j]+t[i];}
  V a,t;cr(al,r,a);cr(wo,r,t);cr(wo,t,t);for(int i=0;i<3;i++)a[i]+=t[i]+ao[i];
  double Iw[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[i][j]=0;for(int k=0;k<3;k++)Iw[i][j]+=R[i][k]*I[k]*R[j][k];}
  V L,g,f;mv(Iw,wo,L);cr(wo,L,g);mv(Iw,al,L);for(int i=0;i<3;i++){g[i]+=L[i];f[i]=m*a[i];Jc[i][0]+=0;cb[i]+=m*a[i];com[i]+=m*(o[i]+r[i]);}
  f[2]+=m*9.81;mtot+=m;
  double IJ[3][N];for(int i=0;i<3;i++)for(int j=0;j<N;j++){IJ[i][j]=Iw[i][0]*Jw[0][j]+Iw[i][1]*Jw[1][j]+Iw[i][2]*Jw[2][j];Jc[i][j]+=m*J[i][j];}
  for(int i=0;i<N;i++){for(int k=0;k<3;k++)h[i]+=J[k][i]*f[k]+Jw[k][i]*g[k];
    for(int j=0;j<N;j++)for(int k=0;k<3;k++)M[i][j]+=m*J[k][i]*J[k][j]+Jw[k][i]*IJ[k][j];}
}
void model(const double*pos,const double*vel,const double*rpy,const double*wb,const double*q,const double*dq){
  memset(M,0,sizeof M);memset(h,0,sizeof h);memset(Jc,0,sizeof Jc);memset(cb,0,24);memset(com,0,24);mtot=0;
  M3 a,b,c;rot(2,rpy[2],a);rot(1,rpy[1],b);rot(0,rpy[0],c);mm(a,b,Rb);mm(Rb,c,Rb);
  V w;mv(Rb,wb,w);V z={0,0,0};
  double Jo[3][N],Jw[3][N];memset(Jo,0,sizeof Jo);memset(Jw,0,sizeof Jw);for(int i=0;i<3;i++){Jo[i][i]=1;Jw[i][3+i]=1;}
  double IT[3]={P[P_IXX],P[P_IYY],P[P_IZZ]};V ct={P[P_CX],0,P[P_CZ]};
  addbody(P[P_MT],IT,Rb,pos,w,z,z,ct,Jo,Jw);
  for(int s=0;s<2;s++){
    double jo[3][N],jw[3][N];memcpy(jo,Jo,sizeof jo);memcpy(jw,Jw,sizeof jw);
    M3 R;memcpy(R,Rb,72);V o,wo,ao={0,0,0},al={0,0,0},vo;memcpy(o,pos,24);memcpy(wo,w,24);memcpy(vo,vel,24);
    for(int k=0;k<6;k++){
      V off={0,0,0};if(k==0){off[1]=s?-0.105:0.105;off[2]=P[P_HIPZ];}if(k==3||k==4)off[2]=-0.40;
      V r,t;mv(R,off,r);cr(al,r,t);V u;cr(wo,r,u);for(int i=0;i<3;i++)vo[i]+=u[i];cr(wo,u,u);
      for(int i=0;i<3;i++){ao[i]+=t[i]+u[i];o[i]+=r[i];}
      for(int j=0;j<N;j++){V ww={jw[0][j],jw[1][j],jw[2][j]},x;cr(ww,r,x);for(int i=0;i<3;i++)jo[i][j]+=x[i];}
      if(k==0)memcpy(hip[s],o,24);
      int id=6*s+k;V ax={R[0][AX[k]],R[1][AX[k]],R[2][AX[k]]};
      V x;cr(wo,ax,x);for(int i=0;i<3;i++){al[i]+=x[i]*dq[id];wo[i]+=ax[i]*dq[id];jw[i][6+id]=ax[i];}
      M3 Q;rot(AX[k],q[id],Q);mm(R,Q,R);
      if(k==2){double I[3]={.065,.065,.012};V cc={0,0,-0.18};addbody(4.5,I,R,o,wo,ao,al,cc,jo,jw);}
      if(k==3){double I[3]={.042,.042,.005};V cc={0,0,-0.18};addbody(3.0,I,R,o,wo,ao,al,cc,jo,jw);}
      if(k==5){double I[3]={.0025,.006,.007};V cc={0.035,0,-0.035};addbody(1.2,I,R,o,wo,ao,al,cc,jo,jw);}
    }
    memcpy(Rf[s],R,72);memcpy(pf[s],o,24);memcpy(vf[s],vo,24);memcpy(wf[s],wo,24);
    for(int i=0;i<3;i++){bf[s][i]=ao[i];bf[s][3+i]=al[i];for(int j=0;j<N;j++){Jf[s][i][j]=jo[i][j];Jf[s][3+i][j]=jw[i][j];}}
  }
  double qd[N];for(int i=0;i<3;i++){qd[i]=vel[i];qd[3+i]=w[i];}for(int i=0;i<12;i++){qd[6+i]=dq[i];M[6+i][6+i]+=0.08;h[6+i]+=1.8*dq[i];}
  for(int i=0;i<3;i++){com[i]/=mtot;cb[i]/=mtot;vcom[i]=0;for(int j=0;j<N;j++){Jc[i][j]/=mtot;vcom[i]+=Jc[i][j]*qd[j];}}
}
void getm(double*o){memcpy(o,M,sizeof M);memcpy(o+324,h,sizeof h);memcpy(o+342,com,24);memcpy(o+345,vcom,24);memcpy(o+348,pf,48);memcpy(o+354,vf,48);memcpy(o+360,Rf,144);o[378]=mtot;}
/* QP */
#define NL 32
static double H[N][N],g[N],lam[NL];
static void task(const double*J,double b,double w){for(int i=0;i<N;i++){if(J[i]==0)continue;double x=w*J[i];g[i]+=x*b;for(int j=0;j<N;j++)H[i][j]+=x*J[j];}}
static double fout[2][6];
static double TL[12]={90,140,180,180,110,80,90,140,180,180,110,80};void settl(int i,double v){TL[i]=v;}
static void solve(const double act[2][4],const double mu,double*tau){
  /* basis */
  static double B[NL][N];double wl[NL];int on[NL];
  for(int s=0;s<2;s++)for(int c=0;c<4;c++){
    V cc={c<2?P[P_CPX1]:P[P_CPX0],(c&1)?P[P_CPY]:-P[P_CPY],-0.06},r;mv(Rf[s],cc,r);
    for(int d=0;d<4;d++){int k=16*s+4*c+d;on[k]=act[s][c]>0;if(!on[k]){lam[k]=0;continue;}
      wl[k]=1e-6/act[s][c];V f={d==0?mu:d==1?-mu:0,d==2?mu:d==3?-mu:0,1},m;cr(r,f,m);
      for(int j=0;j<N;j++){double x=0;for(int i=0;i<3;i++)x+=Jf[s][i][j]*f[i]+Jf[s][3+i][j]*m[i];B[k][j]=x;}}}
  /* coupled rows: a_q qdd - B_r lam = rhs ; base dynamics, then torque limits as they become active */
  int rr[18],nr=6;double rb[18],rw[18];for(int r=0;r<6;r++){rr[r]=r;rb[r]=-h[r];rw[r]=1;}
  double H0[N][N],g0[N];memcpy(H0,H,sizeof H);memcpy(g0,g,sizeof g);
  int lim[12]={0};
  for(int pass=0;pass<4;pass++){
  if(pass){memcpy(H,H0,sizeof H);memcpy(g,g0,sizeof g);}
  for(int r=0;r<nr;r++)task(M[rr[r]],rb[r],rw[r]);
  double L[N][N];memset(L,0,sizeof L);
  for(int i=0;i<N;i++)for(int j=0;j<=i;j++){double x=H[i][j];for(int k=0;k<j;k++)x-=L[i][k]*L[j][k];if(i==j)L[i][i]=sqrt(x>1e-12?x:1e-12);else L[i][j]=x/L[j][j];}
  static double Y[NL][N];double y0[N];
  for(int i=0;i<N;i++){double x=g[i];for(int k=0;k<i;k++)x-=L[i][k]*y0[k];y0[i]=x/L[i][i];}
  double S[NL][NL],gl[NL];
  for(int k=0;k<NL;k++)if(on[k]){
    for(int i=0;i<N;i++){double x=0;for(int r=0;r<nr;r++)x-=rw[r]*M[rr[r]][i]*B[k][rr[r]];for(int j=0;j<i;j++)x-=L[i][j]*Y[k][j];Y[k][i]=x/L[i][i];}
    double x=0;for(int r=0;r<nr;r++)x-=rw[r]*B[k][rr[r]]*rb[r];for(int i=0;i<N;i++)x-=Y[k][i]*y0[i];gl[k]=x;}
  for(int a=0;a<NL;a++)if(on[a])for(int b=0;b<=a;b++)if(on[b]){double x=0;for(int r=0;r<nr;r++)x+=rw[r]*B[a][rr[r]]*B[b][rr[r]];for(int i=0;i<N;i++)x-=Y[a][i]*Y[b][i];if(a==b)x+=wl[a];S[a][b]=S[b][a]=x;}
  for(int it=0;it<200;it++){double ch=0;for(int a=0;a<NL;a++)if(on[a]){double x=gl[a];for(int b=0;b<NL;b++)if(on[b]&&b!=a)x-=S[a][b]*lam[b];x/=S[a][a];if(x<0)x=0;ch+=fabs(x-lam[a]);lam[a]=x;}if(ch<0.05)break;}
  double qdd[N],y[N];for(int i=0;i<N;i++){y[i]=y0[i];for(int k=0;k<NL;k++)if(on[k])y[i]-=Y[k][i]*lam[k];}
  for(int i=N-1;i>=0;i--){double x=y[i];for(int k=i+1;k<N;k++)x-=L[k][i]*qdd[k];qdd[i]=x/L[i][i];}
  int add=0;
  for(int i=0;i<12;i++){double x=h[6+i];for(int j=0;j<N;j++)x+=M[6+i][j]*qdd[j];for(int k=0;k<NL;k++)if(on[k])x-=B[k][6+i]*lam[k];tau[i]=x;
    if(!lim[i]&&fabs(x)>TL[i]*1.03){lim[i]=1;rr[nr]=6+i;rb[nr]=(x>0?TL[i]:-TL[i])-h[6+i];rw[nr]=.3;nr++;add=1;}}
  if(!add)break;}
  memset(fout,0,sizeof fout);for(int k=0;k<NL;k++)if(on[k])fout[k/16][2]+=lam[k];
}
/* knee strength: regress inertial+gravity torque on commanded torque while the leg swings freely */
#define RN 11
static double rM[RN][2][N],rh[RN][2],rq[RN][N],ru[RN][2],sxy[2],sxx[2],gk[2]={1,1};static int rn,rfree[2];
static double med(double a,double b){return a<b?a:b;}
static void kneeest(const double*S,const double*dq,int sw,double tp,int cs){
  int i=rn%RN;V w;mv(Rb,S+9,w);for(int k=0;k<3;k++){rq[i][k]=S[3+k];rq[i][3+k]=w[k];}memcpy(rq[i]+6,dq,96);
  for(int l=0;l<2;l++){memcpy(rM[i][l],M[9+6*l],sizeof rM[i][l]);rh[i][l]=h[9+6*l];}
  for(int l=0;l<2;l++)rfree[l]=(l==sw&&tp>.04&&!cs)?rfree[l]+1:0;
  if(rfree[sw]>RN&&tp<.28){int o=(i+1)%RN,m=(i+RN-5)%RN;double y=rh[m][sw],x=0;for(int j=0;j<N;j++)y+=rM[m][sw][j]*(rq[i][j]-rq[o][j])/((RN-1)*DT);
    for(int k=1;k<RN;k++)x+=ru[(i+k)%RN][sw];x/=RN-1; /* commands issued at ticks o..i-1 */
    double f=.997;sxy[sw]=f*sxy[sw]+x*y;sxx[sw]=f*sxx[sw]+x*x;
    double r=(sxy[sw]+.9*25000)/(sxx[sw]+25000);gk[sw]=r;}
  rn++;}
static double geff(int l){double g=gk[l]/.9;return g>.8?1:g<.35?.35:g;}
/* planner */
static int st,init;static double tp,vc,yd,dc,dn;static int newstep;static V sp,sv,sa,tgt;static int fresh,fresh2;static double bl0,bA;static double z0,dsf,toest;
void reset(void){init=0;}
static double cl(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){return atan2(sin(a),cos(a));}
static void oritask(M3 R,M3 Rd,const double*w,double J[3][N],const double*b,double kp,double kd,const double*wt){
  V e={0,0,0};for(int i=0;i<3;i++){V a={R[0][i],R[1][i],R[2][i]},d={Rd[0][i],Rd[1][i],Rd[2][i]},t;cr(a,d,t);for(int k=0;k<3;k++)e[k]+=.5*t[k];}
  for(int k=0;k<3;k++)task(J[k],kp*e[k]-kd*w[k]-b[k],wt[k]);}
static void startswing(int stance){tgt[2]=-1;fresh=fresh2=1;st=stance;toest=0;int s=1-st;tp=0;memcpy(sp,pf[s],24);memset(sv,0,24);memset(sa,0,24);z0=pf[s][2];}
static double lst,reachp,bi[6],bint,vsum,nsum;
void resetall(void){memset(bi,0,sizeof bi);bint=0;}
void act(const double*S0,const double*Q,const double*DQ,const double*ct,const double*goal,double*tau,double*dbg){
  /* S: x y z vx vy vz r p y wx wy wz */
  double S[12];memcpy(S,S0,sizeof S);S[6]-=bi[0];S[7]-=bi[1];S[2]-=bi[2];S[9]-=bi[3];S[10]-=bi[4];S[11]-=bi[5];
  model(S,S+3,S+6,S+9,Q,DQ);
  double yaw=S[8];
  for(int l=0;l<2;l++)TL[3+6*l]=180*(P[P_GON]>0?geff(l):1);
  if(!init){init=1;reachp=lst=0;vc=0;yd=dc=dn=yaw;memset(lam,0,sizeof lam);startswing(0);vsum=nsum=0;}
  double T=P[P_T];tp+=DT*(1+cl((reachp-P[P_REACH]-.03)*P[P_FAST],0,.5)+cl((lst-.77)*P[P_FAST]*8,0,.5));
  int sw=1-st;double s=tp/T;
  if((ct[sw]>.5&&s>.65)||tp>T+.15){startswing(sw);sw=1-st;s=0;newstep=1;
    if(nsum>50&&vc>.5)bint=cl(bint+P[P_KIV]*(vc-vsum/nsum),-.06,.12);vsum=nsum=0;}
  /* attitude, gyro and height bias from the flat stance foot */
  if(s>.12&&s<.55&&ct[st]>.5&&!toest){double cy=cos(yaw),sy=sin(yaw),*u=0;(void)u;V n={Rf[st][0][2],Rf[st][1][2],Rf[st][2][2]};
    double ep=cy*n[0]+sy*n[1],er_=sy*n[0]-cy*n[1];double a=DT/P[P_TB];if(fabs(ep)<.35&&fabs(er_)<.35){
      bi[0]=cl(bi[0]+a*er_,-.3,.3);bi[1]=cl(bi[1]+a*ep,-.3,.3);
      bi[2]=cl(bi[2]+a*(pf[st][2]-.06),-.15,.15);
      if(0)for(int k=0;k<3;k++)bi[3+k]=cl(bi[3+k]+a*.5*(Rb[0][k]*wf[st][0]+Rb[1][k]*wf[st][1]+Rb[2][k]*wf[st][2]),-.4,.4);}}
  /* heading */
  double gx=goal[0]-S[0],gy=goal[1]-S[1],br=atan2(gy,gx);
  if(newstep){dc=dn;newstep=0;}
  {double lim=P[P_YR]*T,l2=P[P_ALAT]*T/(vc+.3);if(l2<lim)lim=l2;if(T-tp>.06)dn=dc+cl(wrap(br-dc),-lim,lim);}
  double he=wrap(br-dc);
  yd+=cl(8*wrap(dn-yd),-1.5,1.5)*DT;yd=yaw+cl(wrap(yd-yaw),-.7,.7);
  double vt=P[P_VMAX]*cl(1.25-fabs(he)*.8,.2,1);
  vc+=cl(vt-vc,-2*DT,P[P_ACC]*DT);
  double c=cos(dc),sn=sin(dc),cd=cos(wrap(dn-dc)),sd=sin(wrap(dn-dc));vsum+=c*S[3]+sn*S[4];nsum++;
  double zc=com[2];double om=sqrt(9.81/zc),Tr=T-tp;if(Tr<0)Tr=0;
  double er=exp(om*Tr),E=exp(om*T);double xi[2]={com[0]+vcom[0]/om,com[1]+vcom[1]/om};
  V dd={P[P_DX],0,0},pr;mv(Rf[st],dd,pr);double p[2]={pf[st][0]+pr[0],pf[st][1]+pr[1]};
  double sg=st?-1:1; /* stance left:+1 */
  /* swing-leg momentum: com acc = om^2(com-cop) + k*a_swing ; fold its future effect into an equivalent DCM */
  double ksw=P[P_KSW],I1=0,AL=P[P_AL];for(int i=0;i<=16;i++){double u=i/16.,w=(i==0||i==16)?1:(i&1)?4:2;I1+=w/48*exp(-om*T*u)*(AL*u+3*(10-1.5*AL)*u*u+4*(-15+1.5*AL)*u*u*u+5*(6-.5*AL)*u*u*u*u);}
  if(tgt[2]==st&&Tr>.02){for(int a=0;a<2;a++){double x0=sp[a],v0=sv[a]*Tr,a0=sa[a]*Tr*Tr,d=tgt[a]-x0,c3=10*d-6*v0-1.5*a0,c4=-15*d+8*v0+1.5*a0,c5=6*d-3*v0-.5*a0,I=0;
    for(int i=0;i<=16;i++){double u=i/16.,w=(i==0||i==16)?1:(i&1)?4:2;I+=w/48*exp(-om*Tr*u)*(v0+a0*u+3*c3*u*u+4*c4*u*u*u+5*c5*u*u*u*u);}
    xi[a]+=ksw*(I-sv[a]/om);}}
  double L=vc*T,bx=L*(1-ksw*E*2*I1)/(E-1)+bint,W=P[P_W],by=sg*W/(E+1); /* b for next stance (opposite side) */
  /* heading-frame quantities relative to p */
  double rx=c*(xi[0]-p[0])+sn*(xi[1]-p[1]),ry=-sn*(xi[0]-p[0])+c*(xi[1]-p[1]);
  double bxr=cd*bx-sd*by,byr=sd*bx+cd*by;double dx=(L+bxr)/er,dy=(-sg*W+byr)/er;
  double cx=cl(P[P_KCOP]*(rx-dx),-.075+0,.10),cy=cl(P[P_KCOP]*(ry-dy),-.035,.035);
  double dreach=0;double hx=P[P_HOLD]*cx,hy=P[P_HOLD]*cy;
  double ex=hx+(rx-hx)*er,ey=hy+(ry-hy)*er;
  double nx=ex-bxr,ny=ey-byr;
  nx=cl(nx,-.55,.85);double lat=cl(-sg*ny,P[P_LATMIN],P[P_LATMAX]);ny=-sg*lat;
  /* keep the foothold within reach of where the hip will be at touchdown */
  {double ch=cosh(om*Tr),sh=sinh(om*Tr)/om;double qx=com[0]-p[0],qy=com[1]-p[1],vx=vcom[0]-ksw*sv[0],vy=vcom[1]-ksw*sv[1];
   double X=c*qx+sn*qy,Y=-sn*qx+c*qy,VX=c*vx+sn*vy,VY=-sn*vx+c*vy;
   double tx=hx+(X-hx)*ch+VX*sh,ty=hy+(Y-hy)*ch+VY*sh-sg*.105;double ax=nx-P[P_DX]-tx,ay=ny-ty,r=sqrt(ax*ax+ay*ay);
   if(r>P[P_REACH]){double f=P[P_REACH]/r;nx=tx+ax*f+P[P_DX];ny=ty+ay*f;if(-sg*ny<P[P_LATMIN])ny=-sg*P[P_LATMIN];}dreach=r;reachp=(Tr>.05)?r:0;}
  if(Tr>.05||tgt[2]!=st){tgt[0]=p[0]+c*nx-sn*ny-c*P[P_DX];tgt[1]=p[1]+sn*nx+c*ny-sn*P[P_DX];tgt[2]=st;}
  if(fresh){fresh=0;for(int i=0;i<2;i++)sa[i]=AL*(tgt[i]-sp[i])/T/T;}
  double cop[2]={p[0]+c*cx-sn*cy,p[1]+sn*cx+c*cy};
  /* swing ref */
  double Tj=Tr>.04?Tr:.04;
  for(int i=0;i<2;i++){double j=60/(Tj*Tj*Tj)*(tgt[i]-sp[i])-36/(Tj*Tj)*sv[i]-9/Tj*sa[i];if(Tr<=0.004){sa[i]=0;sv[i]=0;}else{sp[i]+=sv[i]*DT;sv[i]+=sa[i]*DT;sa[i]=cl(sa[i]+j*DT,-250,250);}}
  double zr,zv,za;if(s<1){double u=s*(1-s),du=1-2*s,A=16*P[P_LIFT];double f=u*u,f1=2*u*du,f2=2*du*du-4*u;double b0=(z0-.055);
    zr=.055+b0*(1-s)+A*f;zv=(-b0+A*f1)/T;za=A*f2/T/T;}else{zr=.055-.6*(tp-T);zv=-.6;za=0;}
  /* tasks */
  memset(H,0,sizeof H);memset(g,0,sizeof g);
  for(int i=0;i<N;i++)H[i][i]+=i<6?1e-6:P[P_REG];
  for(int i=6;i<N;i++)g[i]+=P[P_REG]*(-10*DQ[i-6]);
  for(int i=0;i<2;i++)task(Jc[i],om*om*(com[i]-cop[i])+ksw*sa[i]-cb[i],P[P_WCOM]);
  {double e[N]={0};e[2]=1;task(e,cl(P[P_KPZ]*(P[P_H]-S[2])-P[P_KDZ]*S[5],-7,12),P[P_WZ]);}
  M3 A,B2,Rd;rot(2,yd,A);rot(1,P[P_LEAN]*vc,B2);mm(A,B2,Rd);
  V w;mv(Rb,S+9,w);double Je[3][N];memset(Je,0,sizeof Je);for(int i=0;i<3;i++)Je[i][3+i]=1;V zz={0,0,0},wt={P[P_WR],P[P_WR],P[P_WY]};
  oritask(Rb,Rd,w,Je,zz,P[P_KPR],P[P_KDR],wt);
  /* stance foot */
  double toe=0;{V d;for(int i=0;i<3;i++)d[i]=pf[st][i]-hip[st][i];double l=sqrt(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);lst=s>.3&&s<.95?l:0;if(s>.4&&(l>P[P_TOE]||toest))toe=1;}toest=toe;
  {V tc={.13,0,-.06},r;mv(Rf[st],tc,r);double Jt[3][N];V vt2,bt,t;cr(wf[st],r,vt2);cr(wf[st],vt2,t);cr(&bf[st][3],r,bt);
   for(int j=0;j<N;j++){V ww={Jf[st][3][j],Jf[st][4][j],Jf[st][5][j]},x;cr(ww,r,x);for(int i=0;i<3;i++)Jt[i][j]=Jf[st][i][j]+x[i];}
   for(int i=0;i<3;i++)task(Jt[i],-30*(vf[st][i]+vt2[i])-bf[st][i]-bt[i]-t[i]+(i==2?-200*(pf[st][2]+r[2])*(toe):0),P[P_WST]);}
  double fy=atan2(Rf[st][1][0],Rf[st][0][0]);M3 Fd;rot(2,fy,Fd);
  double wso=P[P_WST]*.1;
  /* decompose orientation in foot frame: x(roll) y(pitch) z(yaw) */
  {V e={0,0,0};for(int i=0;i<3;i++){V a={Rf[st][0][i],Rf[st][1][i],Rf[st][2][i]},d={Fd[0][i],Fd[1][i],Fd[2][i]},t;cr(a,d,t);for(int k=0;k<3;k++)e[k]+=.5*t[k];}
   for(int ax=0;ax<3;ax++){double Jx[N],bb=0,ee=0,ww=0;for(int j=0;j<N;j++){Jx[j]=0;for(int k=0;k<3;k++)Jx[j]+=Fd[k][ax]*Jf[st][3+k][j];}
     for(int k=0;k<3;k++){bb+=Fd[k][ax]*bf[st][3+k];ee+=Fd[k][ax]*e[k];ww+=Fd[k][ax]*wf[st][k];}
     if(ax==1&&toe)task(Jx,-5*ww-bb,.01);else task(Jx,(ax==2?100*ee:20*ee)-30*ww-bb,wso);}}
  /* swing foot */
  V ref={sp[0],sp[1],zr},rv={sv[0],sv[1],zv},ra={sa[0],sa[1],za};
  /* keep the swinging foot clear of the stance leg: bulge outwards at mid swing */
  if(fresh2){fresh2=0;double l0=-sg*(-sn*(sp[0]-pf[st][0])+c*(sp[1]-pf[st][1]));bl0=l0;}
  if(s<1){double l1=lat,m=.5*(bl0+l1),A=cl(P[P_GAP]-m,0,.12);bA+=cl(A-bA,-.6*DT,.6*DT);if(tp<.01)bA=A;
    double u=s*(1-s),du=1-2*s,f=16*u*u*bA,f1=32*u*du*bA/T,f2=16*(2*du*du-4*u)*bA/T/T;double ox=sg*sn,oy=-sg*c;
    ref[0]+=ox*f;ref[1]+=oy*f;rv[0]+=ox*f1;rv[1]+=oy*f1;ra[0]+=ox*f2;ra[1]+=oy*f2;}
  /* never ask for a foot position the leg cannot reach with a bent knee */
  {double dz=ref[2]-hip[sw][2],R2=P[P_RLEG]*P[P_RLEG]-dz*dz,rh=sqrt(R2>.01?R2:.01),ax=ref[0]-hip[sw][0],ay=ref[1]-hip[sw][1],r=sqrt(ax*ax+ay*ay);
   if(r>rh){double f=rh/r;ref[0]=hip[sw][0]+ax*f;ref[1]=hip[sw][1]+ay*f;double ux=ax/r,uy=ay/r,vr=(rv[0]-S[3])*ux+(rv[1]-S[4])*uy,ar=ra[0]*ux+ra[1]*uy;
     if(vr>0){rv[0]-=vr*ux;rv[1]-=vr*uy;}if(ar>0){ra[0]-=ar*ux;ra[1]-=ar*uy;}}}
  /* near-straight swing knee: the Cartesian task is singular, so drive the knee to its IK angle directly */
  double ks=Q[6*sw+3],wk=cl((.9-ks)/.5,0,1);
  {double d2=0;for(int i=0;i<3;i++){double x=ref[i]-hip[sw][i];d2+=x*x;}double kr=2*acos(cl(sqrt(d2)/.8,.3,.985));
   if(kr>ks){double e[N]={0};e[6+6*sw+3]=1;task(e,cl(P[P_KKN]*(kr-ks)-30*DQ[6*sw+3],-100,250),P[P_WKN]*wk);}else wk=0;}
  double wsc=1-.8*wk*cl((.6-ks)/.4,0,1);
  for(int i=0;i<3;i++)task(Jf[sw][i],ra[i]+cl(P[P_KPS]*(ref[i]-pf[sw][i])+P[P_KDS]*(rv[i]-vf[sw][i]),-60,60)-bf[sw][i],P[P_WSW]*wsc*(i==2?3:1));
  rot(2,dn,Fd);V wo={P[P_WSO],P[P_WSO],P[P_WSO]};oritask(Rf[sw],Fd,wf[sw],&Jf[sw][3],&bf[sw][3],400,40,wo);
  /* knee limit */
  for(int l=0;l<2;l++){double k=Q[6*l+3],k0=l==st?P[P_KN0]:P[P_KN1],a=400*(k0-k)-40*DQ[6*l+3];if(k<.75&&a>0){double e[N]={0};e[6+6*l+3]=1;task(e,cl(a,0,300),l==st?2:1);}}
  double ac[2][4]={{0}};for(int i=0;i<4;i++)ac[st][i]=(toe&&i>1)?0:1;
  if(tp<P[P_DS])for(int i=0;i<4;i++)ac[sw][i]=.02;
  kneeest(S,DQ,sw,tp,ct[sw]>.5);
  solve(ac,P[P_MU],tau);
  for(int l=0;l<2;l++){double u=tau[3+6*l]/(P[P_GON]>0?geff(l):1);tau[3+6*l]=u;ru[(rn-1)%RN][l]=cl(u,-180,180);}
  double D[]={st,tp,vc,yd,com[0],com[1],com[2],vcom[0],vcom[1],rx-dx,ry-dy,nx,ny,cx,cy,pf[0][0],pf[0][1],pf[0][2],pf[1][0],pf[1][1],pf[1][2],sp[0],sp[1],zr,fout[0][2],fout[1][2]+toe*.5,asin(cl(-Rf[st][2][0],-1,1)),asin(cl(Rf[st][2][1],-1,1)),vf[st][0],vf[st][1]};
  memcpy(dbg,D,sizeof D);for(int i=0;i<6;i++)dbg[32+i]=bi[i];dbg[38]=bint;dbg[40]=gk[0];dbg[41]=gk[1];dbg[39]=dreach;dbg[30]=om*om*(com[0]-cop[0])+ksw*sa[0];dbg[31]=om*om*(com[1]-cop[1])+ksw*sa[1];
}
void getj(double*o){memcpy(o,Jf,sizeof Jf);}
