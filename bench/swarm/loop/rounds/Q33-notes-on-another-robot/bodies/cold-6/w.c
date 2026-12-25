#include <math.h>
#include <string.h>
#include <stdlib.h>
typedef double D;
enum {P_V,P_T,P_H,P_CLR,P_W,P_KPSW,P_KDSW,P_CZ,P_KPP,P_KDP,P_KPZ,P_KDZ,P_KY,P_DY,P_MU,P_CX0,P_KXI,P_TPRED,P_RAMP,P_BLEND,P_DZ,P_KPO,P_KDO,P_LEAN,P_YR,P_BIAS,P_VACC,P_KFP,P_KSL,P_TZ,P_TAV,P_KI,P_DVM,P_RMP,P_FMIN,P_FYL,P_YDB,P_DVL,P_CPL,P_ALIP,P_OM,P_N};
typedef struct{
 D par[64]; int init; D t,t0; int st; /*stance side 0 R 1 L*/ D ts; D sw0[3]; D vd,psi; D dir; D bp,br; D dbg[64]; D xi_f[2];
 D cop[2]; D lastb; D ab[3]; int nstep; D slidev; D vslow; D exi[2]; D zoff; D T; D fl[4]; D vx,vy;int cnt;D slp,tzw,zi,mpi,mri;D tab[201][3];D Tm,av[2],vi;
}S;
static D clampd(D x,D a,D b){return x<a?a:x>b?b:x;}
static void cr(const D*a,const D*b,D*o){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];o[0]=x;o[1]=y;o[2]=z;}
static D dt3(const D*a,const D*b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static void mm(D a[3][3],D b[3][3],D o[3][3]){D r[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++){r[i][j]=0;for(int k=0;k<3;k++)r[i][j]+=a[i][k]*b[k][j];}memcpy(o,r,sizeof r);}
static void rot(int ax,D q,D R[3][3]){D c=cos(q),s=sin(q);memset(R,0,72);R[ax][ax]=1;int i=(ax+1)%3,j=(ax+2)%3;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static void mv(D R[3][3],const D*v,D*o){D r[3];for(int i=0;i<3;i++)r[i]=R[i][0]*v[0]+R[i][1]*v[1]+R[i][2]*v[2];memcpy(o,r,24);}
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static D dead(D x,D d){return x>d?x-d:x<-d?x+d:0;}
static const int AX[6]={2,0,1,1,1,0};
static const D LM[3]={6.1,4.1,1.6},LI[3]={0.12,0.045,0.006};
static const D TMAX[6]={120,190,240,240,95,60};
typedef struct{D p[6][3],a[6][3],R[3][3],ank[3],c[3][3];D dq[6];D vank[3],w[3];D bank[3],balf[3];D bc[3][3];D bal[3][3];D vc[3][3];}Leg;
static void fk(Leg*L,int side,const D*q,const D*dq,D Rb[3][3],const D*P,const D*v,const D*w){
 D R[3][3];memcpy(R,Rb,72);D h[3]={0,side?0.105:-0.105,-0.05},r[3],pos[3],vel[3],acc[3]={0,0,0},al[3]={0,0,0},om[3],t[3],u[3];
 memcpy(om,w,24);mv(R,h,r);
 cr(om,r,t);cr(om,t,u);for(int i=0;i<3;i++){pos[i]=P[i]+r[i];vel[i]=v[i]+t[i];acc[i]=u[i];}
 #define MOVE(off,Po,Vo,Ao) {mv(R,off,r);cr(om,r,t);cr(om,t,u);D e[3];cr(al,r,e);for(int i=0;i<3;i++){Po[i]=pos[i]+r[i];Vo[i]=vel[i]+t[i];Ao[i]=acc[i]+u[i]+e[i];}}
 int m=0;
 for(int k=0;k<6;k++){int idx=side*6+5-k;D a[3]={R[0][AX[k]],R[1][AX[k]],R[2][AX[k]]};
  memcpy(L->p[k],pos,24);memcpy(L->a[k],a,24);L->dq[k]=dq[idx];
  cr(om,a,t);for(int i=0;i<3;i++){al[i]+=t[i]*dq[idx];om[i]+=a[i]*dq[idx];}
  D Q[3][3];rot(AX[k],q[idx],Q);mm(R,Q,R);
  if(k==2||k==3||k==5){D off[3]={0,0,k==2?-0.24:k==3?-0.18:-0.03};if(k==5)off[0]=0.0235;
   MOVE(off,L->c[m],L->vc[m],L->bc[m]);memcpy(L->bal[m],al,24);m++;}
  if(k==2||k==3){D off[3]={0,0,k==2?-0.48:-0.36};D a1[3],b1[3],c1[3];MOVE(off,a1,b1,c1);memcpy(pos,a1,24);memcpy(vel,b1,24);memcpy(acc,c1,24);}
 }
 memcpy(L->R,R,72);memcpy(L->ank,pos,24);memcpy(L->vank,vel,24);memcpy(L->bank,acc,24);memcpy(L->w,om,24);memcpy(L->balf,al,24);
}
static const int NJ[3]={3,4,6};
static void solve6(D A[6][6],D*b){for(int i=0;i<6;i++){int p=i;for(int j=i+1;j<6;j++)if(fabs(A[j][i])>fabs(A[p][i]))p=j;if(p!=i){for(int k=0;k<6;k++){D t=A[i][k];A[i][k]=A[p][k];A[p][k]=t;}D t=b[i];b[i]=b[p];b[p]=t;}
 for(int j=i+1;j<6;j++){D f=A[j][i]/A[i][i];for(int k=i;k<6;k++)A[j][k]-=f*A[i][k];b[j]-=f*b[i];}}
 for(int i=5;i>=0;i--){for(int k=i+1;k<6;k++)b[i]-=A[i][k]*b[k];b[i]/=A[i][i];}}
/* q in chain order yaw,roll,pitch,knee,apitch,aroll */
static void ik(D Rb[3][3],const D*hip,const D*ank,D Rd[3][3],D*q){
 D d[3],r[3];for(int i=0;i<3;i++)d[i]=hip[i]-ank[i];for(int i=0;i<3;i++)r[i]=Rd[0][i]*d[0]+Rd[1][i]*d[1]+Rd[2][i]*d[2];
 D A=0.48,B=0.36,C=sqrt(dt3(r,r));if(C>0.833){for(int i=0;i<3;i++)r[i]*=0.833/C;C=0.833;}if(C<0.4)C=0.4;
 D k=acos(clampd((C*C-A*A-B*B)/(2*A*B),-1,1));D ar=clampd(atan2(r[1],r[2]),-0.26,0.26);D rz=hypot(r[1],r[2]);
 D ap=atan2(-A*sin(k),B+A*cos(k))-atan2(r[0],rz);
 D RT[3][3],T1[3][3],Rr[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)RT[i][j]=Rb[j][i];mm(RT,Rd,Rr);
 rot(0,-ar,T1);mm(Rr,T1,Rr);rot(1,-(k+ap),T1);mm(Rr,T1,Rr);
 q[1]=asin(clampd(Rr[2][1],-1,1));q[0]=atan2(-Rr[0][1],Rr[1][1]);q[2]=atan2(-Rr[2][0],Rr[2][2]);q[3]=k;q[4]=ap;q[5]=ar;
 q[0]=clampd(q[0],-.43,.43);q[1]=clampd(q[1],-.48,.48);q[2]=clampd(q[2],-1.28,.94);q[4]=clampd(q[4],-.78,.78);}
S*mk(void){return calloc(1,sizeof(S));}
void setp(S*s,const D*p,int n){memcpy(s->par,p,n*8);}
D*dbgp(S*s){return s->dbg;}
/* in: t x y z vx vy vz r p y wx wy wz q12 dq12 cL cR gx gy ok */
void act(S*s,const D*in,D*out){
 const D*par=s->par;D t=in[0];const D*q0=in+13,*dq=in+25;
 if(in[41]<0.5){s->init=0;memset(out,0,96);return;}
 D dt=0.002;if(s->init){dt=clampd(t-s->t,0.0005,0.02);}
 D con[2]={in[38],in[37]};D goal[2]={in[39],in[40]};
 D P[3]={in[1],in[2],in[3]},v[3]={in[4],in[5],in[6]},wb[3]={in[10],in[11],in[12]},w[3],q[12];
 D rl=in[7]-s->br,pt=in[8]-s->bp,yw=in[9];D Rb[3][3],A1[3][3];
 rot(2,yw,Rb);rot(1,pt,A1);mm(Rb,A1,Rb);rot(0,rl,A1);mm(Rb,A1,Rb);mv(Rb,wb,w);
 D tp=par[P_TPRED];for(int i=0;i<12;i++)q[i]=q0[i]+tp*dq[i];for(int i=0;i<3;i++)P[i]+=tp*v[i];
 yw+=tp*w[2];pt+=tp*wb[1];rl+=tp*wb[0];
 rot(2,yw,Rb);rot(1,pt,A1);mm(Rb,A1,Rb);rot(0,rl,A1);mm(Rb,A1,Rb);
 Leg L[2];for(int k=0;k<2;k++)fk(&L[k],k,q,dq,Rb,P,v,w);
 D gd=atan2(goal[1]-P[1],goal[0]-P[0]);
 if(!s->init){s->init=1;s->t0=t;s->st=1;s->ts=t;memcpy(s->sw0,L[0].ank,24);s->vd=0;s->psi=yw;s->nstep=0;s->lastb=0;s->vx=v[0];s->vy=v[1];s->dir=gd;s->zoff=0;s->av[0]=s->av[1]=0;s->vi=0;s->slp=0;s->zi=s->mpi=s->mri=0;s->Tm=par[P_T]*0.95;}
 s->t=t;
 D g=9.81;
 /* ground height from stance foot kinematics */
 D zg=(L[s->st].ank[2]-0.06);s->zoff+=dt/0.3*(clampd(zg,-0.1,0.1)-s->zoff);
 /* heading & speed */
 D e=wrap(gd-s->psi);s->psi=wrap(s->psi+clampd(e*3,-par[P_YR],par[P_YR])*dt);
 {D sv=hypot(L[s->st].vank[0],L[s->st].vank[1]);if(t-s->ts>0.12&&t-s->ts<0.34)s->slp+=dt/0.6*(fmin(sv,2)-s->slp);}
 D vt=par[P_V]*clampd(1.15-fabs(e)*0.6,0.4,1)*clampd(1-(s->slp-0.12)*4,0.4,1);
 s->vd+=clampd(vt-s->vd,-2*dt,par[P_VACC]*dt);
 D cd=cos(gd),sd=sin(gd);
 D vxw=s->vd*cd,vyw=s->vd*sd;s->vx+=clampd(vxw-s->vx,-4*dt,4*dt);s->vy+=clampd(vyw-s->vy,-4*dt,4*dt);
 if(s->nstep==0&&t-s->t0<0.01){s->vx=0;s->vy=0;}
 D cp=cos(s->psi),sp=sin(s->psi);
 int st=s->st,sw=1-st;D T=par[P_T];D ph=t-s->ts;
 /* com */
 D ct[3]={0.005,0,par[P_CZ]},c[3];mv(Rb,ct,c);D wc[3];cr(w,c,wc);
 D mt=41.6,M=65.2,com[3],vcom[3];
 for(int i=0;i<3;i++){com[i]=mt*(P[i]+c[i]);vcom[i]=mt*(v[i]+wc[i]);for(int k=0;k<2;k++)for(int l=0;l<3;l++){com[i]+=LM[l]*L[k].c[l][i];vcom[i]+=LM[l]*L[k].vc[l][i];}com[i]/=M;vcom[i]/=M;}
 D hc=clampd(com[2]-s->zoff,0.7,1.2);D om=sqrt(g/hc)*par[P_OM];
 {/* angular momentum about the contact as the velocity state */
  D Lc[3]={0,0,0};D wy=wb[1],wx=wb[0],wz=wb[2];D Lb[3]={2.0*wx,1.8*wy,0.5*wz},Lw[3];mv(Rb,Lb,Lw);for(int i=0;i<3;i++)Lc[i]+=Lw[i];
  D rr[3],vv[3],oo[3];for(int i=0;i<3;i++){rr[i]=P[i]+c[i]-com[i];vv[i]=mt*(v[i]+wc[i]-vcom[i]);}cr(rr,vv,oo);for(int i=0;i<3;i++)Lc[i]+=oo[i];
  for(int k=0;k<2;k++)for(int l=0;l<3;l++){for(int i=0;i<3;i++){rr[i]=L[k].c[l][i]-com[i];vv[i]=LM[l]*(L[k].vc[l][i]-vcom[i]);}cr(rr,vv,oo);for(int i=0;i<3;i++)Lc[i]+=oo[i];
   D wl[3]={w[0],w[1],w[2]};for(int j=0;j<NJ[l];j++)for(int i=0;i<3;i++)wl[i]+=L[k].a[j][i]*L[k].dq[j];for(int i=0;i<3;i++)Lc[i]+=LI[l]*wl[i];}
  vcom[0]+=par[P_ALIP]*Lc[1]/(M*hc);vcom[1]-=par[P_ALIP]*Lc[0]/(M*hc);}
 D xi[2]={com[0]+vcom[0]/om,com[1]+vcom[1]/om};
 /* switch */
 int land=0;
 if(con[sw]>0.5&&ph>0.6*T)s->cnt+=1;else s->cnt=0;if(s->cnt>=(ph>0.85*T?1:4))land=1;
 if(ph>T*1.6)land=1;
 if(land){if(ph>0.5*T&&ph<1.4*T&&s->nstep>1)s->Tm+=0.2*(ph-s->Tm);s->st=st=sw;sw=1-st;s->ts=t;ph=0;memcpy(s->sw0,L[sw].ank,24);s->nstep++;s->cnt=0;}
 D Tl=s->Tm;D eT=exp(om*Tl);
 D sg=st?1:-1;/* stance left => +y */
 /* nominal dcm rel stance cop, heading frame -> world */
 D wd=par[P_W];
 /* speed servo along route direction */
 D va=dt/par[P_TAV];s->av[0]+=va*(vcom[0]-s->av[0]);s->av[1]+=va*(vcom[1]-s->av[1]);
 D cp0=cos(s->psi),sp0=sin(s->psi);
 D al=s->av[0]*cp0+s->av[1]*sp0,at=-s->av[0]*sp0+s->av[1]*cp0;
 s->vi=clampd(s->vi+par[P_KI]*dt*clampd(s->vd-al,-.3,.3),-0.2,0.4);
 D vc=clampd(s->vd+s->vi,al-par[P_DVM],al+par[P_DVM]);D vl=clampd(0,at-par[P_DVL],at+par[P_DVL]);
 D bx=(cp0*vc-sp0*vl)*Tl/(eT-1),by=(sp0*vc+cp0*vl)*Tl/(eT-1);
 D latm=wd/(1+eT);
 D nx=bx+sp*sg*latm, ny=by-cp*sg*latm;
 D BL=par[P_BLEND];D eph=exp(om*(fmin(ph,Tl)-BL/2));int ds=ph<BL&&s->nstep>0;if(ds)memcpy(s->sw0,L[sw].ank,24);
 /* foot frame */
 D fy=atan2(L[st].R[1][0],L[st].R[0][0]);D cf=cos(fy),sf=sin(fy);
 D c0=par[P_CX0];D f0[2]={L[st].ank[0]+cf*c0,L[st].ank[1]+sf*c0};
 D ex=xi[0]-f0[0]-nx*eph,ey=xi[1]-f0[1]-ny*eph;
 D ux=(1+par[P_KXI])*(cf*ex+sf*ey),uy=(1+par[P_KXI])*(-sf*ex+cf*ey);
 ux=clampd(ux,-0.045,0.055);uy=clampd(uy,-0.042,0.042);
 D cop[3]={f0[0]+cf*ux-sf*uy,f0[1]+sf*ux+cf*uy,L[st].ank[2]-0.06};
 /* foot target */
 D tr=fmax(Tl-ph,0)+BL/2;D er=exp(om*tr);
 D xT[2]={cop[0]+(xi[0]-cop[0])*er,cop[1]+(xi[1]-cop[1])*er};
 D nx2=bx-sp*sg*latm,ny2=by+cp*sg*latm;
 D ft[2]={xT[0]-nx2-cp*c0,xT[1]-ny2-sp*c0};
 /* clamp rel stance foot in heading frame */
 D dx=ft[0]-L[st].ank[0],dy=ft[1]-L[st].ank[1];D fx=cp*dx+sp*dy,fl=-sp*dx+cp*dy;
 fl=-sg*clampd(-sg*fl,par[P_FMIN],0.55);fx=clampd(fx,-0.6,0.95);
 ft[0]=L[st].ank[0]+cp*fx-sp*fl;ft[1]=L[st].ank[1]+sp*fx+cp*fl;
 /* swing traj */
 D phs=fmax(ph-BL,0),Tsw=T-BL;D Ts=Tsw*par[P_RAMP],lag=0.0;D u=clampd(phs/Ts,0,1);
 if(s->tab[200][0]==0){D V=0,X=0;D r=par[P_RMP];for(int i=0;i<=200;i++){D x=i/200.0;D A=x<r?x/r:x<0.5-r?1:x<0.5+r?(0.5-x)/r:x<1-r?-1:(x-1)/r;s->tab[i][2]=A;s->tab[i][1]=V;s->tab[i][0]=X;V+=A/200;X+=V/200;}
  D n=s->tab[200][0];for(int i=0;i<=200;i++)for(int k=0;k<3;k++)s->tab[i][k]/=n;}
 int ui=(int)(u*200);D sm=s->tab[ui][0],sd1=u<1?s->tab[ui][1]/(Ts-lag):0,sdd=u<1?s->tab[ui][2]/((Ts-lag)*(Ts-lag)):0;
 if(ui<200){D fr=u*200-ui;sm+=fr*(s->tab[ui+1][0]-sm);}else sm=1;
 D pd[3],vdw[3],add[3];
 for(int i=0;i<2;i++){D d=ft[i]-s->sw0[i];pd[i]=s->sw0[i]+d*sm;vdw[i]=d*sd1;add[i]=d*sdd;}
 D H=par[P_CLR],f=phs/Tsw;D z0=s->zoff+0.06;D z00=s->sw0[2]-z0;
 {D k=2*M_PI/Tsw;D g1=f<1?f:1;D sv=par[P_DZ];/* extra descent in the last part */
 pd[2]=z0+z00*(1-sm)+H*0.5*(1-cos(k*g1*Tsw));vdw[2]=H*0.5*k*sin(k*g1*Tsw)-z00*sd1;add[2]=f<1?H*0.5*k*k*cos(k*g1*Tsw)-z00*sdd:0;
 D te=phs-0.75*Tsw;if(te>0){pd[2]-=sv*te;vdw[2]-=sv;}}
 D qdd[6];Leg*W=&L[sw];
 {D qr[3][6],h=0.01;D ho[3]={0,sw?0.105:-0.105,-0.05};
  for(int n=0;n<3;n++){D tt=n*h;D wn=sqrt(dt3(w,w)),Rn[3][3];memcpy(Rn,Rb,72);
   if(wn>1e-6){D a=wn*tt,ax[3]={w[0]/wn,w[1]/wn,w[2]/wn},cc=cos(a),ss=sin(a),Q[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)Q[i][j]=(i==j?cc:0)+(1-cc)*ax[i]*ax[j];
    Q[0][1]-=ss*ax[2];Q[1][0]+=ss*ax[2];Q[0][2]+=ss*ax[1];Q[2][0]-=ss*ax[1];Q[1][2]-=ss*ax[0];Q[2][1]+=ss*ax[0];mm(Q,Rb,Rn);}
   D hp[3],an[3];mv(Rn,ho,hp);for(int i=0;i<3;i++){hp[i]+=P[i]+v[i]*tt+0.5*s->ab[i]*tt*tt;an[i]=pd[i]+vdw[i]*tt+0.5*add[i]*tt*tt;}
   {D dx=an[0]-hp[0],dy=an[1]-hp[1],dh=hypot(dx,dy),RR=0.815;if(dh>0.6){an[0]=hp[0]+dx*0.6/dh;an[1]=hp[1]+dy*0.6/dh;dh=0.6;}D zm=hp[2]-sqrt(RR*RR-dh*dh);if(an[2]<zm)an[2]=zm;}
   D Rd[3][3];rot(2,yw+clampd(wrap(s->psi-yw),-par[P_FYL],par[P_FYL]),Rd);ik(Rn,hp,an,Rd,qr[n]);}
  for(int k=0;k<6;k++){D dr=(4*qr[1][k]-3*qr[0][k]-qr[2][k])/(2*h),ddr=clampd((qr[2][k]-2*qr[1][k]+qr[0][k])/(h*h),-250,250);
   qdd[k]=ddr+clampd(par[P_KPSW]*(qr[0][k]-q[sw*6+5-k]),-250,250)+par[P_KDSW]*(clampd(dr,-18,18)-W->dq[k]);qdd[k]=clampd(qdd[k],-500,500);}}
 {/* knee limit guard */D kn=q[sw*6+2];if(kn<0.12)qdd[3]+=600*(0.12-kn)-20*fmin(dq[sw*6+2],0);}
 /* swing inverse dynamics */
 D tsw[6],Fs[3]={0,0,0},Ms[3]={0,0,0};for(int k=0;k<6;k++)tsw[k]=0.08*qdd[k]+1.8*W->dq[k];
 for(int l=0;l<3;l++){D a[3],al[3];for(int i=0;i<3;i++){a[i]=W->bc[l][i]+s->ab[i];al[i]=W->bal[l][i];}a[2]+=g;
  for(int k=0;k<NJ[l];k++){D r[3],o[3];for(int i=0;i<3;i++)r[i]=W->c[l][i]-W->p[k][i];cr(W->a[k],r,o);for(int i=0;i<3;i++){a[i]+=o[i]*qdd[k];al[i]+=W->a[k][i]*qdd[k];}}
  D fo[3];for(int i=0;i<3;i++){fo[i]=LM[l]*a[i];Fs[i]+=fo[i];}
  D r[3],o[3];for(int k=0;k<NJ[l];k++){for(int i=0;i<3;i++)r[i]=W->c[l][i]-W->p[k][i];cr(r,fo,o);tsw[k]+=dt3(W->a[k],o)+LI[l]*dt3(W->a[k],al);}
  for(int i=0;i<3;i++)r[i]=W->c[l][i]-P[i];cr(r,fo,o);for(int i=0;i<3;i++)Ms[i]+=o[i]+LI[l]*al[i];}
 D b=clampd(ph/BL,0.05,1);if(s->nstep==0)b=1;if(ds)for(int i=0;i<3;i++)Fs[i]=Ms[i]=0;
 D cn[3]={cop[0],cop[1],cop[2]},co[3];{D fo=atan2(L[sw].R[1][0],L[sw].R[0][0]);D cx=0.07,cc=cos(fo),so=sin(fo);co[0]=L[sw].ank[0]+cc*cx;co[1]=L[sw].ank[1]+so*cx;co[2]=s->zoff;}
 for(int i=0;i<3;i++)cop[i]=b*cn[i]+(1-b)*co[i];
 /* body */
 D cy=cos(yw),sy=sin(yw);D wl=cy*w[0]+sy*w[1],wp=-sy*w[0]+cy*w[1];
 D Mr=-par[P_KPP]*rl-par[P_KDP]*wl, Mp=par[P_KPP]*(par[P_LEAN]-pt)-par[P_KDP]*wp;
 if(con[st]>0.5&&s->nstep>2){s->mpi=clampd(s->mpi+dt*250*clampd(par[P_LEAN]-pt,-.1,.1),-60,60);s->mri=clampd(s->mri-dt*250*clampd(rl,-.1,.1),-50,50);}
 Mr+=s->mri;Mp+=s->mpi;Mr=clampd(Mr,-200,200);Mp=clampd(Mp,-250,250);
 D Mz=clampd(clampd(par[P_KY]*dead(wrap(s->psi-yw),par[P_YDB]),-60,60)-par[P_DY]*w[2],-100,100);
 D Mb[3]={cy*Mr-sy*Mp,sy*Mr+cy*Mp,Mz};
 D az=par[P_KPZ]*(par[P_H]+s->zoff-P[2])-par[P_KDZ]*v[2];if(con[st]>0.5&&s->nstep>2)s->zi=clampd(s->zi+dt*40*clampd(par[P_H]+s->zoff-P[2],-.04,.04),-1,5);az=clampd(az+s->zi,-7,10);
 D Mup=mt+11.8;D Fz=mt*(g+az)+clampd(Fs[2],-50,300);
 D K[3],o[3];cr(c,Fs,o);for(int i=0;i<3;i++)K[i]=Mb[i]+Ms[i]-o[i];
 D d[3];for(int i=0;i<3;i++)d[i]=P[i]+c[i]-cop[i];
 D F[3];F[2]=Fz;F[1]=(K[0]+d[1]*Fz)/d[2];F[0]=(d[0]*Fz-K[1])/d[2];
 D fh=hypot(F[0],F[1]),fm=par[P_MU]*Fz;if(fh>fm){F[0]*=fm/fh;F[1]*=fm/fh;}
 D MP[3],Ft[3],rc[3];for(int i=0;i<3;i++){Ft[i]=F[i]-Fs[i];rc[i]=P[i]-cop[i];}cr(c,Ft,MP);MP[2]+=Mb[2]+Ms[2];
 {D rf[3];cr(rc,F,rf);MP[0]=-rf[0];MP[1]=-rf[1];s->tzw=MP[2]+rf[2];D tz=clampd(MP[2]+rf[2],-par[P_TZ]*Fz,par[P_TZ]*Fz);MP[2]=tz-rf[2];}
 for(int i=0;i<3;i++){D a=clampd(Ft[i]/mt-(i==2?g:0),-8,8);s->ab[i]+=0.2*(a*1.0-s->ab[i]);}
 D tau[12];
 /* split between the feet, with a lateral couple for yaw in double support */
 D wn=b,wo=1-b;D tn=clampd(s->tzw,-par[P_TZ]*Fz*wn,par[P_TZ]*Fz*wn),to=clampd(s->tzw-tn,-0.03*Fz*wo,0.03*Fz*wo);if(!ds)to=0;
 D Fn[3],Fo[3];for(int i=0;i<3;i++){Fn[i]=wn*F[i];Fo[i]=wo*F[i];}
 if(ds){D sx=cn[0]-co[0],sy=cn[1]-co[1],sl=fmax(hypot(sx,sy),0.15);D fl0=par[P_CPL]*Fz*fmin(wn,wo);D fc=clampd((s->tzw-tn-to)/sl,-fl0,fl0);
  D ex1=-sy/sl,ey1=sx/sl;Fn[0]+=fc*ex1;Fn[1]+=fc*ey1;Fo[0]-=fc*ex1;Fo[1]-=fc*ey1;}
 for(int side=0;side<2;side++){Leg*G=&L[side];if(side==sw&&!ds){for(int k=0;k<6;k++){tau[side*6+5-k]=tsw[k];out[side*6+5-k]=clampd(tsw[k]/TMAX[k],-1,1);}continue;}
  D Fk[3],Mk[3],rk[3];const D*cq=side==st?cn:co;for(int i=0;i<3;i++){Fk[i]=side==st?Fn[i]:Fo[i];rk[i]=P[i]-cq[i];}
  cr(rk,Fk,Mk);for(int i=0;i<3;i++)Mk[i]=-Mk[i];Mk[2]+=side==st?tn:to;
  if(side==st){D e0=clampd(par[P_KSL]*(G->vank[0]),-150,150),e1=clampd(par[P_KSL]*(G->vank[1]),-150,150);Fk[0]+=e0;Fk[1]+=e1;Mk[1]+=(G->ank[2]-P[2])*e0;Mk[0]-=(G->ank[2]-P[2])*e1;
   Mk[2]+=(G->ank[0]-P[0])*e1-(G->ank[1]-P[1])*e0+clampd(par[P_KSL]*0.03*G->w[2],-25,25);}
  D tl[6];for(int k=0;k<6;k++){D r[3],m[3];for(int i=0;i<3;i++)r[i]=P[i]-G->p[k][i];
   cr(r,Fk,m);for(int i=0;i<3;i++)m[i]+=Mk[i];
   for(int l=0;l<2;l++)if(NJ[l]<=k){D gg[3]={0,0,LM[l]*g},rr[3],oo[3];for(int i=0;i<3;i++)rr[i]=G->c[l][i]-G->p[k][i];cr(rr,gg,oo);for(int i=0;i<3;i++)m[i]+=oo[i];}
   tl[k]=-dt3(G->a[k],m)+1.8*G->dq[k]*0.8;}
  if(side==st){D Rd[3][3];rot(2,fy,Rd);D eo[3]={0,0,0};for(int k=0;k<3;k++){D a[3]={G->R[0][k],G->R[1][k],G->R[2][k]},bb[3]={Rd[0][k],Rd[1][k],Rd[2][k]},o2[3];cr(a,bb,o2);for(int i=0;i<3;i++)eo[i]+=0.5*o2[i];}
   for(int k=4;k<6;k++){D ea=dt3(eo,G->a[k]),wa=dt3(G->w,G->a[k]);D lim=k==4?60:25;tl[k]+=clampd((k==4?par[P_KFP]:par[P_KFP]*0.4)*ea-(k==4?4:1.5)*wa,-lim,lim);}}
  for(int k=0;k<6;k++){D x=tl[k];
   tau[side*6+5-k]=x;out[side*6+5-k]=clampd(x/TMAX[k],-1,1);}
 }
 /* flat-foot tilt -> imu bias */
 Leg*G=&L[st];D fpit=-asin(clampd(cf*G->R[2][0]*0+G->R[2][0],-1,1)),frol=atan2(G->R[2][1],G->R[2][2]);
 if(par[P_BIAS]>0&&ph>BL+0.03&&ph<0.8*T&&con[st]>0.5&&fabs(fpit)<0.35&&fabs(frol)<0.3){
  /* foot frame tilt to body frame */ D a=fy-yw;D bp=cos(a)*fpit+sin(a)*frol,br=cos(a)*frol-sin(a)*fpit;
  s->bp+=par[P_BIAS]*dt*clampd(bp,-.1,.1);s->br+=par[P_BIAS]*dt*clampd(br,-.1,.1);}
 D*z=s->dbg;z[0]=st;z[1]=ph;z[2]=ex;z[3]=ey;z[4]=ux;z[5]=uy;z[6]=fpit;z[7]=frol;z[8]=s->bp;z[9]=s->br;z[10]=s->zoff;z[11]=pd[0]-W->ank[0];z[12]=pd[1]-W->ank[1];z[13]=pd[2]-W->ank[2];z[14]=F[0];z[15]=F[1];z[16]=F[2];z[17]=cos(s->psi)*v[0]+sin(s->psi)*v[1];z[18]=s->vd;z[19]=hypot(G->vank[0],G->vank[1]);z[20]=s->nstep;z[21]=Tl;z[22]=fl;z[23]=hc;z[24]=s->psi;z[8]=s->bp;z[23]=vc;z[22]=fl;{D a=com[0]-L[st].ank[0],b=com[1]-L[st].ank[1];z[25]=cp*a+sp*b;z[26]=-sp*a+cp*b;z[8]=s->bp;z[9]=s->br;z[12]=s->zi;z[10]=s->mpi;z[11]=s->mri;z[27]=cp*vcom[0]+sp*vcom[1];z[28]=-sp*vcom[0]+cp*vcom[1];z[29]=cp*F[0]+sp*F[1];z[30]=-sp*F[0]+cp*F[1];a=cop[0]-L[st].ank[0];b=cop[1]-L[st].ank[1];z[31]=cp*a+sp*b;z[32]=-sp*a+cp*b;z[33]=pt;z[34]=wp;z[35]=P[2];z[36]=v[2];z[37]=yw;z[38]=con[st]*10+con[sw];z[39]=cp*G->vank[0]+sp*G->vank[1];z[40]=-sp*G->vank[0]+cp*G->vank[1];z[41]=F[2];z[42]=fpit;z[43]=G->ank[2];z[44]=W->ank[2];z[45]=cp*W->vank[0]+sp*W->vank[1];z[46]=fy;z[47]=s->tzw;}
}
