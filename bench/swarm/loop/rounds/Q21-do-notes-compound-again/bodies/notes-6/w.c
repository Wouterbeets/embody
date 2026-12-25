#include <math.h>
#include <string.h>
#define N 30
#define G 9.81
typedef double D;
enum{P_T,P_H,P_W,P_CLR,P_KPO,P_KDO,P_KPZ,P_KDZ,P_KPS,P_KDS,P_KPF,P_KDF,P_MB,P_CZ,P_IXX,P_IYY,P_IZZ,P_CX,P_KCOP,P_COPX,P_MU,P_MZ,P_TDZ,P_SEND,P_KV,P_FPITCH,P_ZLEAD,P_MINL,P_NP=40};
static D par[P_NP];
void setpar(const D*p){memcpy(par,p,sizeof par);}
static void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const D R[9],const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];memcpy(o,t,sizeof t);}
static void mm(const D*A,const D*B,D*C){D t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,t,sizeof t);}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);R[0]=R[4]=R[8]=1;
 if(ax==0){R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}else if(ax==1){R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
/* kinematics results */
static D M[18][18],h[18],Jf[2][6][18],af[2][6],pf[2][3],Rf[2][9],vf[2][6],com[3],mom[3],Mtot,Rb[9],wb[3],Lo[3];
static const int ax[6]={2,0,1,1,1,0};
static const D LIM[6]={90,140,180,180,110,80};
static D V[18];
static void addbody(D m,const D*I3,const D*R,const D*p,const D*w,const D*al,const D*ac,D J[6][18]){
 /* p com; J rows 0-2 lin,3-5 ang; ac bias accel (no gravity) */
 D I[9],t[9],Rt[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){Rt[3*i+j]=R[3*j+i];t[3*i+j]=R[3*i+j]*I3[j];}mm(t,Rt,I);
 D IJ[3][18];for(int i=0;i<3;i++)for(int k=0;k<18;k++)IJ[i][k]=I[3*i]*J[3][k]+I[3*i+1]*J[4][k]+I[3*i+2]*J[5][k];
 for(int a=0;a<18;a++)for(int b=0;b<18;b++){D s=0;for(int i=0;i<3;i++)s+=m*J[i][a]*J[i][b]+J[3+i][a]*IJ[i][b];M[a][b]+=s;}
 D F[3]={m*ac[0],m*ac[1],m*(ac[2]+G)},Iw[3],n[3],g[3];mv(I,w,Iw);cross(w,Iw,g);mv(I,al,n);for(int i=0;i<3;i++)n[i]+=g[i];
 for(int a=0;a<18;a++){D s=0;for(int i=0;i<3;i++)s+=J[i][a]*F[i]+J[3+i][a]*n[i];h[a]+=s;}
 D v[3]={0,0,0};for(int i=0;i<3;i++)for(int k=0;k<18;k++)v[i]+=J[i][k]*V[k];
 D l[3];cross(p,v,l);for(int i=0;i<3;i++){com[i]+=m*p[i];mom[i]+=m*v[i];Lo[i]+=l[i]*m+Iw[i];}Mtot+=m;}
void kin(const D*pos,const D*vel,const D*rpy,const D*gyro,const D*q,const D*dq){
 D A[9],B[9],C[9];rot(2,rpy[2],A);rot(1,rpy[1],B);rot(0,rpy[0],C);mm(A,B,Rb);mm(Rb,C,Rb);mv(Rb,gyro,wb);
 memset(M,0,sizeof M);memset(h,0,sizeof h);memset(com,0,24);memset(mom,0,24);memset(Lo,0,24);Mtot=0;
 for(int i=0;i<3;i++){V[i]=vel[i];V[3+i]=wb[i];}for(int i=0;i<12;i++)V[6+i]=dq[i];
 D z3[3]={0,0,0};
 #define JB(J,P) memset(J,0,sizeof J);for(int i=0;i<3;i++){J[i][i]=1;J[3+i][3+i]=1;}{D r[3]={P[0]-pos[0],P[1]-pos[1],P[2]-pos[2]};J[0][4]=r[2];J[0][5]=-r[1];J[1][3]=-r[2];J[1][5]=r[0];J[2][3]=r[1];J[2][4]=-r[0];}
 {D c[3]={par[P_CX],0,par[P_CZ]},P[3],ac[3],J[6][18];mv(Rb,c,P);cross(wb,P,ac);cross(wb,ac,ac);for(int i=0;i<3;i++)P[i]+=pos[i];JB(J,P);D I[3]={par[P_IXX],par[P_IYY],par[P_IZZ]};addbody(par[P_MB],I,Rb,P,wb,z3,ac,J);}
 for(int s=0;s<2;s++){D R[9],p[3],w[3],al[3]={0,0,0},a[3],o[3]={0,s?-0.105:0.105,-0.061},r[3],axw[6][3],pj[6][3];
  memcpy(R,Rb,72);memcpy(w,wb,24);mv(R,o,r);cross(w,r,a);cross(w,a,a);for(int i=0;i<3;i++)p[i]=pos[i]+r[i];
  for(int j=0;j<6;j++){D e[3]={0,0,0},Q[9],t[3];e[ax[j]]=1;mv(R,e,axw[j]);memcpy(pj[j],p,24);D qd=dq[6*s+j];
   cross(w,axw[j],t);for(int i=0;i<3;i++){al[i]+=t[i]*qd;w[i]+=axw[j][i]*qd;}rot(ax[j],q[6*s+j],Q);mm(R,Q,R);
   D m=0,cl[3]={0,0,0},I[3];if(j==2){m=4.5;cl[2]=-.2;I[0]=I[1]=.065;I[2]=.01;}if(j==3){m=3;cl[2]=-.2;I[0]=I[1]=.043;I[2]=.005;}if(j==5){m=1.2;cl[0]=.035;cl[2]=-.03;I[0]=.0016;I[1]=.0057;I[2]=.0065;}
   for(int pass=0;pass<2;pass++){D pt[3],P[3],ac[3],u[3];int foot=0;
    if(pass==0){if(m==0)continue;memcpy(pt,cl,24);}else{if(j!=5)continue;foot=1;pt[0]=pt[1]=0;pt[2]=-.06;}
    mv(R,pt,r);cross(al,r,ac);cross(w,r,u);cross(w,u,u);for(int i=0;i<3;i++){P[i]=p[i]+r[i];ac[i]+=a[i]+u[i];}
    D J[6][18];JB(J,P);for(int k=0;k<=j;k++){D d[3]={P[0]-pj[k][0],P[1]-pj[k][1],P[2]-pj[k][2]},c[3];cross(axw[k],d,c);for(int i=0;i<3;i++){J[i][6+6*s+k]=c[i];J[3+i][6+6*s+k]=axw[k][i];}}
    if(!foot)addbody(m,I,R,P,w,al,ac,J);else{memcpy(Jf[s],J,sizeof J);memcpy(pf[s],P,24);memcpy(Rf[s],R,72);for(int i=0;i<3;i++){af[s][i]=ac[i];af[s][3+i]=al[i];}for(int i=0;i<6;i++){vf[s][i]=0;for(int k=0;k<18;k++)vf[s][i]+=J[i][k]*V[k];}}
   }
   if(j==2||j==3){D l[3]={0,0,-.4},u[3],v[3];mv(R,l,r);cross(al,r,v);cross(w,r,u);cross(w,u,u);for(int i=0;i<3;i++){p[i]+=r[i];a[i]+=v[i]+u[i];}}
  }}
 for(int i=0;i<12;i++)M[6+i][6+i]+=.08;
 for(int i=0;i<3;i++){com[i]/=Mtot;}
}
/* weighted LS */
static D A_[N][N],b_[N];
static void row(D w,const D*c,D r){for(int i=0;i<N;i++)if(c[i]!=0){D t=w*c[i];b_[i]+=t*r;for(int j=0;j<=i;j++)A_[i][j]+=t*c[j];}}
static void solve(D*x){static D L[N][N];D y[N];for(int i=0;i<N;i++){D s=b_[i];for(int j=0;j<=i;j++){D t=A_[i][j];for(int k=0;k<j;k++)t-=L[i][k]*L[j][k];if(i==j)L[i][i]=sqrt(t>1e-12?t:1e-12);else L[i][j]=t/L[j][j];}for(int k=0;k<i;k++)s-=L[i][k]*y[k];y[i]=s/L[i][i];}
 for(int i=N-1;i>=0;i--){D s=y[i];for(int k=i+1;k<N;k++)s-=L[k][i]*x[k];x[i]=s/L[i][i];}}
static D clip(D x,D a,D b){return x<a?a:x>b?b:x;}
static void rotvec(const D*R,const D*Rd,D*e){/* world-frame error vee(Rd R^T) */
 D t[9],Rt[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[3*i+j]=R[3*j+i];mm(Rd,Rt,t);e[0]=.5*(t[7]-t[5]);e[1]=.5*(t[2]-t[6]);e[2]=.5*(t[3]-t[1]);}
/* gait state */
static int mode,st;static D rate=1;static D tp,t0,sw0[3],tgt[2],copcmd[2],sw0yaw;static D xw[N];static int nstep;
void reset(){mode=0;tp=0;nstep=0;memset(xw,0,sizeof xw);}
/* cmd: psi, dpsi, v, kneeL gain, kneeR gain, vlat */
/* knee strength: torque the swing knee really gave (inverse dynamics on measured speeds) against the command */
#define LAG 5
static D HV[8][18],HM[8][2][18],Hh[8][2],Hu[8][2];static long hn;static D kn[2],kd[2];
void kreset(int full){hn=0;if(full)for(int a=0;a<2;a++){kn[a]=kd[a]=4000;}}
static void kest(const int*air,const D*dq){long n=hn;int i=n&7;memcpy(HV[i],V,sizeof V);
 for(int a=0;a<2;a++){memcpy(HM[i][a],M[9+6*a],18*8);Hh[i][a]=h[9+6*a]+1.8*dq[3+6*a];}
 if(n>=LAG)for(int a=0;a<2;a++)if(air[a]){int o=(n-LAG)&7;D t=0,u=0;D hm=0;for(int k=0;k<LAG;k++){u+=Hu[(n-LAG+k)&7][a]/LAG;}
   for(int k=0;k<18;k++)t+=.5*(HM[i][a][k]+HM[o][a][k])*(HV[i][k]-HV[o][k])/(LAG*.002);t+=.5*(Hh[i][a]+Hh[o][a]);
   D tc=u*180;if(fabs(t-.75*tc)>70)continue;kn[a]=kn[a]*.996+.004*t*tc*10;kd[a]=kd[a]*.996+.004*tc*tc*10;}
}
int act(const D*pos,const D*vel,const D*rpy,const D*gyro,const D*q,const D*dq,const int*con,const D*cmd,D*out,D*dbg){
 const D dt=.002;kin(pos,vel,rpy,gyro,q,dq);
 D psi=cmd[0],dpsi=cmd[1],v=cmd[2],T=par[P_T];tp+=dt*(mode==1?rate:1);t0+=dt;
 {int air[2];for(int a=0;a<2;a++)air[a]=mode==1&&a!=st&&tp>.03&&tp<.85*T&&!con[a]&&fabs(rpy[0])<.12&&fabs(rpy[1])<.12&&fabs(sin(rpy[2]-psi))<.2;kest(air,dq);}
 D zc=com[2],om=sqrt(G/zc);
 int sw=1-st;
 D cop0=par[P_COPX];
 #define YAW(s) atan2(Rf[s][3],Rf[s][0])
 if(mode==1){ if((con[sw]&&tp>.6*T)||tp>1.4*T||(tp>T&&pf[sw][2]<.015)||(tp>.8*T&&pf[sw][2]<.04&&q[3+6*st]<.35)){st=sw;sw=1-st;tp=0;rate=1;nstep++;memcpy(sw0,pf[sw],24);sw0yaw=YAW(sw);tgt[0]=1e9;} }
 D sp[3]={pf[st][0],pf[st][1],0};
 D Ls[3],t3[3];cross(sp,mom,t3);for(int i=0;i<3;i++)Ls[i]=Lo[i]-t3[i];
 D ve[2]={Ls[1]/(Mtot*zc),-Ls[0]/(Mtot*zc)};
 if(mode==0){ve[0]=mom[0]/Mtot;ve[1]=mom[1]/Mtot;}
 D xi[2]={com[0]+ve[0]/om,com[1]+ve[1]/om};
 D cx=cos(psi),sx=sin(psi);
 D eT=exp(om*T);
 D acom[2]={0,0};D hz=par[P_H]+cmd[8];
 if(mode==0){ if(tp<=dt*1.5){t0=pos[2];st=0;sw=1;}
  D a=clip(tp/.5,0,1);a=a*a*(3-2*a);hz=pos[2];hz=.915+(par[P_H]+cmd[8]-.915)*a;
  D side=.052;D gx=.5*(pf[0][0]+pf[1][0])+cx*.03,gy=.5*(pf[0][1]+pf[1][1])+sx*.03;
  D ty=clip((tp-.15)/.4,0,1);
  D fx=pf[st][0]+cx*.03+sx*side,fy=pf[st][1]+sx*.03-cx*side;
  D rx=gx+(fx-gx)*ty,ry=gy+(fy-gy)*ty;
  D px=xi[0]+1.5*(xi[0]-rx),py=xi[1]+1.5*(xi[1]-ry);
  acom[0]=om*om*(com[0]-px);acom[1]=om*om*(com[1]-py);copcmd[0]=px;copcmd[1]=py;
  if(tp>.6){D d=(xi[0]-fx)*-sx+(xi[1]-fy)*cx;if(fabs(d)<.015||tp>1.2){mode=1;tp=0;rate=1;memcpy(sw0,pf[sw],24);sw0yaw=YAW(sw);tgt[0]=1e9;}}
 }
 D ce0=cos(psi),se0=sin(psi);
 D cy=YAW(st),cf=cos(cy),sf=sin(cy);D px=cop0,py=0;D S=0,S1=0,S2=0,zr=0,zr1=0,zr2=0;D fh[2]={0,0};
 if(mode==1){
  {/* leg length limit: finish the step sooner if the hips would get too far past the standing foot */
   D xr=ce0*(com[0]-pf[st][0])+se0*(com[1]-pf[st][1]),vr=ce0*ve[0]+se0*ve[1],rem=clip(T-tp,0,T),want=1;
   if(rem>.02&&vr>1){D lim=cmd[9],t=rem;for(int k=0;k<12;k++){D x=xr*cosh(om*t)+vr/om*sinh(om*t);if(x<=lim)break;t-=rem/14;}want=clip(rem/t,1,1.35);}
   rate+=clip(want-rate,-.02,.03);}
  D tr=clip(T-tp,0,T)/rate,E=exp(om*tr);D sg=st==0?1:-1; /* next foot is on -sg side */
  D W=par[P_W];
  D pe=psi+dpsi*(tr+.5*T),ce=cos(pe),se=sin(pe);
  D bx=v*T/(eT-1),by=W/(1+eT)*sg;
  D b[2]={ce*bx-se*by,se*bx+ce*by};
  D s0[2]={pf[st][0]+cf*cop0,pf[st][1]+sf*cop0};
  D xe[2];for(int i=0;i<2;i++)xe[i]=s0[i]+(xi[i]-s0[i])*E;
  /* nominal end-of-step dcm relative to stance */
  D nx=v*T+bx,ny=-sg*W+by;D nom[2]={ce*nx-se*ny,se*nx+ce*ny};
  D er[2]={xe[0]-s0[0]-nom[0],xe[1]-s0[1]-nom[1]};
  D ex=cf*er[0]+sf*er[1],ey=-sf*er[0]+cf*er[1];
  px=clip(cop0+par[P_KCOP]*ex,-.055,.12);py=clip(par[P_KCOP]*ey,-.035,.035);
  for(int i=0;i<2;i++){D pw=i?(sf*px+cf*py):(cf*px-sf*py);pw+=pf[st][i];xe[i]=pw+(xi[i]-pw)*E;fh[i]=xe[i]-b[i];}
  fh[0]-=ce*cop0;fh[1]-=se*cop0;
  /* reach limits in stance/heading frame */
  D dx=fh[0]-pf[st][0],dy=fh[1]-pf[st][1];D lx=ce*dx+se*dy,ly=-se*dx+ce*dy;
  lx=clip(lx,-.5,.78);ly=-sg*clip(-sg*ly,lx>.35?.06:par[P_MINL],.56);
  fh[0]=pf[st][0]+ce*lx-se*ly;fh[1]=pf[st][1]+se*lx+ce*ly;
  if(tgt[0]>1e8){tgt[0]=fh[0];tgt[1]=fh[1];}else for(int i=0;i<2;i++)tgt[i]+=.12*(fh[i]-tgt[i]);
  static const D CX[10]={0.0, 0.0, -0.4969, 8.0615, -1.606, -31.6827, 41.1471, 4.7078, -34.0861, 14.9555},CZ[9]={0.0, 0.0, 5.21958, -14.87225, 22.45277, -31.06315, 29.84971, -13.19981, 1.61314};
  D Ts=par[P_SEND]*T,u=clip(tp/Ts,0,1),un=1;S=S1=S2=0;
  if(u<1){D pw[10];pw[0]=1;for(int i=1;i<10;i++)pw[i]=pw[i-1]*u;
   for(int i=2;i<10;i++){S+=CX[i]*pw[i];S1+=i*CX[i]*pw[i-1]/Ts;S2+=i*(i-1)*CX[i]*pw[i-2]/Ts/Ts;}}else S=1;
  D H=par[P_CLR]*clip(.45+.55*v/1.9,.45,1.05),z0=clip(sw0[2],0,.03);
  if(tp<T){D a=tp/T,pw[9];pw[0]=1;for(int i=1;i<9;i++)pw[i]=pw[i-1]*a;
   for(int i=2;i<9;i++){zr+=H*CZ[i]*pw[i];zr1+=H*i*CZ[i]*pw[i-1]/T;zr2+=H*i*(i-1)*CZ[i]*pw[i-2]/T/T;}zr+=z0*(1-a);zr1-=z0/T;}
  else{zr=-par[P_TDZ]*(tp-T);zr1=-par[P_TDZ];}
  {static D low;if(nstep<2)low=0;D st_=sqrt(lx*lx+ly*ly);D w=clip(.7*(st_-.63),0,.05);low+=.02*(w-low);hz-=low;}
  S1*=rate;S2*=rate*rate;zr1*=rate;zr2*=rate*rate;
  copcmd[0]=pf[st][0]+cf*px-sf*py;copcmd[1]=pf[st][1]+sf*px+cf*py;
 }
 /* build tasks */
 static D A0[N][N];memset(A_,0,sizeof A_);memset(b_,0,sizeof b_);D c[N];
 #define Z memset(c,0,sizeof c)
 for(int i=0;i<18;i++){A_[i][i]+=1e-5;}for(int i=18;i<30;i++)A_[i][i]+=1e-8*((i-18)%6<3?1:100);
 for(int i=0;i<6;i++){Z;for(int k=0;k<18;k++)c[k]=M[i][k];for(int s=0;s<2;s++)for(int k=0;k<6;k++)c[18+6*s+k]=-Jf[s][k][i];row(i<3?1e4:1e5,c,-h[i]);}
 for(int s=0;s<2;s++){int on=mode==0||s==st;
  if(on)for(int i=0;i<6;i++){Z;memcpy(c,Jf[s][i],18*8);row(1e5,c,-af[s][i]-10*vf[s][i]);}
  else for(int i=0;i<6;i++){Z;c[18+6*s+i]=1;row(1e3,c,0);}}
 {D Rd[9],Y[9],e[3];rot(2,psi,Y);rot(1,par[P_FPITCH+0]*0+cmd[6],Rd);mm(Y,Rd,Rd);rotvec(Rb,Rd,e);
  for(int i=0;i<3;i++){Z;c[3+i]=1;D wd=i==2?dpsi:0;row(i==2?1:par[P_ZLEAD],c,clip((i==2?.8:1)*(par[P_KPO]*e[i]+par[P_KDO]*(wd-wb[i])),-60,60));}}
 Z;c[2]=1;row(6,c,clip(par[P_KPZ]*(hz-pos[2])-par[P_KDZ]*vel[2]+cmd[7],-8,15));
 if(mode==0){for(int i=0;i<2;i++){Z;c[i]=1;row(1,c,clip(acom[i],-3,3));}}
 else{
  /* cop rows in foot frame: m_y+px fz=0; m_x-py fz=0 */
  Z;c[18+6*st+3]=-sf;c[18+6*st+4]=cf;c[18+6*st+2]=px;row(par[P_KV],c,0);
  Z;c[18+6*st+3]=cf;c[18+6*st+4]=sf;c[18+6*st+2]=-py;row(par[P_KV],c,0);
  for(int i=0;i<3;i++){D r,r1,r2;if(i<2){D d=tgt[i]-sw0[i];r=sw0[i]+d*S;r1=d*S1;r2=d*S2;}else{r=zr;r1=zr1;r2=zr2;}
   Z;memcpy(c,Jf[sw][i],18*8);row(.3,c,r2+clip(par[P_KPS]*(r-pf[sw][i])+par[P_KDS]*(r1-vf[sw][i]),-120,120)-af[sw][i]);}
  D pe=psi+dpsi*(clip(T-tp,0,T)+.5*T),dy=atan2(sin(pe-sw0yaw),cos(pe-sw0yaw));D Rd[9],Y[9],e[3];rot(2,sw0yaw+dy*S,Y);D pp=-par[P_FPITCH]*sin(M_PI*clip(tp/T,0,1));rot(1,pp,Rd);mm(Y,Rd,Rd);rotvec(Rf[sw],Rd,e);
  for(int i=0;i<3;i++){Z;memcpy(c,Jf[sw][3+i],18*8);row(.02,c,clip(par[P_KPF]*e[i]+par[P_KDF]*((i==2?dy*S1:0)-vf[sw][3+i]),-300,300)-af[sw][3+i]);}
 }
 /* limits as one-sided penalties, solved by switching the active set (Newton on a convex piecewise quadratic) */
 D x[N],tau[12];int it;static D Cn[64][N],bn[64],wn[64];int nc=0;static D bs[N];
 #define CON(w) {memcpy(Cn[nc],c,sizeof c);wn[nc]=w;nc++;}
 for(int j=0;j<12;j++)for(int sg=-1;sg<=1;sg+=2){Z;for(int k=0;k<18;k++)c[k]=sg*M[6+j][k];for(int a=0;a<2;a++)for(int k=0;k<6;k++)c[18+6*a+k]=-sg*Jf[a][k][6+j];
   D g=j==3?cmd[3]:j==9?cmd[4]:1;bn[nc]=LIM[j%6]*g*.98-sg*(h[6+j]+1.8*dq[j]);CON(1e3)}
 for(int a=0;a<2;a++)if(mode==0||a==st){D ya=YAW(a),ca=cos(ya),sa=sin(ya);int o=18+6*a;D mu=par[P_MU];
   Z;c[o+2]=-1;bn[nc]=-25;CON(1e3)
   for(int sg=-1;sg<=1;sg+=2){
    Z;c[o]=sg*ca;c[o+1]=sg*sa;c[o+2]=-mu;bn[nc]=0;CON(1e3)
    Z;c[o]=-sg*sa;c[o+1]=sg*ca;c[o+2]=-mu;bn[nc]=0;CON(1e3)
    Z;c[o+5]=sg;c[o+2]=-par[P_MZ];bn[nc]=0;CON(3e3)
    Z;c[o+3]=sg*ca;c[o+4]=sg*sa;c[o+2]=-.047;bn[nc]=0;CON(3e3)
    Z;c[o+3]=sg*sa;c[o+4]=-sg*ca;c[o+2]=sg>0?-.13:-.065;bn[nc]=0;CON(3e3)}}
 for(int a=0;a<2;a++){int k=3+6*a;Z;c[6+k]=-1;bn[nc]=80*dq[k]+2500*(q[k]-.08);if(bn[nc]<-250)bn[nc]=-250;CON(30)}
 unsigned char on_[64]={0};memcpy(A0,A_,sizeof A0);memcpy(bs,b_,sizeof bs);
 solve(x);
 {D v[64];int any=0;for(int k=0;k<nc;k++){v[k]=-bn[k];for(int i=0;i<N;i++)v[k]+=Cn[k][i]*x[i];on_[k]=v[k]>0;any|=on_[k];}
 for(it=0;any&&it<25;it++){memcpy(A_,A0,sizeof A0);memcpy(b_,bs,sizeof bs);for(int k=0;k<nc;k++)if(on_[k])row(wn[k],Cn[k],bn[k]);
  D y[N],d[N],Ad[N],dv[64];solve(y);for(int i=0;i<N;i++)d[i]=y[i]-x[i];
  D g0=0,g1=0;for(int i=0;i<N;i++){D a=0,ax_=0;for(int k=0;k<N;k++){D m_=i>=k?A0[i][k]:A0[k][i];a+=m_*d[k];ax_+=m_*x[k];}Ad[i]=a;g0+=d[i]*(ax_-bs[i]);g1+=d[i]*a;}
  for(int k=0;k<nc;k++){dv[k]=0;for(int i=0;i<N;i++)dv[k]+=Cn[k][i]*d[i];}
  #define DG(al) ({D g_=g0+(al)*g1;for(int k=0;k<nc;k++){D z=v[k]+(al)*dv[k];if(z>0)g_+=wn[k]*z*dv[k];}g_;})
  D al=1;if(DG(1.)>1e-6*(1+fabs(g0))){D lo=0,hi=1;for(int q_=0;q_<24;q_++){al=.5*(lo+hi);if(DG(al)>0)hi=al;else lo=al;}}
  int ch=0;for(int i=0;i<N;i++)x[i]+=al*d[i];
  for(int k=0;k<nc;k++){v[k]+=al*dv[k];int n_=v[k]>0;if(n_!=on_[k]){on_[k]=n_;ch++;}}
  if(!ch&&al>.999)break;}}
 for(int j=0;j<12;j++){D q_=h[6+j]+1.8*dq[j];for(int k=0;k<18;k++)q_+=M[6+j][k]*x[k];for(int a=0;a<2;a++)for(int k=0;k<6;k++)q_-=Jf[a][k][6+j]*x[18+6*a+k];tau[j]=q_;}
 memcpy(xw,x,sizeof x);
 for(int j=0;j<12;j++){D g=j==3?cmd[3]:j==9?cmd[4]:1;out[j]=clip(tau[j]/g/LIM[j%6],-1,1);}
 for(int a=0;a<2;a++)Hu[hn&7][a]=out[3+6*a];hn++;
 D d[]={mode,st,tp,com[0],com[1],com[2],ve[0],ve[1],xi[0],xi[1],px,py,fh[0],fh[1],pf[0][0],pf[0][1],pf[0][2],pf[1][0],pf[1][1],pf[1][2],x[2],x[18+6*st+2],x[18+6*st],x[18+6*st+1],it*.1,hz,x[3],x[4],
  asin(clip(-Rf[st][6],-1,1)),atan2(Rf[st][7],Rf[st][8]),asin(clip(-Rf[sw][6],-1,1)),nstep,tau[6*st+3],vf[st][0],vf[st][1],zr,kn[0]/kd[0],kn[1]/kd[1]};
 memcpy(dbg,d,sizeof d);return sizeof d/8;}
void getdyn(D*m,D*hh,D*j,D*o){memcpy(m,M,sizeof M);memcpy(hh,h,sizeof h);memcpy(j,Jf,sizeof Jf);o[0]=com[0];o[1]=com[1];o[2]=com[2];memcpy(o+3,pf,48);memcpy(o+9,af,96);memcpy(o+21,xw,sizeof xw);}
