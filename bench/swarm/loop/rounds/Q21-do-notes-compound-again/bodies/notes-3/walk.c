#include <math.h>
#include <string.h>
#define NV 18
#define G 9.81
typedef double V3[3]; typedef double M3[3][3];
static const double TL[12]={90,140,180,180,110,80,90,140,180,180,110,80};
double P[64]; /* tunable parameters, set from python */
enum{ P_V,P_T,P_W,P_Z,P_CLR,P_LEAN,P_COMZ,P_MT,P_IXX,P_IYY,P_IZZ,P_COMX,P_KPO,P_KDO,P_KPZ,P_KDZ,P_KPS,P_KDS,P_RMAX,P_ACC,P_CX,P_CXF,P_CXB,P_CY,P_VTURN,P_MZ,P_ALAT,P_SLOWK,P_ADAPT,P_ZEND,P_LEANA,P_KPY,P_KDY,P_ALF,P_LEAK,P_RACC,P_KFLAT,P_E0,P_E1,P_VADD,P_LYM,P_PLO,P_PHI,P_VP,P_VWK,P_ZWK,P_KPIT,P_PIT0};
static void cross(const V3 a,const V3 b,V3 c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(M3 R,const V3 v,V3 o){V3 t;for(int i=0;i<3;i++)t[i]=R[i][0]*v[0]+R[i][1]*v[1]+R[i][2]*v[2];memcpy(o,t,24);}
static void mm(M3 A,M3 B,M3 C){M3 T;for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,T,72);}
static void rot(int ax,double a,M3 R){double c=cos(a),s=sin(a);memset(R,0,72);R[ax][ax]=1;int i=(ax+1)%3,j=(ax+2)%3;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static double clip(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}

/* ---------- model ---------- */
static double Mq[NV][NV],h[NV],dmass=0;
static M3 Rf[2];           /* foot rotation */
static V3 pf[2],vf[2],wf[2],af[2],alf[2]; /* sole reference point */
static double Jf[2][6][NV];
static V3 com,Lc; static double mtot; static V3 vcom, hipP[2], ankP[2];
static void addbody(double m,V3 Id,M3 R,V3 c,V3 vc,V3 w,V3 ac,V3 al,V3 p0,int n,V3*ax,V3*o,int j0){
  double Jv[3][NV]={{0}},Jw[3][NV]={{0}};
  V3 r;for(int i=0;i<3;i++){r[i]=c[i]-p0[i];Jv[i][i]=1;Jw[i][3+i]=1;}
  Jv[0][4]=r[2];Jv[0][5]=-r[1];Jv[1][3]=-r[2];Jv[1][5]=r[0];Jv[2][3]=r[1];Jv[2][4]=-r[0];
  for(int k=0;k<n;k++){V3 d,t;for(int i=0;i<3;i++)d[i]=c[i]-o[k][i];cross(ax[k],d,t);for(int i=0;i<3;i++){Jv[i][6+j0+k]=t[i];Jw[i][6+j0+k]=ax[k][i];}}
  M3 I;for(int i=0;i<3;i++)for(int j=0;j<3;j++){I[i][j]=0;for(int k=0;k<3;k++)I[i][j]+=R[i][k]*Id[k]*R[j][k];}
  V3 Iw,wI,Ia,n3,F;mv(I,w,Iw);cross(w,Iw,wI);mv(I,al,Ia);
  for(int i=0;i<3;i++){n3[i]=Ia[i]+wI[i];F[i]=m*(ac[i]+(i==2?G:0));}
  double IJ[3][NV];for(int i=0;i<3;i++)for(int j=0;j<NV;j++)IJ[i][j]=I[i][0]*Jw[0][j]+I[i][1]*Jw[1][j]+I[i][2]*Jw[2][j];
  for(int a=0;a<NV;a++){for(int b=0;b<NV;b++)for(int i=0;i<3;i++)Mq[a][b]+=m*Jv[i][a]*Jv[i][b]+Jw[i][a]*IJ[i][b];
    for(int i=0;i<3;i++)h[a]+=Jv[i][a]*F[i]+Jw[i][a]*n3[i];}
  V3 l;V3 mvv={m*vc[0],m*vc[1],m*vc[2]};cross(c,mvv,l);for(int i=0;i<3;i++){com[i]+=m*c[i];vcom[i]+=m*vc[i];Lc[i]+=l[i]+Iw[i];}mtot+=m;
}
static void kin(const V3 p,const V3 d,V3 v,V3 w,V3 a,V3 al,V3 vo,V3 ao){V3 t,u;cross(w,d,t);cross(w,t,u);V3 s;cross(al,d,s);for(int i=0;i<3;i++){vo[i]=v[i]+t[i];ao[i]=a[i]+s[i]+u[i];}}
static void model(V3 p,V3 v,M3 R,V3 w,double*q,double*dq){
  memset(Mq,0,sizeof Mq);memset(h,0,sizeof h);memset(com,0,24);memset(vcom,0,24);memset(Lc,0,24);mtot=0;
  V3 z0={0,0,0};
  {V3 c={P[P_COMX],0,P[P_COMZ]},d,cw,vc,ac;mv(R,c,d);for(int i=0;i<3;i++)cw[i]=p[i]+d[i];kin(p,d,v,w,z0,z0,vc,ac);
   double s=(P[P_MT]+dmass)/P[P_MT];V3 I={P[P_IXX]*s,P[P_IYY]*s,P[P_IZZ]*s};addbody(P[P_MT]+dmass,I,R,cw,vc,w,ac,z0,p,0,0,0,0);}
  static const int AX[6]={2,0,1,1,1,0};
  for(int l=0;l<2;l++){
    V3 ax[6],o[6];M3 Rc;memcpy(Rc,R,72);V3 d0={0,l?-0.105:0.105,-0.06},d,pc,vc,ac,wc,al={0,0,0};memcpy(wc,w,24);
    mv(R,d0,d);kin(p,d,v,w,z0,z0,vc,ac);for(int i=0;i<3;i++)pc[i]=p[i]+d[i];memcpy(hipP[l],pc,24);
    for(int k=0;k<6;k++){
      if(k==3||k==4){V3 dd={0,0,-0.4};V3 vn,an;mv(Rc,dd,d);kin(pc,d,vc,wc,ac,al,vn,an);for(int i=0;i<3;i++)pc[i]+=d[i];memcpy(vc,vn,24);memcpy(ac,an,24);}
      for(int i=0;i<3;i++){ax[k][i]=Rc[i][AX[k]];o[k][i]=pc[i];}
      V3 t,ad;for(int i=0;i<3;i++)ad[i]=ax[k][i]*dq[l*6+k];cross(wc,ad,t);for(int i=0;i<3;i++){al[i]+=t[i];wc[i]+=ad[i];}
      M3 Rj;rot(AX[k],q[l*6+k],Rj);mm(Rc,Rj,Rc);
      if(k==2||k==3||k==5){V3 cl={k==5?0.035:0,0,k==5?-0.03:-0.2},cw,vv,aa;V3 I;double m;
        if(k==2){m=4.5;I[0]=I[1]=.065;I[2]=.01;}else if(k==3){m=3;I[0]=I[1]=.042;I[2]=.005;}else{m=1.2;I[0]=.002;I[1]=.006;I[2]=.0065;}
        mv(Rc,cl,d);kin(pc,d,vc,wc,ac,al,vv,aa);for(int i=0;i<3;i++)cw[i]=pc[i]+d[i];
        addbody(m,I,Rc,cw,vv,wc,aa,al,p,k+1,ax,o,l*6);}
    }
    memcpy(ankP[l],pc,24);
    V3 cl={P[P_CX],0,-0.06};mv(Rc,cl,d);kin(pc,d,vc,wc,ac,al,vf[l],af[l]);for(int i=0;i<3;i++){pf[l][i]=pc[i]+d[i];wf[l][i]=wc[i];alf[l][i]=al[i];}
    memcpy(Rf[l],Rc,72);memset(Jf[l],0,sizeof Jf[l]);
    V3 r;for(int i=0;i<3;i++){r[i]=pf[l][i]-p[i];Jf[l][i][i]=1;Jf[l][3+i][3+i]=1;}
    double(*J)[NV]=Jf[l];J[0][4]=r[2];J[0][5]=-r[1];J[1][3]=-r[2];J[1][5]=r[0];J[2][3]=r[1];J[2][4]=-r[0];
    for(int k=0;k<6;k++){V3 dd,t;for(int i=0;i<3;i++)dd[i]=pf[l][i]-o[k][i];cross(ax[k],dd,t);for(int i=0;i<3;i++){J[i][6+l*6+k]=t[i];J[3+i][6+l*6+k]=ax[k][i];}}
  }
  for(int i=6;i<NV;i++)Mq[i][i]+=0.08;
  for(int i=0;i<3;i++){com[i]/=mtot;vcom[i]/=mtot;}
}
static int solve(int n,double A[24][25]){
  for(int c=0;c<n;c++){int b=c;for(int r=c+1;r<n;r++)if(fabs(A[r][c])>fabs(A[b][c]))b=r;
    if(fabs(A[b][c])<1e-10)return 0;
    if(b!=c)for(int j=c;j<=n;j++){double t=A[b][j];A[b][j]=A[c][j];A[c][j]=t;}
    for(int r=c+1;r<n;r++){double f=A[r][c]/A[c][c];if(f!=0)for(int j=c;j<=n;j++)A[r][j]-=f*A[c][j];}}
  for(int c=n-1;c>=0;c--){double s=A[c][n];for(int j=c+1;j<n;j++)s-=A[c][j]*A[j][n];A[c][n]=s/A[c][c];}
  return 1;}
/* ---------- controller state ---------- */
static int inited=0,st; static double ts,Tc,head,rate,vref,tup; static V3 rp,rv,ra; static double psi0sw,yawsw,z0sw;
static double kn[2]={1,1},sf[2],Tm; static int nst[2]; static double vz0,Iacc,ta; static int nsteps;
static double tgt[2],lo[2]; static int fresh; static double wj,wv; static double bias[2],est[2]; static int estok=0; static double resf[2]; static int lastdown=1; static double tcl;
static double tpit=0,tpert=0,pitf=0,cop[2],vadd=.1; static double xi[2];
void reset_all(void){inited=0;estok=0;kn[0]=kn[1]=1;dmass=0;bias[0]=bias[1]=0;sf[0]=sf[1]=0;nst[0]=nst[1]=0;}
static void startstep(int s,double T){
  st=s;ts=0;Tc=T;int w=1-s;for(int i=0;i<3;i++){rp[i]=pf[w][i];rv[i]=vf[w][i];ra[i]=0;}
  lo[0]=rp[0];lo[1]=rp[1];fresh=1;rv[0]*=.5;rv[1]*=.5;rv[2]=0;z0sw=pf[w][2];yawsw=atan2(Rf[w][1][0],Rf[w][0][0]);psi0sw=yawsw;tcl=-1;
}
/* s: x y z vx vy vz r p y wx wy wz q12 dq12 cL cR gx gy dt */
void step(const double*s,double*u,double*dbg){
  double dt=clip(s[40],0.0005,0.02); V3 p={s[0],s[1],s[2]},v={s[3],s[4],s[5]};
  double q[12],dq[12];memcpy(q,s+12,96);memcpy(dq,s+24,96);
  /* tilt estimate */
  double cr,sr;
  if(!estok){if(!inited&&nsteps==0){bias[0]=bias[1]=0;}est[0]=s[6]-bias[0];est[1]=s[7]-bias[1];estok=1;resf[0]=resf[1]=0;}
  else{cr=cos(est[0]);sr=sin(est[0]);double tp=tan(clip(est[1],-1.2,1.2));
    double dr=s[9]+(s[10]*sr+s[11]*cr)*tp,dp=s[10]*cr-s[11]*sr;est[0]+=dr*dt;est[1]+=dp*dt;
    for(int i=0;i<2;i++){double r=s[6+i]-bias[i]-est[i];resf[i]+=.12*(r-resf[i]);est[i]+=.008*r;}
    static double rq[2];static int cnt=0;for(int i=0;i<2;i++){double r=s[6+i]-bias[i]-est[i];rq[i]+=.35*(r-rq[i]);}
    if(fabs(resf[0])>.02||fabs(resf[1])>.02){if(++cnt>8){for(int i=0;i<2;i++){bias[i]+=rq[i];rq[i]=resf[i]=0;}cnt=0;}}else cnt=0;
  }
  M3 A,B,R;rot(2,s[8],R);rot(1,est[1],A);rot(0,est[0],B);mm(R,A,R);mm(R,B,R);
  V3 wb={s[9],s[10],s[11]},w;mv(R,wb,w);
  model(p,v,R,w,q,dq);
  /* the stance foot is flat in mid-stance: slow correction of tilt */
  if(inited&&ts>.11&&ts<.19&&tup>.8){double f1=Rf[st][2][0],f2=Rf[st][2][1],k=P[P_KFLAT];
    if(fabs(f1)<.06&&fabs(f2)<.06&&hypot(vf[st][0],vf[st][1])<.35){double ch=cos(s[8]),sh=sin(s[8]);double fy=atan2(Rf[st][1][0],Rf[st][0][0])-s[8];
      double dp=-(cos(fy)*f1-sin(fy)*f2),dr=sin(fy)*f1+cos(fy)*f2;(void)ch;(void)sh;est[0]-=k*dr;bias[0]+=k*dr;est[1]-=k*dp;bias[1]+=k*dp;}}
  double bear=atan2(s[39]-p[1],s[38]-p[0]),dist=hypot(s[39]-p[1],s[38]-p[0]);
  if(!inited){inited=1;tpert=0;tpit=0;pitf=0;head=s[8];vadd=.1;rate=0;vref=0;tup=0;nsteps=0;double e=wrap(bear-head);startstep(e>0?1:0,.2);Iacc=0;ta=0;vz0=v[2];}
  tup+=dt;ts+=dt;
  double T=P[P_T];
  /* steering */
  double e=wrap(bear-head);
  double rlim=fmin(P[P_RMAX],P[P_ALAT]/fmax(vref,.3))*clip(tup/1.2,0,1);
  if(tpert>0){tpert-=dt;rlim*=.35;}
  double rd=clip(e*2.5,-rlim,rlim);rate+=clip(rd-rate,-P[P_RACC]*dt,P[P_RACC]*dt);head=wrap(head+rate*dt);
  double ea=fabs(e);double vt=P[P_V]*(1-P[P_VTURN]*clip((ea-P[P_E0])/P[P_E1],0,1));
  if(dist<2.2&&ea>.5)vt=fmin(vt,P[P_V]*(1-1.3*P[P_VTURN]*clip((ea-.3)/.9,0,1)));
  double kk=fmax(kn[0],kn[1]);vt=fmin(vt,P[P_V]-P[P_SLOWK]*clip(kk-1.25,0,1));
  if(tpert>0)vt=fmin(vt,P[P_VP]);
  else if(tup>3){vadd=clip(vadd+.12*dt*(vt-(v[0]*cos(head)+v[1]*sin(head))),0,P[P_VADD]+(kk>1.4?P[P_VWK]:0));}
  vt+=vadd*vt/P[P_V];
  if(ea>1.1)vt=fmin(vt,.95);
  pitf+=clip(dt/.25,0,1)*(est[1]-pitf);
  if(tup>2.5){vt-=P[P_KPIT]*clip(pitf-P[P_PIT0],0,.15);if(est[1]>.34)tpit=.4;if(tpit>0){tpit-=dt;vt=fmin(vt,1.7);}}
  vref+=clip(vt-vref,-(tpert<=0&&ea<.1?1.2:2)*dt,(ea>.8?.6:1)*(tup>3&&vref>1.5?.8:P[P_ACC])*dt);
  /* contact switch */
  int sw=1-st;
  if((ts>.6*Tc&&s[36+sw]>.5)||ts>Tc+.15){
    /* force-shortfall bookkeeping for the stance leg that ends */
    if(ta>.08&&tup>1.0){double d=clip((Iacc-(v[2]-vz0))/ta,-6,6);sf[st]=d;nst[st]++;
      if(P[P_ADAPT]>0&&nst[0]>1&&nst[1]>1){double a=sf[0],b=sf[1],c=0;if(a>0&&b>0)c=fmin(a,b);if(a<0&&b<0)c=fmax(a,b);
        dmass=clip(dmass+.25*P[P_ADAPT]*c*mtot/G,-3,25);double x=sf[st]-c;double ko=kn[st];kn[st]=clip(kn[st]*(1+(x>2?.16:.09)*P[P_ADAPT]*x),.95,2.4);if(kn[st]>1.25&&kn[st]>ko*1.15)tpert=fmax(tpert,1.0);}}
    startstep(sw,T);nsteps++;Iacc=0;ta=0;sw=1-st;}
  if(ts>.05){if(ta==0)vz0=v[2];ta+=dt;}
  /* capture point (from angular momentum about the stance point) */
  double*c=pf[st];double H=com[2]-0.0,wn=sqrt(G/H);
  V3 r={c[0],c[1],0},mvv={mtot*vcom[0],mtot*vcom[1],mtot*vcom[2]},t;cross(r,mvv,t);
  double Lx=Lc[0]-t[0],Ly=Lc[1]-t[1];
  xi[0]=com[0]+Ly/(mtot*H*wn);xi[1]=com[1]-Lx/(mtot*H*wn);
  double tr=fmax(Tc-ts,0.0);double sg=st==0?1:-1; /* left stance +1 */
  double W=P[P_W];double psiL=head+rate*tr;
  /* planned displacements */
  double sc[2],b[2]={0,0};{double y=head+rate*(tr-T*.5);sc[0]=cos(y)*vref*T+sin(y)*sg*W;sc[1]=sin(y)*vref*T-cos(y)*sg*W;}
  double sg2=-sg,ex=exp(-wn*T),f=ex;for(int j=0;j<8;j++){double y=psiL+rate*T*(j+.5);b[0]+=f*(cos(y)*vref*T+sin(y)*sg2*W);b[1]+=f*(sin(y)*vref*T-cos(y)*sg2*W);sg2=-sg2;f*=ex;}
  double tq=fmax(tr,.08),E=exp(wn*tq);
  double pd[2];for(int i=0;i<2;i++)pd[i]=(c[i]+sc[i]+b[i]-xi[i]*E)/(1-E)-c[i];
  double fy=atan2(Rf[st][1][0],Rf[st][0][0]),cf=cos(fy),snf=sin(fy);
  double px=clip(cf*pd[0]+snf*pd[1],-P[P_CXB],P[P_CXF]),py=clip(-snf*pd[0]+cf*pd[1],-P[P_CY],P[P_CY]);
  double al=ts<dt*1.5?1:clip(dt/.008,0,1);cop[0]+=al*(cf*px-snf*py-cop[0]);cop[1]+=al*(snf*px+cf*py-cop[1]);
  double E2=exp(wn*tr);double land[2];
  for(int i=0;i<2;i++)land[i]=c[i]+cop[i]+(xi[i]-c[i]-cop[i])*E2-b[i];
  /* keep the foothold on its side and in reach */
  double ch=cos(psiL),sh=sin(psiL);double dx=land[0]-c[0],dy=land[1]-c[1];double lx=ch*dx+sh*dy,ly=(-sh*dx+ch*dy)*(-sg);
  double hx=ch*(hipP[sw][0]+v[0]*tr-c[0])+sh*(hipP[sw][1]+v[1]*tr-c[1]);
  double lyr=ly;  if(tup>2&&ts>.06&&tr>.03&&(lyr<P[P_PLO]||lyr>P[P_PHI]))tpert=fmax(tpert,.6);
  if(tup>2&&(fabs(wrap(s[8]-head))>.6||fabs(est[0])>.13))tpert=fmax(tpert,.7);lx=clip(lx,hx-.50,hx+.42);
  ly=clip(ly,lx>.3&&(lyr<P[P_PLO]||tpert>0)?P[P_LYM]:.125,.55);
  dx=ch*lx-sh*ly*(-sg);dy=sh*lx+ch*ly*(-sg);
  if(tr>.03||tcl<0){tgt[0]=c[0]+dx;tgt[1]=c[1]+dy;tcl=1;}
  /* swing reference */
  double tt=fmax(tr,.035);
  if(fresh){fresh=0;for(int i=0;i<2;i++)ra[i]=P[P_ALF]*(tgt[i]-lo[i])/(Tc*Tc);}
  if(tr>.004)for(int i=0;i<2;i++){double a1=-P[P_ALF]*(tgt[i]-lo[i])/(Tc*Tc);double j=60/(tt*tt*tt)*(tgt[i]-rp[i])-36/(tt*tt)*rv[i]-9/tt*ra[i]+3/tt*a1;ra[i]=clip(ra[i]+j*dt,-160,160);rv[i]+=ra[i]*dt;rp[i]+=rv[i]*dt;}
  else for(int i=0;i<2;i++){ra[i]=0;rv[i]*=.9;}
  double sz=ts/Tc;double zr,zv,za;
  {double S[3];for(int k=0;k<3;k++){double x=clip(sz+(k-1)*.01,0,1);double y=pow(x,.85);double b4=pow(4*y*(1-y),1.5);double m5=x*x*x*(10-15*x+6*x*x);
      S[k]=z0sw*(1-m5)+P[P_CLR]*b4+P[P_ZEND]*m5;}
    zr=S[1];zv=(S[2]-S[0])/(.02*Tc);za=(S[2]-2*S[1]+S[0])/(.0001*Tc*Tc);if(sz>=.99){zv=-.45;za=0;zr=P[P_ZEND]-.45*(ts-.99*Tc);}}
  double yf=head+rate*(tr+.5*T);double m5=clip(sz,0,1);double dm5=30*m5*m5*(1-m5)*(1-m5)/Tc;m5=m5*m5*m5*(10-15*m5+6*m5*m5);
  double dyw=wrap(yf-psi0sw),yr=psi0sw+dyw*m5,yrd=dyw*dm5;
  /* accelerations wanted */
  double kp=P[P_KPO],kd=P[P_KDO];
  V3 abase,asw,aswr;
  double lean=P[P_LEAN]*clip(vref/1.8,0,1);
  M3 Rd,X;rot(2,head,Rd);rot(1,lean,A);mm(Rd,A,Rd);
  V3 er={0,0,0};for(int k=0;k<3;k++){V3 a1={R[0][k],R[1][k],R[2][k]},a2={Rd[0][k],Rd[1][k],Rd[2][k]};cross(a1,a2,t);for(int i=0;i<3;i++)er[i]+=.5*t[i];}
  for(int i=0;i<3;i++)abase[i]=i<2?clip(kp*er[i]-kd*w[i],-60,60):clip(P[P_KPY]*er[i]+P[P_KDY]*(rate-w[i]),-60,60);
  double dh=hypot(hipP[st][0]-ankP[st][0],hipP[st][1]-ankP[st][1]);
  double zt=fmin(P[P_Z]+(kn[st]>1.4?P[P_ZWK]:0),sqrt(fmax(.785*.785-dh*dh,.3))+.12);
  double azb=clip(P[P_KPZ]*(zt-p[2])-P[P_KDZ]*v[2],-7,10);
  for(int i=0;i<3;i++)asw[i]=i<2?ra[i]+P[P_KPS]*(rp[i]-pf[sw][i])+P[P_KDS]*(rv[i]-vf[sw][i]):za+P[P_KPS]*(zr-pf[sw][2])+P[P_KDS]*(zv-vf[sw][2]);
  rot(2,yr,X);V3 e2={0,0,0};for(int k=0;k<3;k++){V3 a1={Rf[sw][0][k],Rf[sw][1][k],Rf[sw][2][k]},a2={X[0][k],X[1][k],X[2][k]};cross(a1,a2,t);for(int i=0;i<3;i++)e2[i]+=.5*t[i];}
  for(int i=0;i<3;i++)aswr[i]=P[P_KPS]*e2[i]+P[P_KDS]*((i==2?yrd:0)-wf[sw][i]);
  /* whole-body solve */
  double tau[12],scl=1,mzl=0;int useMz=0,nsat=0;double lim[6]={0},hipl=0,knl=0;double Y[24];double Fz=0;
  for(int it=0;it<7;it++){
    double K[24][25];memset(K,0,sizeof K);int n=0;
    for(int i=0;i<6;i++,n++){for(int j=0;j<NV;j++)K[n][j]=Mq[i][j];for(int j=0;j<6;j++)K[n][NV+j]=-Jf[st][j][i];K[n][24]=-h[i];}
    for(int i=0;i<6;i++,n++){for(int j=0;j<NV;j++)K[n][j]=Jf[st][i][j];K[n][24]=i<3?-af[st][i]-15*vf[st][i]:-alf[st][i-3]-15*wf[st][i-3];}
    /* swing, damped least squares */
    {double (*J)[NV]=Jf[sw];double rhs[6];for(int i=0;i<3;i++){rhs[i]=scl*asw[i]-af[sw][i];rhs[3+i]=scl*aswr[i]-alf[sw][i];}
     double wt[6]={1,1,3,.03,.03,.03};
     for(int a=0;a<6;a++,n++){int ja=6+sw*6+a;
       if(lim[a]!=0){for(int j=0;j<NV;j++)K[n][j]=Mq[ja][j];for(int j=0;j<6;j++)K[n][NV+j]=-Jf[st][j][ja];K[n][24]=lim[a]-h[ja]-1.8*dq[ja-6];continue;}
       for(int j=0;j<NV;j++){double q1=0;for(int i=0;i<6;i++)q1+=J[i][ja]*wt[i]*J[i][j];K[n][j]=q1;}
       K[n][ja]+=1e-4;double q1=0;for(int i=0;i<6;i++)q1+=J[i][ja]*wt[i]*rhs[i];K[n][24]=q1;}}
    double ca=cos(head),sa=sin(head);K[n][3]=ca;K[n][4]=sa;K[n++][24]=ca*abase[0]+sa*abase[1];
    #define LIMROW(ja,L) {for(int j=0;j<NV;j++)K[n][j]=Mq[ja][j];for(int j=0;j<6;j++)K[n][NV+j]=-Jf[st][j][ja];K[n][24]=(L)-h[ja]-1.8*dq[(ja)-6];n++;}
    if(hipl!=0)LIMROW(6+st*6+2,hipl) else {K[n][3]=-sa;K[n][4]=ca;K[n++][24]=-sa*abase[0]+ca*abase[1];}
    if(useMz){K[n][23]=1;K[n++][24]=mzl;}else{K[n][5]=1;K[n++][24]=abase[2];}
    if(knl!=0)LIMROW(6+st*6+3,knl) else {K[n][2]=1;K[n++][24]=azb;}
    K[n][NV+4]=1;K[n][NV+2]=cop[0];K[n++][24]=0;
    K[n][NV+3]=1;K[n][NV+2]=-cop[1];K[n++][24]=0;
    if(!solve(24,K)){break;}
    for(int i=0;i<24;i++)Y[i]=K[i][24];Fz=Y[20];
    if(!useMz&&fabs(Y[23])>P[P_MZ]*fmax(Fz,50)){useMz=1;mzl=copysign(P[P_MZ]*fmax(Fz,50),Y[23]);it--;continue;}
    double worst=0;int wi=-1;for(int j=0;j<12;j++){double x=h[6+j]+1.8*dq[j];for(int k=0;k<NV;k++)x+=Mq[6+j][k]*Y[k];for(int k=0;k<6;k++)x-=Jf[st][k][6+j]*Y[NV+k];
      tau[j]=x;double g=(j%6==3)?kn[j/6]:1;double z=fabs(x*g)/TL[j];if(j/6==sw&&z>worst){worst=z;wi=j;}}
    if(it==0){wj=wi;wv=worst;}
    int more=0;double kl=TL[3]/fmax(kn[st],1);
    if(hipl==0&&fabs(tau[st*6+2])>TL[2]*1.001){hipl=copysign(TL[2],tau[st*6+2]);more=1;}
    if(knl==0&&fabs(tau[st*6+3])>kl*1.001){knl=copysign(kl,tau[st*6+3]);more=1;}
    if((worst<=1.001&&!more)||it==6)break;for(int a=0;a<6;a++){int j=sw*6+a;if(lim[a]==0&&fabs(tau[j])>TL[j]*1.001){lim[a]=copysign(TL[j],tau[j]);nsat++;}}
    scl=1;
  }
  if(nsat){double k=clip(dt/.03,0,1)*P[P_LEAK];for(int i=0;i<2;i++){rp[i]+=k*(pf[sw][i]-rp[i]);rv[i]+=k*(vf[sw][i]-rv[i]);}}
  if(ts>.05)Iacc+=Y[2]*dt;
  for(int j=0;j<12;j++){double x=tau[j];if(j%6==3&&j/6==st)x*=kn[j/6];
    /* soft joint stop for the knees */
    if(j%6==3&&q[j]<.08)x+=(.08-q[j])*400;
    u[j]=clip(x/TL[j],-1,1);if(u[j]!=u[j])u[j]=0;}
  double D[]={st,ts,p[2],est[0],est[1],wrap(s[8]-head),head,rate,vref,cf*(xi[0]-c[0])+snf*(xi[1]-c[1]),-snf*(xi[0]-c[0])+cf*(xi[1]-c[1]),px,py,lx,lyr,Fz,Y[23],kn[0],kn[1],dmass,bias[0],bias[1],sf[0],sf[1],1-nsat*.1,v[0]*cos(head)+v[1]*sin(head),v[2],Rf[st][2][0],Rf[st][2][1],pf[st][2],Rf[sw][2][0],pf[sw][2],zr,hypot(rp[0]-pf[sw][0],rp[1]-pf[sw][1]),hypot(vf[st][0],vf[st][1]),e,(hipl!=0)+2*(knl!=0),wv,w[0],w[1],Y[3],Y[4],Y[2]};
  memcpy(dbg,D,sizeof D);
}
void fallen(void){inited=0;estok=0;nsteps=1;}
