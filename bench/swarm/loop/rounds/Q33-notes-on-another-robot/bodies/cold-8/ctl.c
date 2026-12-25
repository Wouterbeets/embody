#include <math.h>
#include <string.h>
#define G 9.81
typedef double V[3]; typedef double M[3][3];
static const double TM[6]={120,190,240,240,95,60}; /* chain order yaw roll pitch knee apitch aroll */
static const double LO[6]={-25,-28,-75,-5,-45,-15},HI[6]={25,28,55,115,45,15};
#define LT 0.48
#define LS 0.36
#define MT 41.6
static double clp(double x,double a,double b){return x<a?a:(x>b?b:x);}
static double wrap(double a){return atan2(sin(a),cos(a));}
static void cr(const V a,const V b,V o){V t={a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};memcpy(o,t,sizeof t);}
static void mm(M a,M b,M o){M t;for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[i][j]=a[i][0]*b[0][j]+a[i][1]*b[1][j]+a[i][2]*b[2][j];memcpy(o,t,sizeof t);}
static void mv(M a,const V b,V o){V t;for(int i=0;i<3;i++)t[i]=a[i][0]*b[0]+a[i][1]*b[1]+a[i][2]*b[2];memcpy(o,t,sizeof t);}
static void tv(M a,const V b,V o){V t;for(int i=0;i<3;i++)t[i]=a[0][i]*b[0]+a[1][i]*b[1]+a[2][i]*b[2];memcpy(o,t,sizeof t);}
static void rot(int ax,double q,M o){double c=cos(q),s=sin(q);memset(o,0,sizeof(M));o[ax][ax]=1;int i=(ax+1)%3,j=(ax+2)%3;o[i][i]=c;o[j][j]=c;o[i][j]=-s;o[j][i]=s;}
static void rpy(double r,double p,double y,M o){M a,b;rot(2,y,o);rot(1,p,a);rot(0,r,b);mm(o,a,o);mm(o,b,o);}
static double dot(const V a,const V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static const int AX[6]={2,0,1,1,1,0};
typedef struct{V o[6],ax[6],c[3],ank;M Rl[3];}Leg; /* links thigh shin foot, attached after joints 2,3,5 */
static const int LJ[3]={2,3,5};
static const double ML[3]={6.1,4.1,1.6};
static const double IL[3][3]={{.12,.12,.012},{.046,.046,.006},{.002,.004,.005}};
static void fk(int left,const V P,M R,const double*q,Leg*L){
 V h={0,left?.105:-.105,-.05},t;mv(R,h,t);V o={P[0]+t[0],P[1]+t[1],P[2]+t[2]};M A,B;memcpy(A,R,sizeof A);
 for(int j=0;j<6;j++){
  if(j==3||j==4){V d={0,0,j==3?-LT:-LS};mv(A,d,t);for(int i=0;i<3;i++)o[i]+=t[i];}
  memcpy(L->o[j],o,sizeof o);for(int i=0;i<3;i++)L->ax[j][i]=A[i][AX[j]];
  rot(AX[j],q[j],B);mm(A,B,A);
  if(j==2||j==3||j==5){int k=j==2?0:j==3?1:2;V d={0,0,0};if(k==0)d[2]=-.24;if(k==1)d[2]=-.18;if(k==2){d[0]=.023;d[2]=-.03;}
   memcpy(L->Rl[k],A,sizeof A);mv(A,d,t);for(int i=0;i<3;i++)L->c[k][i]=o[i]+t[i];}
 }
 memcpy(L->ank,o,sizeof o);
}
static void ptvel(Leg*L,int nj,const V r,const V P,const V v,const V w,const double*dq,V out){
 V d,t;for(int i=0;i<3;i++)d[i]=r[i]-P[i];cr(w,d,t);for(int i=0;i<3;i++)out[i]=v[i]+t[i];
 for(int j=0;j<=nj;j++){for(int i=0;i<3;i++)d[i]=r[i]-L->o[j][i];cr(L->ax[j],d,t);for(int i=0;i<3;i++)out[i]+=t[i]*dq[j];}}
static void ik(int left,const V P,M R,const V ank,double fyaw,double fpitch,double*q){
 M Rf;rpy(0,fpitch,fyaw,Rf);V h={0,left?.105:-.105,-.05},t,r;mv(R,h,t);for(int i=0;i<3;i++)t[i]+=P[i]-ank[i];tv(Rf,t,r);
 double ra=atan2(r[1],r[2]),vz=sqrt(r[1]*r[1]+r[2]*r[2]),vx=r[0],d2=vx*vx+vz*vz;
 double ck=clp((d2-LT*LT-LS*LS)/(2*LT*LS),-.5,.9994),k=acos(ck),g=atan2(LT*sin(k),LS+LT*ck),a=atan2(-vx,vz)-g;
 M A,B;rot(0,-ra,A);rot(1,-(a+k),B);mm(Rf,A,A);mm(A,B,A);M Rt;for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[i][j]=R[j][i];mm(Rt,A,A);
 q[1]=asin(clp(A[2][1],-1,1));q[2]=atan2(-A[2][0],A[2][2]);q[0]=atan2(-A[0][1],A[1][1]);q[3]=k;q[4]=a;q[5]=ra;
 for(int j=0;j<6;j++)q[j]=clp(q[j],LO[j]*M_PI/180+.01,HI[j]*M_PI/180-.01);
}
static void rnea(Leg*L,const V w0,const double*dq,const double*ddq,double*tau,V F,V N){
 V w,al={0,0,0},a={0,0,G},f[3],n[3],t,d;memcpy(w,w0,sizeof w);
 int k=0;for(int j=0;j<6;j++){
  if(j){for(int i=0;i<3;i++)d[i]=L->o[j][i]-L->o[j-1][i];cr(al,d,t);V u;cr(w,d,u);cr(w,u,u);for(int i=0;i<3;i++)a[i]+=t[i]+u[i];}
  V z;for(int i=0;i<3;i++)z[i]=L->ax[j][i]*dq[j];cr(w,z,t);for(int i=0;i<3;i++){al[i]+=t[i]+L->ax[j][i]*ddq[j];w[i]+=z[i];}
  if(k<3&&LJ[k]==j){V u,ac;for(int i=0;i<3;i++)d[i]=L->c[k][i]-L->o[j][i];cr(al,d,t);cr(w,d,u);cr(w,u,u);
   for(int i=0;i<3;i++){ac[i]=a[i]+t[i]+u[i];f[k][i]=ML[k]*ac[i];}
   V wl,alw,Iw,x;tv(L->Rl[k],w,wl);tv(L->Rl[k],al,alw);for(int i=0;i<3;i++){Iw[i]=IL[k][i]*wl[i];alw[i]*=IL[k][i];}cr(wl,Iw,x);for(int i=0;i<3;i++)x[i]+=alw[i];mv(L->Rl[k],x,n[k]);k++;}
 }
 for(int j=0;j<6;j++){V s={0,0,0};for(int m=0;m<3;m++)if(LJ[m]>=j){for(int i=0;i<3;i++)d[i]=L->c[m][i]-L->o[j][i];cr(d,f[m],t);for(int i=0;i<3;i++)s[i]+=t[i]+n[m][i];}
  tau[j]=dot(s,L->ax[j])+.08*ddq[j]+1.8*dq[j];if(j==0)memcpy(N,s,sizeof s);}
 for(int i=0;i<3;i++)F[i]=f[0][i]+f[1][i]+f[2][i];
}
/* params */
enum{pT,pZ0,pV,pWID,pHC,pCOMZ,pCOMX,pKPZ,pKDZ,pKPT,pKDT,pKPS,pKDS,pPRED,pPITCH,pKCOP,pACC,pKI,pKPY,pKDY,pMU,pOM,pKTI,pYR,pBIAS,pKF,pKL,pTF,pYFF,pMZM,pKSL,pPFF,pV1,pYA,pIZ,pYAM,pVR,pCR,pGT,pGK,pG0,pDEC,pKG,pVF,pTS,pYJ,pSEP,pCLR,pLM,NP};
typedef struct{double p[NP];int init,S,down;double ts,tprev,V;V ps,vs,as;double z0l,ydes,fyaw0,fy1,dv,yr,eh;V p0;double bump;V tgt;V ivel;double iz,ip,ir;double bp,br;double c6[2][6];double note[24];double vm,k[2];double kg;}St;
int st_size(void){return sizeof(St);}
void st_init(St*s,const double*p){memset(s,0,sizeof*s);memcpy(s->p,p,sizeof s->p);s->down=1;s->kg=1;s->vm=1;s->k[0]=s->k[1]=1;}
static double zprof(St*s,double t,double T){double u=t/T;if(u<0)u=0;double x=u>1?1:u;double w=pow(x,.85);return s->z0l*(1-x)*(1-x)*(1+2*x)+s->p[pHC]*16*w*w*(1-w)*(1-w)-.015*x*x*x-(u>1?.5*(t-T):0);}
static void quint(double p,double v,double a,double p1,double v1,double T,double h,double*o){
 double T2=T*T,d=p1-p-v*T-.5*a*T2,e=v1-v-a*T,f=-a;
 double A=(10*d-4*e*T+.5*f*T2)/(T2*T),B=(-15*d+7*e*T-f*T2)/(T2*T2),C=(6*d-3*e*T+.5*f*T2)/(T2*T2*T);
 o[0]=p+v*h+.5*a*h*h+A*h*h*h+B*h*h*h*h+C*h*h*h*h*h;o[1]=v+a*h+3*A*h*h+4*B*h*h*h+5*C*h*h*h*h;o[2]=a+6*A*h+12*B*h*h+20*C*h*h*h;}
void st_par(St*s,const double*p){memcpy(s->p,p,sizeof s->p);}
/* in: t x y z vx vy vz r p y wx wy wz q12 dq12 cL cR gx gy ok */
void step(St*s,const double*in,double*out,double*nt){
 double*p=s->p;double t=in[0]/500.;double dt=clp(t-s->tprev,0,.02);s->tprev=t;for(int i=0;i<12;i++)out[i]=0;
 if(in[41]<.5){if(!s->down)s->vm*=p[pVF];s->down=1;return;}
 double pd=p[pPRED];V P={in[1],in[2],in[3]},v={in[4],in[5],in[6]},wb={in[10],in[11],in[12]},w;double q[2][6],dq[2][6];int con[2]={in[38]>.5?0:0,0};con[1]=in[37]>.5;con[0]=in[38]>.5; /* con[1]=left */
 for(int l=0;l<2;l++)for(int j=0;j<6;j++){dq[l][j]=in[25+6*l+5-j];q[l][j]=in[13+6*l+5-j]+pd*dq[l][j];}
 double ro=in[7]-s->br,pi=in[8]-s->bp,ya=in[9];
 double cp=cos(pi);double rd=wb[0]+(sin(ro)*wb[1]+cos(ro)*wb[2])*tan(pi),pdot=cos(ro)*wb[1]-sin(ro)*wb[2],yd=(sin(ro)*wb[1]+cos(ro)*wb[2])/cp;
 ro+=pd*rd;pi+=pd*pdot;ya+=pd*yd;for(int i=0;i<3;i++)P[i]+=pd*v[i];
 M R;rpy(ro,pi,ya,R);mv(R,wb,w);
 Leg L[2];for(int l=0;l<2;l++)fk(l,P,R,q[l],&L[l]);
 V gd={in[39]-P[0],in[40]-P[1],0};double gy=atan2(gd[1],gd[0]);
 int fresh=0,rst=0;
 if(s->down){s->down=0;rst=1;s->ts=0;s->V=0;s->ydes=ya;s->S=0;s->ivel[0]=s->ivel[1]=s->iz=s->ip=s->ir=0;fresh=1;}
 s->ts+=dt;double T=p[pT];
 int S=s->S,W=1-S;
 if(!fresh&&((con[W]&&s->ts>.6*T)||s->ts>T+.12)){S=W;W=1-S;s->S=S;fresh=1;}
 if(fresh){s->ts=0;for(int i=0;i<3;i++){s->ps[i]=L[W].ank[i];s->vs[i]=0;s->as[i]=0;s->p0[i]=L[W].ank[i];}s->bump=0;s->z0l=clp(L[W].ank[2]-L[S].ank[2],-.05,.15);s->fyaw0=atan2(L[W].Rl[2][1][0],L[W].Rl[2][0][0]);}
 /* heading */
 if(fresh&&s->ts==0&&s->V==0){s->dv=s->ydes;s->yr=0;s->eh=0;}
 s->dv+=clp(wrap(gy-s->dv)*4,-p[pVR],p[pVR])*dt;s->dv=s->ydes+clp(wrap(s->dv-s->ydes),-p[pCR],p[pCR]);
 double ye=wrap(gy-s->ydes);s->yr+=clp(clp(ye*3,-p[pYR],p[pYR])-s->yr,-p[pYJ]*dt,p[pYJ]*dt);s->ydes+=s->yr*dt;double de=wrap(s->dv-s->ydes);
 s->eh*=1-dt/p[pGT];{double w0=M_PI*clp((s->ts)/T,0,1),yf=s->ydes+fmin(p[pYA]*s->V,p[pYAM])*(s->S?1:-1)*cos(w0);s->eh=fmax(s->eh,fmin(fabs(wrap(ya-yf)),.6));}
 double gov=clp(1-p[pGK]*(s->eh-p[pG0]),.25,1);
 double wk=clp((fmax(s->k[0],s->k[1])-1.1)/.3,0,1);double vt=p[pV]*s->vm*clp(1.06-p[pTS]*fabs(ye),.35,1)*gov*(1-.15*wk);s->V+=clp(vt-s->V,-p[pDEC]*dt,p[pACC]*dt);
 /* com */
 double m=MT+2*(6.1+4.1+1.6);V c={0,0,0},cv={0,0,0},ct,x;V tc={p[pCOMX],0,p[pCOMZ]};mv(R,tc,ct);cr(w,ct,x);for(int i=0;i<3;i++){ct[i]+=P[i];c[i]=MT*ct[i];cv[i]=MT*(v[i]+x[i]);}
 for(int l=0;l<2;l++)for(int k=0;k<3;k++){ptvel(&L[l],LJ[k],L[l].c[k],P,v,w,dq[l],x);for(int i=0;i<3;i++){c[i]+=ML[k]*L[l].c[k][i];cv[i]+=ML[k]*x[i];}}
 for(int i=0;i<3;i++){c[i]/=m;cv[i]/=m;}
 double ch=cos(s->ydes),sh=sin(s->ydes);
 double om=p[pOM],tr=clp(T-s->ts,0,T);
 V ank;memcpy(ank,L[S].ank,sizeof ank);double fy=atan2(L[S].Rl[2][1][0],L[S].Rl[2][0][0]),cf=cos(fy),sf=sin(fy);
 double cn=.02;V cpn={ank[0]+cn*cf,ank[1]+cn*sf,ank[2]-.06};
 /* velocity reference within step, used by cop */
 double side=S?1:-1; /* stance side */
 double v0_=s->V*T/2*om/tanh(om*T/2),vend=v0_*cos(de),vcr=v0_*sin(de),lend=(p[pWID]+s->V*T*fabs(sin(de)))/2*om*tanh(om*T/2);
 double rx=c[0]-cpn[0],ry=c[1]-cpn[1];
 double C=cosh(om*tr),Sh=sinh(om*tr);
 double ex=rx*C+cv[0]*Sh/om,ey=ry*C+cv[1]*Sh/om,evx=rx*om*Sh+cv[0]*C,evy=ry*om*Sh+cv[1]*C;
 /* predicted end velocity in heading frame */
 double ef=evx*ch+evy*sh,el=-evx*sh+evy*ch;
 double errf=ef-vend,errl=el-(vcr-side*lend);
 double copx=clp(cn+p[pKCOP]*errf,-.035,.08),copy=clp(p[pKCOP]*errl,-.035,.035);
 /* footstep */
 double CT=cosh(om*T),ST=sinh(om*T);
 double vf=cv[0]*ch+cv[1]*sh;
 s->ivel[0]=clp(s->ivel[0]+p[pKI]*(s->V-vf)*dt,-.5,1.2);
 double eln=vcr-side*lend,vd=vend+s->ivel[0];
 double df=(CT*(vd+p[pKF]*(ef-vd))-vd)/(om*ST),dl=(CT*(eln+p[pKL]*(el-eln))-vcr-side*lend)/(om*ST);
 df=clp(df,-.4,.5);
 /* stance foot in heading frame relative to predicted com, for lateral separation */
 double sl=-( -ex*sh+ey*ch); /* stance lateral rel. com end */
 if(S==1){dl=clp(dl,sl-.50,sl-p[pSEP]);}else dl=clp(dl,sl+p[pSEP],sl+.50);
 double ax=cpn[0]+ex+df*ch-dl*sh-cn*ch,ay=cpn[1]+ey+df*sh+dl*ch-cn*sh;
 if(fresh){s->tgt[0]=ax;s->tgt[1]=ay;}else if(tr>.06){double k=clp(dt/p[pTF],0,1);s->tgt[0]+=k*(ax-s->tgt[0]);s->tgt[1]+=k*(ay-s->tgt[1]);}
 for(int i=0;i<2;i++){double o[3];if(tr>.012){quint(s->ps[i],s->vs[i],s->as[i],s->tgt[i],p[pV1]*s->V*(i?sh:ch),tr,dt>0?dt:.002,o);s->ps[i]=o[0];s->vs[i]=o[1];s->as[i]=clp(o[2],-70,70);}else{s->vs[i]*=.8;s->as[i]=0;s->ps[i]+=s->vs[i]*dt;}}
 /* clearance past the stance foot */
 double nx=-sf*-side,ny=cf*-side,x0f=(s->p0[0]-ank[0])*cf+(s->p0[1]-ank[1])*sf,x1f=(s->tgt[0]-ank[0])*cf+(s->tgt[1]-ank[1])*sf;
 double l0=(s->p0[0]-ank[0])*nx+(s->p0[1]-ank[1])*ny,l1=(s->tgt[0]-ank[0])*nx+(s->tgt[1]-ank[1])*ny,lp=fmin(l0,l1);
 if(x0f<-.02&&x1f>.02)lp=l0+(l1-l0)*(-x0f)/(x1f-x0f);
 {double b=clp(p[pCLR]-lp,0,.12);if(s->ts<.6*T)s->bump+=clp(b-s->bump,-1.5*dt-(fresh?1:0),1.5*dt+(fresh?1:0));}
 /* swing leg */
 double h=.004,qq[3][6],yu=clp(s->ts/T/.8,0,1);yu=yu*yu*(3-2*yu);double fyw=s->fyaw0+wrap(s->ydes+s->yr*T*.5+s->yr*clp(T-s->ts,0,T)-s->fyaw0)*yu;
 for(int k=0;k<3;k++){double e=(k-1)*h;V Pk,fk_;M Rk;for(int i=0;i<3;i++)Pk[i]=P[i]+v[i]*e;Pk[2]=P[2]+v[2]*e;rpy(ro+rd*e,pi+pdot*e,ya+yd*e,Rk);
  for(int i=0;i<2;i++)fk_[i]=s->ps[i]+s->vs[i]*e+.5*s->as[i]*e*e;{double u=clp((s->ts+e)/T,0,1);u=16*u*u*(1-u)*(1-u)*s->bump;fk_[0]+=nx*u;fk_[1]+=ny*u;}fk_[2]=ank[2]+zprof(s,s->ts+e,T);
  if(s->ts<.5*T){V hh={0,W?.105:-.105,-.05},ht;mv(Rk,hh,ht);double hx=Pk[0]+ht[0]-fk_[0],hy=Pk[1]+ht[1]-fk_[1],hz=Pk[2]+ht[2];double r2=p[pLM]*p[pLM]-hx*hx-hy*hy;double zm=hz-sqrt(fmax(r2,.25));if(fk_[2]<zm)fk_[2]=fmin(zm,ank[2]+.12);}ik(W,Pk,Rk,fk_,fyw,0,qq[k]);}
 double ddq[6],tau[6];for(int j=0;j<6;j++){double qd=(qq[2][j]-qq[0][j])/(2*h),qa=clp((qq[2][j]-2*qq[1][j]+qq[0][j])/(h*h),-150,150);
  double kk=j==0||j==5?.8:1;ddq[j]=clp(qa+kk*p[pKPS]*(qq[1][j]-q[W][j])+p[pKDS]*(qd-dq[W][j]),-500,500);}
 V Fs,Ns;rnea(&L[W],w,dq[W],ddq,tau,Fs,Ns);
 for(int j=0;j<6;j++)out[6*W+5-j]=clp(tau[j]/TM[j],-1,1);
 V F0,N0,w0={0,0,0};double z6[6]={0},t0[6];rnea(&L[W],w0,z6,z6,t0,F0,N0);
 /* stance */
 double fx=ank[0]-L[S].o[0][0],fyy=ank[1]-L[S].o[0][1];double zmax=.05+.06+sqrt(fmax(.835*.835-fx*fx-fyy*fyy,.3));
 double zd=fmin(p[pZ0]+.03*wk,zmax),zz=P[2]-(ank[2]-.06);
 s->iz=clp(s->iz+15*(zd-zz)*dt,-4,6);
 double Fz=m*clp(G+p[pKPZ]*(zd-zz)-p[pKDZ]*v[2]+s->iz,2,20);
 double ep=p[pPITCH]-pi,er=-ro;s->ip=clp(s->ip+p[pKTI]*ep*dt,-60,60);s->ir=clp(s->ir+p[pKTI]*er*dt,-40,40);
 double Mf=p[pKPT]*er-p[pKDT]*rd+s->ir,Mp=p[pKPT]*ep-p[pKDT]*pdot+s->ip; /* roll about fwd axis, pitch about left axis */
 double cy=cos(ya),sy=sin(ya);V Md={Mf*cy-Mp*sy,Mf*sy+Mp*cy,0};
 double ps_=clp(s->ts/T,0,1)*M_PI,Ay=fmin(p[pYA]*fmax(vf,0),p[pYAM])*(S?1:-1),wT=M_PI/T;
 double Mzd=p[pKPY]*wrap(s->ydes+Ay*cos(ps_)-ya)+p[pKDY]*(s->yr-Ay*wT*sin(ps_)-yd)-p[pIZ]*Ay*wT*wT*cos(ps_),Mz;
 V cop={ank[0]+copx*cf-copy*sf,ank[1]+copx*sf+copy*cf,ank[2]-.06};
 V B={0,0,0},d;for(int k=0;k<3;k++){V g={0,0,-ML[k]*G};for(int i=0;i<3;i++)d[i]=L[S].c[k][i]-ct[i];cr(d,g,x);for(int i=0;i<3;i++)B[i]+=x[i];}
 for(int i=0;i<3;i++)d[i]=L[W].o[0][i]-ct[i];cr(d,Fs,x);V x0;cr(d,F0,x0);double Bz=B[2]-x[2]-Ns[2];
 for(int i=0;i<3;i++)B[i]-=x0[i]+N0[i]+p[pPFF]*(x[i]+Ns[i]-x0[i]-N0[i]);
 B[2]=Bz;
 for(int i=0;i<3;i++)d[i]=cop[i]-ct[i];
 V F;F[2]=Fz;F[0]=(Md[1]-B[1]+d[0]*Fz)/d[2];F[1]=(d[1]*Fz-(Md[0]-B[0]))/d[2];
 double fh=hypot(F[0],F[1]),mu=p[pMU]*Fz;if(fh>mu){F[0]*=mu/fh;F[1]*=mu/fh;}
 Mz=clp(Mzd-p[pYFF]*(B[2]+d[0]*F[1]-d[1]*F[0]),-p[pMZM],p[pMZM]);
 if(fresh)s->fy1=fy;Mz=clp(Mz+p[pKSL]*wrap(fy-s->fy1),-p[pMZM],p[pMZM]);
 for(int j=0;j<6;j++){for(int i=0;i<3;i++)d[i]=cop[i]-L[S].o[j][i];cr(d,F,x);x[2]+=Mz;double a=-dot(x,L[S].ax[j]);
  for(int k=0;k<3;k++)if(LJ[k]>=j){V g={0,0,-ML[k]*G};for(int i=0;i<3;i++)d[i]=L[S].c[k][i]-L[S].o[j][i];cr(d,g,x);a-=dot(x,L[S].ax[j]);}
  a+=1.8*dq[S][j];
  if(j==3&&q[S][3]<.12)a+=200*(.12-q[S][3])-5*fmin(dq[S][3],0);
  if(j==3)a*=s->k[S];
  out[6*S+5-j]=clp(a/TM[j],-1,1);}
 if(con[S]&&s->ts>.04&&s->eh<.25&&fabs(ro)<.25&&fabs(pi)<.35)s->k[S]=clp(s->k[S]+p[pKG]*(zd-zz-.05*v[2]-.004)*dt,1,2.2);
 double fpit=asin(clp(-L[S].Rl[2][2][0],-1,1)),frol=atan2(L[S].Rl[2][2][1],L[S].Rl[2][2][2]);
 if(con[S]&&!con[W]&&s->ts>.07&&s->ts<T-.03&&fabs(fpit)<.5&&fabs(frol)<.5&&s->eh<.4&&fabs(ro)<.4&&fabs(pi)<.5){s->bp=clp(s->bp+p[pBIAS]*clp(fpit,-.1,.1)*dt,-.45,.45);s->br=clp(s->br+p[pBIAS]*clp(frol,-.1,.1)*dt,-.45,.45);}
 if(rst){s->bp=clp(s->bp+fpit,-.45,.45);s->br=clp(s->br+frol,-.45,.45);}
 double*n=s->note;n[0]=S;n[1]=s->ts;n[2]=s->V;n[3]=vf;n[4]=ef;n[5]=el;n[6]=df;n[7]=dl;n[8]=zz;n[9]=zd;n[10]=F[0]*ch+F[1]*sh;n[11]=-F[0]*sh+F[1]*ch;n[12]=Fz;n[13]=ank[0];n[14]=ank[1];n[15]=ank[2];n[16]=fpit;n[17]=frol;n[18]=s->ydes;n[19]=s->ip;n[20]=s->eh;n[21]=Mz;n[5]=q[S][0];n[7]=q[W][0];n[17]=wrap(atan2(L[W].Rl[2][1][0],L[W].Rl[2][0][0])-fyw);n[19]=yd;n[4]=wrap(fy-s->fy1);
 n[22]=s->k[S];n[23]=S?s->bp:s->br;memcpy(nt,n,24*8);
}
