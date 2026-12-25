#include <math.h>
#include <string.h>
typedef double V[3]; typedef double M[3][3];
enum{P_H,P_T,P_V,P_W,P_KPZ,P_KDZ,P_KPR,P_KDR,P_KPS,P_KDS,P_HS,P_C0,P_C1,P_KXI,P_RMAX,P_ALAT,P_ACC,P_TM,P_TCZ,P_TCX,P_VCORN,P_KI,P_PITCH,P_ADAPT,P_RCH,P_A0,P_YM,P_VW,P_TMIN,P_KT,P_CROSS,P_MZS,P_MZF,P_MZC,P_VS,P_LM,P_NN};
double prm[40];static int shv,shc;
static const double LIM[6]={90,140,180,180,110,80};
#define G 9.81
static double clip(double x,double a,double b){return x<a?a:x>b?b:x;}
static void cr(const V a,const V b,V o){V t={a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};memcpy(o,t,sizeof t);}
static double dt3(const V a,const V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static void mv(M A,const V b,V o){V t;for(int i=0;i<3;i++)t[i]=dt3(A[i],b);memcpy(o,t,sizeof t);}
static void mm(M A,M B,M o){M t;for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(o,t,sizeof t);}
static void rot(int ax,double a,M R){double c=cos(a),s=sin(a);memset(R,0,sizeof(M));int i=(ax+1)%3,j=(ax+2)%3;R[ax][ax]=1;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static double wrap(double a){return atan2(sin(a),cos(a));}
/* bodies: 0 trunk, per leg thigh shin foot */
static double mass[7],inertia[7][3];
static const int AX[6]={2,0,1,1,1,0};
typedef struct{ M Rb; V pb,vb,wb; V ax[12],an[12],w[12],bw[12]; /* axis, anchor, ang vel after joint, bias alpha */
 M R[7]; V c[7],vc[7],wB[7]; V sole[2],vs[2],wf[2]; M Rf[2]; V va[12]; double J[2][6][6]; V hip[2],ank[2]; V com; V Ld; double m;} K;
static void kin(K*k,const double*p,const double*v,const double*rpy,const double*gy,const double*q,const double*dq){
 M A,B; rot(2,rpy[2],A);rot(1,rpy[1],B);mm(A,B,A);rot(0,rpy[0],B);mm(A,B,k->Rb);
 memcpy(k->pb,p,24);memcpy(k->vb,v,24);mv(k->Rb,gy,k->wb);
 V o={prm[P_TCX],0,prm[P_TCZ]},r;mv(k->Rb,o,r);cr(k->wb,r,k->vc[0]);for(int i=0;i<3;i++){k->c[0][i]=p[i]+r[i];k->vc[0][i]+=v[i];}
 memcpy(k->R[0],k->Rb,sizeof(M));memcpy(k->wB[0],k->wb,24);
 for(int l=0;l<2;l++){ V h={0,l?-.105:.105,-.06},pp,vv,w;mv(k->Rb,h,r);cr(k->wb,r,vv);for(int i=0;i<3;i++){pp[i]=p[i]+r[i];vv[i]+=v[i];}
  memcpy(k->hip[l],pp,24);M R;memcpy(R,k->Rb,sizeof R);memcpy(w,k->wb,24);
  for(int j=0;j<6;j++){int n=l*6+j;
   if(j==3||j==4){V d={0,0,-.4},x;mv(R,d,r);cr(w,r,x);for(int i=0;i<3;i++){pp[i]+=r[i];vv[i]+=x[i];}}
   for(int i=0;i<3;i++)k->ax[n][i]=R[i][AX[j]];
   memcpy(k->an[n],pp,24);memcpy(k->va[n],vv,24);
   V x;cr(w,k->ax[n],x);for(int i=0;i<3;i++){k->bw[n][i]=x[i]*dq[n];w[i]+=k->ax[n][i]*dq[n];}
   memcpy(k->w[n],w,24);rot(AX[j],q[n],B);mm(R,B,R);
   int b=j==2?1:j==3?2:j==5?3:0;
   if(b){b+=l*3;V d={j==5?.035:0,0,j==5?-.035:-.2};mv(R,d,r);cr(w,r,x);for(int i=0;i<3;i++){k->c[b][i]=pp[i]+r[i];k->vc[b][i]=vv[i]+x[i];}
    memcpy(k->R[b],R,sizeof R);memcpy(k->wB[b],w,24);}
  }
  memcpy(k->ank[l],pp,24);V d={0,0,-.06},x;mv(R,d,r);cr(w,r,x);for(int i=0;i<3;i++){k->sole[l][i]=pp[i]+r[i];k->vs[l][i]=vv[i]+x[i];}
  memcpy(k->Rf[l],R,sizeof R);memcpy(k->wf[l],w,24);
  for(int j=0;j<6;j++){V d2,x2;for(int i=0;i<3;i++)d2[i]=k->sole[l][i]-k->an[l*6+j][i];cr(k->ax[l*6+j],d2,x2);for(int i=0;i<3;i++){k->J[l][i][j]=x2[i];k->J[l][i+3][j]=k->ax[l*6+j][i];}}
 }
 k->m=0;memset(k->com,0,24);for(int b=0;b<7;b++){k->m+=mass[b];for(int i=0;i<3;i++)k->com[i]+=mass[b]*k->c[b][i];}for(int i=0;i<3;i++)k->com[i]/=k->m;
}
static void Iw(M R,const double*I,const V w,V o){V t={0,0,0};for(int j=0;j<3;j++){double s=(R[0][j]*w[0]+R[1][j]*w[1]+R[2][j]*w[2])*I[j];for(int i=0;i<3;i++)t[i]+=R[i][j]*s;}memcpy(o,t,24);}
static void angmom(K*k,const V P,V L){memset(L,0,24);for(int b=0;b<7;b++){V r,x,y;for(int i=0;i<3;i++)r[i]=k->c[b][i]-P[i];cr(r,k->vc[b],x);Iw(k->R[b],inertia[b],k->wB[b],y);for(int i=0;i<3;i++)L[i]+=mass[b]*x[i]+y[i];}}
/* accelerations of leg l given base acc and ddq; outputs sole acc, body accs */
static void legacc(K*k,int l,const V ab,const V alb,const double*dd,V al[3],V ac[3],double*fa){
 V r,x,y,A,a;for(int i=0;i<3;i++)r[i]=k->hip[l][i]-k->pb[i];cr(alb,r,x);cr(k->wb,r,y);cr(k->wb,y,y);for(int i=0;i<3;i++)A[i]=ab[i]+x[i]+y[i];
 memcpy(a,alb,24);const double*wp=k->wb;
 for(int j=0;j<6;j++){int n=l*6+j;
  if(j==3||j==4){for(int i=0;i<3;i++)r[i]=k->an[n][i]-k->an[n-1][i];cr(a,r,x);cr(wp,r,y);cr(wp,y,y);for(int i=0;i<3;i++)A[i]+=x[i]+y[i];}
  for(int i=0;i<3;i++)a[i]+=k->bw[n][i]+k->ax[n][i]*dd[j];wp=k->w[n];
  int b=j==2?0:j==3?1:j==5?2:-1;if(b>=0){for(int i=0;i<3;i++)r[i]=k->c[1+l*3+b][i]-k->an[n][i];cr(a,r,x);cr(wp,r,y);cr(wp,y,y);for(int i=0;i<3;i++){ac[b][i]=A[i]+x[i]+y[i];al[b][i]=a[i];}}
 }
 for(int i=0;i<3;i++)r[i]=k->sole[l][i]-k->ank[l][i];cr(a,r,x);cr(wp,r,y);cr(wp,y,y);for(int i=0;i<3;i++){fa[i]=A[i]+x[i]+y[i];fa[3+i]=a[i];}
}
static int solve(int n,double*A,double*b){for(int i=0;i<n;i++){int p=i;for(int r=i+1;r<n;r++)if(fabs(A[r*n+i])>fabs(A[p*n+i]))p=r;if(fabs(A[p*n+i])<1e-12)return 0;
 if(p!=i){for(int c=0;c<n;c++){double t=A[i*n+c];A[i*n+c]=A[p*n+c];A[p*n+c]=t;}double t=b[i];b[i]=b[p];b[p]=t;}
 for(int r=i+1;r<n;r++){double f=A[r*n+i]/A[i*n+i];for(int c=i;c<n;c++)A[r*n+c]-=f*A[i*n+c];b[r]-=f*b[i];}}
 for(int i=n-1;i>=0;i--){for(int c=i+1;c<n;c++)b[i]-=A[i*n+c]*b[c];b[i]/=A[i*n+i];}return 1;}
static const double*gq,*gdq;
/* full inverse dynamics. st = stance leg; fd[2][6] desired sole accs. returns wrench about point C, taus, ddq */
static void idyn(K*k,int st,const V ab,const V alb,double fd[2][6],const V C,V F,V Mo,double*tau,double*ddq){
 V f[7],n[7],al[7],ac[7];double z[6]={0};
 V r,x,y;for(int i=0;i<3;i++)r[i]=k->c[0][i]-k->pb[i];cr(alb,r,x);cr(k->wb,r,y);cr(k->wb,y,y);for(int i=0;i<3;i++){ac[0][i]=ab[i]+x[i]+y[i];al[0][i]=alb[i];}
 for(int l=0;l<2;l++){double fa[6],b[6],A[36],e[6];legacc(k,l,ab,alb,z,al+1+3*l,ac+1+3*l,fa);
  for(int i=0;i<6;i++)e[i]=fd[l][i]-fa[i];
  for(int i=0;i<6;i++){b[i]=0;for(int m=0;m<6;m++)b[i]+=k->J[l][m][i]*e[m];for(int j=0;j<6;j++){double s=0;for(int m=0;m<6;m++)s+=k->J[l][m][i]*k->J[l][m][j];A[i*6+j]=s+(i==j?2e-5:0);}}
  solve(6,A,b);for(int i=0;i<6;i++)ddq[l*6+i]=clip(b[i],-900,900);
  if(gq){double g=1600*((l==st?.12:.25)-gq[l*6+3])-80*gdq[l*6+3];if(ddq[l*6+3]<g)ddq[l*6+3]=fmin(g,900);}
  legacc(k,l,ab,alb,ddq+l*6,al+1+3*l,ac+1+3*l,fa);}
 memset(F,0,24);memset(Mo,0,24);
 for(int b=0;b<7;b++){V L;Iw(k->R[b],inertia[b],al[b],n[b]);Iw(k->R[b],inertia[b],k->wB[b],L);cr(k->wB[b],L,x);for(int i=0;i<3;i++){n[b][i]+=x[i];f[b][i]=mass[b]*(ac[b][i]+(i==2?G:0));}
  for(int i=0;i<3;i++)r[i]=k->c[b][i]-C[i];cr(r,f[b],x);for(int i=0;i<3;i++){F[i]+=f[b][i];Mo[i]+=x[i]+n[b][i];}}
 for(int l=0;l<2;l++)for(int j=0;j<6;j++){int q=l*6+j;V T={0,0,0};int b0=j<3?0:j==3?1:2;
  for(int b=b0;b<3;b++){int B=1+l*3+b;for(int i=0;i<3;i++)r[i]=k->c[B][i]-k->an[q][i];cr(r,f[B],x);for(int i=0;i<3;i++)T[i]+=x[i]+n[B][i];}
  if(l==st){for(int i=0;i<3;i++)r[i]=C[i]-k->an[q][i];cr(r,F,x);for(int i=0;i<3;i++)T[i]-=x[i]+Mo[i];}
  tau[q]=dt3(T,k->ax[q]);}
}
/* ---- controller state ---- */
static struct{int init,st,nstep;double t,psi,rate,v,xi_f[2],ref[2],rv[2],ra[2],z0,u[2],yaw0,rp0[2],ipr[2],zi; double T,Tn;
 double azs,vz0,tz0,taus,levs;int nz,zon; double knee[2],def[2];int nd[2];double dm,lastaz; double push;double tsince;int over; double vlim;double T0;double org[2];double psi0,dist,pt,px,py;} S;
static K k;
static void setmass(void){mass[0]=prm[P_TM]+S.dm;double I[3]={1.0,0.9,0.4};for(int i=0;i<3;i++)inertia[0][i]=I[i]*(mass[0]/31);
 for(int l=0;l<2;l++){int b=1+3*l;mass[b]=4.5;mass[b+1]=3;mass[b+2]=1.2;double A[3][3]={{.065,.065,.01},{.043,.043,.005},{.0016,.006,.007}};memcpy(inertia[b],A,sizeof A);}}
void reset(int keep){double kn[2]={S.knee[0],S.knee[1]},dm=S.dm;memset(&S,0,sizeof S);S.knee[0]=S.knee[1]=1;if(!keep)shv=shc=0;else shv=1;if(keep){S.knee[0]=kn[0];S.knee[1]=kn[1];S.dm=dm;}}
static double mj(double s){s=clip(s,0,1);return s*s*s*(10-15*s+6*s*s);}static double mj1(double s){return s<=0||s>=1?0:30*s*s*(1-s)*(1-s);}static double mj2(double s){return s<=0||s>=1?0:60*s*(1-s)*(1-2*s);}
static void bcalc(double om,double T,double L,double W,double*bx,double*by){double E=exp(om*T),s=(prm[P_C1]-prm[P_C0])/T;*bx=(L-prm[P_C1]-s/om+(prm[P_C0]+s/om)*E)/(E-1);*by=W/(1+E);}
/* in: pos3 vel3 rpy3 gyro3 q12 dq12 contact2 goal2 */
void step(const double*in,double*out,double*nt){
 const double dt=.002;const double*q=in+12,*dq=in+24,*ct=in+36,*goal=in+38;
 setmass();gq=q;gdq=dq;kin(&k,in,in+3,in+6,in+9,q,dq);double yaw=in[8];
 double ex=goal[0]-in[0],ey=goal[1]-in[1],be=atan2(ey,ex),dist=hypot(ex,ey);
 if(!S.init){S.init=1;S.psi=S.psi0=S.pt=yaw;S.st=wrap(be-yaw)>0?1:0;S.T=.24;S.t=0;S.nstep=0;S.v=0;S.vlim=prm[P_V];
  for(int i=0;i<2;i++){S.ref[i]=k.sole[1-S.st][i];S.rv[i]=S.ra[i]=0;S.u[i]=S.ref[i];}S.z0=k.sole[1-S.st][2];S.yaw0=yaw;}
 int st=S.st,sw=1-st;
 /* switch */
 if((ct[sw]>.5&&S.t>.6*S.T)||S.t>S.T+.12){
  if(S.zon&&S.nz>30&&S.nstep>4&&S.push<1){double m=k.m,am=(in[5]-S.vz0)/(S.nz*dt),ad=S.azs/S.nz,dF=m*(ad-am),Fz=m*(G+ad);S.def[st]=dF;S.nd[st]++;
   if(prm[P_ADAPT]>0&&S.nd[sw]>0){double o=S.def[sw],com=(dF>0&&o>0)?fmin(dF,o):(dF<0&&o<0)?fmax(dF,o):0,ex=dF-com;
     S.dm=clip(S.dm+clip(.25*com/G,-1.5,1.5),-1.5,20);
     if(fabs(ex)>25){double f=clip(.8*(ex-(ex>0?25:-25))/Fz,-.2,.5);S.knee[st]=clip(S.knee[st]*(1+f),1,2.5);} } nt[20+st]=dF;}
  S.push=0;S.zon=0;S.nz=0;S.azs=S.taus=S.levs=0;
  {double va=((in[0]-S.px)*cos(S.psi)+(in[1]-S.py)*sin(S.psi))/fmax(S.t,.1);if(S.nstep>3)S.v=fmin(S.v,fmax(va,0)+.45);S.px=in[0];S.py=in[1];}
  S.psi0=S.psi;S.st=st=sw;sw=1-st;S.tsince=S.t;S.t=0;S.nstep++;S.T=prm[P_T];S.org[0]=k.sole[sw][0];S.org[1]=k.sole[sw][1];
  for(int i=0;i<2;i++){S.ref[i]=k.sole[sw][i];S.rv[i]=k.vs[sw][i]*.5;S.ra[i]=0;}S.z0=k.sole[sw][2];S.yaw0=atan2(k.Rf[sw][1][0],k.Rf[sw][0][0]);S.u[0]=S.ref[0];S.u[1]=S.ref[1];
  S.rp0[0]=atan2(k.Rf[sw][2][1],k.Rf[sw][2][2]);S.rp0[1]=-asin(clip(k.Rf[sw][2][0],-1,1));
 }
 double T=S.T,Tr=T-S.t;if(Tr<0)Tr=0;
 /* steering */
 double er=wrap(be-S.psi);if(dist<.3)er=0;
 double ee=fmax(0,fabs(er)-asin(fmin(1,.7/fmax(dist,.7)))),yo=fabs(wrap(S.psi-yaw)),sn=ee>1.57?1:sin(ee),kap=2*sn/fmax(dist,1),vt=fmin(shv?fmin(S.vlim,prm[P_VS]):S.vlim,fmin(prm[P_VCORN]*prm[P_RMAX]/(kap+1e-6),sqrt(prm[P_VCORN]*prm[P_ALAT]/(kap+1e-6))));vt=fmax(vt,.6);if(yo>.35)vt=fmin(vt,clip(1.75-1.2*(yo-.35),.8,2));if(dist<2.5)er=(er>0?1:-1)*fmax(0,fabs(er)-asin(fmin(1,.45/fmax(dist,.45))));if(S.dist>.3)vt=fmin(vt,1.45);
 S.v+=clip(vt-S.v,-2.5*dt,prm[P_ACC]*dt);
 double rl=fmin(prm[P_RMAX],prm[P_ALAT]/fmax(S.v,.3));if(S.nstep<3)rl*=.3;rl*=1-.85*S.dist;if(fabs(wrap(S.psi-yaw))>.35)rl*=.3;
 double rd=clip(2.5*er,-rl,rl);S.rate+=clip(rd-S.rate,-4*dt,4*dt);S.psi=wrap(S.psi+S.rate*dt);
 {double e=wrap(S.psi-S.pt);S.pt+=S.rate*dt+clip(5*e,-2.5,2.5)*dt;double y=wrap(S.pt-yaw);if(fabs(y)>.35)S.pt=yaw+(y>0?.35:-.35);S.pt=wrap(S.pt);}
 /* capture point */
 V P={k.sole[st][0],k.sole[st][1],0},L;angmom(&k,P,L);double zc=clip(k.com[2],.6,1.1),om=sqrt(G/zc);
 double ve[2]={L[1]/(k.m*zc),-L[0]/(k.m*zc)},xi[2]={k.com[0]+ve[0]/om-P[0],k.com[1]+ve[1]/om-P[1]};
 if(S.t==0){S.xi_f[0]=xi[0];S.xi_f[1]=xi[1];}
 /* in heading frame */
 double cp=cos(S.psi),sp=sin(S.psi),xh=cp*xi[0]+sp*xi[1],yh=-sp*xi[0]+cp*xi[1];
 double sg=st?1:-1; /* direction from stance towards swing: right stance -> +y */
 double bx,by;bcalc(om,prm[P_T],S.v*prm[P_T],prm[P_W],&bx,&by);
 double c0=prm[P_C0],c1=prm[P_C1],s=(c1-c0)/T,tt=fmin(S.t,T),pn=c0+s*tt;
 double e1=exp(om*tt);double xr=pn+s/om+(bx-c0-s/om)*e1,yr=sg*by*e1;{double a=wrap(S.psi-S.psi0),ca=cos(a),sa=sin(a),X=ca*xr+sa*yr,Y=-sa*xr+ca*yr;xr=X;yr=Y;}
 double cx=clip(pn+prm[P_KXI]*(xh-xr),-.055,.125),cy=clip(prm[P_KXI]*(yh-yr),-.044,.044);
if(S.t>.03&&(fabs(xh-xr)>.22||fabs(yh-yr)>.09||fabs(in[6])>.2||fabs(in[7])>.2))S.push=1;
{double d=fabs(yh-yr);if(d>.075&&S.nstep>8&&S.t>.03){if(++shc>12)shv=1;}else shc=0;S.dist=fmax(S.dist-dt/.8,S.nstep>3?clip(fmax((d-.07)/.06,(fabs(k.wb[2]-S.rate)-6)/3),0,1):0);if(S.t>.03&&S.nstep>3&&d>.06){double Tg=fmax(clip(prm[P_T]-prm[P_KT]*(d-.06),prm[P_TMIN],T),S.t+.07);if(Tg<S.T)S.T=fmax(Tg,S.T-.003);if(d>.12)S.v=fmax(S.v-3*dt,fmin(S.v,1.4));}}
 /* predict end-of-step xi: present offset of cop held */
 double E=exp(om*Tr),xe=c1+s/om+(xh-pn-s/om)*E,ye=yh*E; {double hx=cx-pn,hy=cy;double w=.5;xe-=w*hx*(E-1);ye-=w*hy*(E-1);}
 double dps=S.rate*(Tr+.03),c2=cos(dps),s2=sin(dps),nb=-sg*by; /* next stance is sw: xi lies toward old stance */
 double ux=xe-(c2*bx-s2*nb),uy=ye-(s2*bx+c2*nb);
 double hh=k.hip[sw][0]*0;(void)hh;
 {double lo=prm[P_YM]-(S.t>.45*T?prm[P_CROSS]*clip((ux-.3)/.12,0,1):0);double fy=atan2(k.Rf[st][1][0],k.Rf[st][0][0]);lo+=.07*clip((.4-fabs(ux))/.12,0,1)+.08*clip((.45-fabs(ux))/.1,0,1)*fabs(sin(fy-S.psi));uy=sg*clip(sg*uy,lo,.65);}ux=clip(ux,-.6,.85);
 double uw[2]={P[0]+cp*ux-sp*uy,P[1]+sp*ux+cp*uy};
 /* reach clamp vs predicted hip */
 {double g2=.5*om*om*Tr*Tr,hx=k.hip[sw][0]+in[3]*Tr+g2*(k.com[0]-P[0]-cp*pn)-uw[0],hy=k.hip[sw][1]+in[4]*Tr+g2*(k.com[1]-P[1]-sp*pn)-uw[1],h=hypot(hx,hy);if(h>prm[P_RCH]){uw[0]+=hx*(1-prm[P_RCH]/h);uw[1]+=hy*(1-prm[P_RCH]/h);}}
 double al=S.t<.02?1:.12;if(Tr>.035)for(int i=0;i<2;i++)S.u[i]+=al*(uw[i]-S.u[i]);
 /* swing reference xy */
 double ts=fmax(Tr-.01,.03);if(S.t==0&&S.nstep)for(int i=0;i<2;i++)S.ra[i]=prm[P_A0]*(S.u[i]-S.org[i])/(T*T);
 double fd[2][6];memset(fd,0,sizeof fd);double*fs=fd[sw],*ft=fd[st];
 for(int i=0;i<2;i++){if(Tr>.03){double j=60*(S.u[i]-S.ref[i])/(ts*ts*ts)-36*S.rv[i]/(ts*ts)-9*S.ra[i]/ts-3*(S.nstep?prm[P_A0]*(S.u[i]-S.org[i])/(T*T):0)/ts;S.ra[i]=clip(S.ra[i]+j*dt,-120,120);}else{S.ra[i]=-S.rv[i]/.02;}
  fs[i]=S.ra[i]+prm[P_KPS]*(S.ref[i]-k.sole[sw][i])+prm[P_KDS]*(S.rv[i]-k.vs[sw][i]);}
 double ph=S.t/T,pu=.45,zr,zv,za,H=prm[P_HS],zl=0,ve_=-.3;
 if(ph<pu){double x=ph/pu,d=pu*T;zr=S.z0+(H-S.z0)*mj(x);zv=(H-S.z0)*mj1(x)/d;za=(H-S.z0)*mj2(x)/d/d;}
 else if(ph<1){double x=(ph-pu)/(1-pu),d=(1-pu)*T;zr=H+(zl-H)*mj(x)+ve_*d*x*x*x*(-4+x*(7-3*x));zv=(zl-H)*mj1(x)/d+ve_*x*x*(-12+x*(28-15*x));za=(zl-H)*mj2(x)/d/d+ve_/d*x*(-24+x*(84-60*x));}
 else{zr=zl-.3*(S.t-T);zv=-.3;za=0;}
 fs[2]=za+prm[P_KPS]*(zr-k.sole[sw][2])+prm[P_KDS]*(zv-k.vs[sw][2]);
 {V d;double n=0;for(int i=0;i<3;i++){d[i]=(i<2?S.ref[i]:zr+.06)-k.hip[sw][i];n+=d[i]*d[i];}n=sqrt(n);if(n>prm[P_LM])for(int i=0;i<3;i++)fs[i]-=prm[P_KPS]*(n-prm[P_LM])*d[i]/n;}
 /* swing foot orientation */
 {double g=mj(ph/.8),yt=S.yaw0+wrap(S.pt+S.rate*Tr-S.yaw0)*g;M A,B;rot(2,yt,A);rot(1,S.rp0[1]*(1-mj(ph/.6)),B);mm(A,B,A);rot(0,S.rp0[0]*(1-mj(ph/.6)),B);mm(A,B,A);V e={0,0,0};
  for(int c=0;c<3;c++){V a={k.Rf[sw][0][c],k.Rf[sw][1][c],k.Rf[sw][2][c]},b={A[0][c],A[1][c],A[2][c]},x;cr(a,b,x);for(int i=0;i<3;i++)e[i]+=.5*x[i];}
  for(int i=0;i<3;i++)fs[3+i]=prm[P_KPS]*e[i]-prm[P_KDS]*k.wf[sw][i];}
 for(int i=0;i<3;i++){ft[i]=-15*k.vs[st][i];ft[3+i]=-8*k.wf[st][i];}
 /* trunk */
 V alb,ab={0,0,0};{M A,B;rot(2,S.pt,A);rot(1,prm[P_PITCH],B);mm(A,B,A);V e={0,0,0};
  for(int c=0;c<3;c++){V a={k.Rb[0][c],k.Rb[1][c],k.Rb[2][c]},b={A[0][c],A[1][c],A[2][c]},x;cr(a,b,x);for(int i=0;i<3;i++)e[i]+=.5*x[i];}
  double ef=cp*e[0]+sp*e[1],es=-sp*e[0]+cp*e[1];S.ipr[0]=clip(S.ipr[0]+prm[P_KI]*ef*dt,-15,15);S.ipr[1]=clip(S.ipr[1]+prm[P_KI]*es*dt,-15,15);
  for(int i=0;i<3;i++)alb[i]=prm[P_KPR]*e[i]*(i==2?.6:1)-prm[P_KDR]*(k.wb[i]-(i==2?S.rate:0));
  alb[0]+=cp*S.ipr[0]-sp*S.ipr[1];alb[1]+=sp*S.ipr[0]+cp*S.ipr[1];}
 double rr=hypot(k.hip[st][0]-k.ank[st][0],k.hip[st][1]-k.ank[st][1]),zm=sqrt(fmax(prm[P_LM]*prm[P_LM]-rr*rr,.2))+.12,zt,kw=clip((fmax(S.knee[0],S.knee[1])-1.25)/.5,0,1);S.vlim=prm[P_V]+kw*(prm[P_VW]-prm[P_V])-.25*clip((fmax(S.knee[0],S.knee[1])-2)/.3,0,1);zt=fmin(prm[P_H]+.03*kw,zm);{double hx=k.hip[sw][0]+in[3]*Tr-S.u[0],hy=k.hip[sw][1]+in[4]*Tr-S.u[1],r2=hx*hx+hy*hy;if(S.t>.06)zt=fmin(zt,sqrt(fmax(prm[P_LM]*prm[P_LM]-r2,.38))+.12);}
 if(S.nstep<4){double w=.02*(4-S.nstep);zt=fmin(zm,zt+w);}
 ab[2]=clip(prm[P_KPZ]*(zt-in[2])-prm[P_KDZ]*in[5],-7,12);
 V C={P[0]+cp*cx-sp*cy,P[1]+sp*cx+cp*cy,0},F,Mo,F1,M1;double tau[12],dd[12],t2[12],d2[12];
 idyn(&k,st,ab,alb,fd,C,F,Mo,tau,dd);
 double D[3][3];for(int c=0;c<3;c++){V a1,l1;memcpy(a1,ab,24);memcpy(l1,alb,24);if(c<2)a1[c]+=1;else l1[2]+=1;idyn(&k,st,a1,l1,fd,C,F1,M1,t2,d2);for(int i=0;i<3;i++)D[i][c]=M1[i]-Mo[i];}
 {double A[4]={D[0][0],D[0][1],D[1][0],D[1][1]},b[2]={-Mo[0],-Mo[1]};solve(2,A,b);double mz=Mo[2]+D[2][0]*b[0]+D[2][1]*b[1],ml=prm[P_MZC]*fmax(F[2],100);
  if(fabs(mz)>ml){double B[9],bb[3]={-Mo[0],-Mo[1],(mz>0?ml:-ml)-Mo[2]};for(int i=0;i<3;i++)for(int c=0;c<3;c++)B[i*3+c]=D[i][c];solve(3,B,bb);ab[0]+=bb[0];ab[1]+=bb[1];alb[2]+=clip(bb[2],-300,300);}else{ab[0]+=b[0];ab[1]+=b[1];}nt[10]=mz;}
 idyn(&k,st,ab,alb,fd,C,F,Mo,tau,dd);
 {double tz[12],dz[12],fz[2][6];memcpy(fz,fd,sizeof fz);for(int i=0;i<6;i++)fz[sw][i]=0;V F0,M0,a0,l0;memcpy(a0,ab,24);memcpy(l0,alb,24);
  /* swing accelerations zero: re-solve ax, ay for the same centre of pressure */
  idyn(&k,st,a0,l0,fz,C,F0,M0,tz,dz);double A[4]={D[0][0],D[0][1],D[1][0],D[1][1]},b[2]={-M0[0],-M0[1]};solve(2,A,b);double mz0=M0[2]+D[2][0]*b[0]+D[2][1]*b[1],mz1=nt[10];a0[0]+=b[0];a0[1]+=b[1];idyn(&k,st,a0,l0,fz,C,F0,M0,tz,dz);
  double sc=1;for(int i=0;i<12;i++){int j=i%6;double c1_=(tau[i]+1.8*dq[i]+.08*dd[i])/LIM[j],c0_=(tz[i]+1.8*dq[i]+.08*dz[i])/LIM[j],lm=.97;if(i/6==st&&j==3){double kn=S.knee[st];c1_*=kn;c0_*=kn;}
   if(fabs(c1_)>lm&&fabs(c1_)>fabs(c0_)){double b_=c1_>0?lm:-lm;double s_=(b_-c0_)/(c1_-c0_);sc=fmin(sc,clip(s_,.35,1));}}
  {double lm=prm[P_MZS]*fmax(F[2],100);if(fabs(mz1)>lm&&fabs(mz1)>fabs(mz0)&&S.nstep>2){double b_=mz1>0?lm:-lm;sc=fmin(sc,clip((b_-mz0)/(mz1-mz0),prm[P_MZF],1));}}
  if(sc<1)for(int i=0;i<12;i++){tau[i]=tz[i]+sc*(tau[i]-tz[i]);dd[i]=dz[i]+sc*(dd[i]-dz[i]);}
  for(int i=0;i<2;i++){double a=sc*S.ra[i];S.rv[i]+=a*dt;S.ref[i]+=S.rv[i]*dt;if(sc<1){S.ref[i]+=.05*(k.sole[sw][i]-S.ref[i]);S.rv[i]+=.05*(k.vs[sw][i]-S.rv[i]);}}
  nt[22]=sc;nt[23]=shv;}
 int sat=0;for(int i=0;i<12;i++){double kn=(i==3?S.knee[0]:i==9?S.knee[1]:1);int j=i%6;double tq=tau[i]+1.8*dq[i]+.08*dd[i];if(i/6==st)tq*=kn;else if(j==3)tq*=1+.6*(kn-1);
  /* soft joint stops */
  if(j==3&&q[i]<.08)tq+=300*(.08-q[i]);
  out[i]=tq/LIM[j];if(fabs(out[i])>1)sat|=1<<i;out[i]=clip(out[i],-1,1);}
 /* vertical residual */
 if(S.t>.06&&!S.zon&&ct[sw]<.5){S.zon=1;S.vz0=in[5];S.nz=0;S.azs=S.taus=S.levs=0;}
 if(S.zon){S.nz++;S.azs+=ab[2];S.taus+=fabs(tau[st*6+3]);S.levs+=fabs(tau[st*6+3])/fmax(F[2],50);}
 nt[0]=st;nt[1]=S.t;nt[2]=S.nstep;nt[3]=S.v;nt[4]=S.psi;nt[5]=xh-xr;nt[6]=yh-yr;nt[7]=ux;nt[8]=uy;nt[9]=sat;nt[11]=S.tsince;nt[12]=S.dm;nt[13]=S.knee[0];nt[14]=S.knee[1];nt[15]=hypot(S.ref[0]-k.sole[sw][0],S.ref[1]-k.sole[sw][1]);nt[16]=zr-k.sole[sw][2];nt[17]=zt;nt[18]=S.ipr[0];nt[19]=S.ipr[1];
 S.t+=dt;
}
void setp(const double*p,int n){memcpy(prm,p,n*8);}
/* test hook */
void test(const double*in,const double*bacc,const double*ddq,double*o){setmass();kin(&k,in,in+3,in+6,in+9,in+12,in+24);V al[3],ac[3];double fa[6];legacc(&k,0,bacc,bacc+3,ddq,al,ac,fa);
 memcpy(o,k.sole[0],24);memcpy(o+3,k.vs[0],24);memcpy(o+6,k.wf[0],24);memcpy(o+9,fa,48);V L,P={0,0,0};angmom(&k,P,L);memcpy(o+15,L,24);memcpy(o+18,k.com,24);
 double fd[2][6];legacc(&k,0,bacc,bacc+3,ddq,al,ac,fd[0]);legacc(&k,1,bacc,bacc+3,ddq+6,al,ac,fd[1]);double t[12],d[12];idyn(&k,0,bacc,bacc+3,fd,P,o+21,o+24,t,d);memcpy(o+27,t,96);memcpy(o+39,d,96);o[51]=k.m;}
