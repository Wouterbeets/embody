// Whole-body inverse-dynamics walker (LIP foot placement). See controller.py
#include <math.h>
#include <string.h>
typedef double D;
#define G 9.81
#define F3 for(int i=0;i<3;i++)
static inline void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static inline D dot(const D*a,const D*b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static inline D clip(D x,D a,D b){return x<a?a:x>b?b:x;}
static void mv(const D R[9],const D*v,D*o){D t[3];F3 t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];F3 o[i]=t[i];}
static void mtv(const D R[9],const D*v,D*o){D t[3];F3 t[i]=R[i]*v[0]+R[3+i]*v[1]+R[6+i]*v[2];F3 o[i]=t[i];}
static void mm(const D*A,const D*B,D*C){D t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,t,sizeof t);}
static void rot(int ax,D a,D*R){D c=cos(a),s=sin(a);D X[9]={1,0,0,0,c,-s,0,s,c},Y[9]={c,0,s,0,1,0,-s,0,c},Z[9]={c,-s,0,s,c,0,0,0,1};memcpy(R,ax==0?X:ax==1?Y:Z,72);}
static int solve(int n,D*A,D*b){ // gaussian elimination, A n*n row major
 for(int c=0;c<n;c++){int p=c;for(int r=c+1;r<n;r++)if(fabs(A[r*n+c])>fabs(A[p*n+c]))p=r;
  if(fabs(A[p*n+c])<1e-9)return 0;
  if(p!=c){for(int k=0;k<n;k++){D t=A[c*n+k];A[c*n+k]=A[p*n+k];A[p*n+k]=t;}D t=b[c];b[c]=b[p];b[p]=t;}
  for(int r=c+1;r<n;r++){D f=A[r*n+c]/A[c*n+c];for(int k=c;k<n;k++)A[r*n+k]-=f*A[c*n+k];b[r]-=f*b[c];}}
 for(int r=n-1;r>=0;r--){for(int k=r+1;k<n;k++)b[r]-=A[r*n+k]*b[k];b[r]/=A[r*n+r];}return 1;}

static const int AX[6]={2,0,1,1,1,0};
static const D TMAX[6]={90,140,180,180,110,80};
static const D ARM=0.08,DMP=1.8;
// tunables
enum{P_V,P_T,P_Z,P_W,P_LIFT,P_KPO,P_KDO,P_KPZ,P_KDZ,P_KPS,P_KDS,P_ACC,P_TURN,P_COMZ,P_MB,P_COPG,P_KI,P_MU,P_CX,P_YM,P_TA,P_N};
static D P[32]={1.8,0.33,0.86,0.20,0.09,250,28,200,25,500,40,0.8,0.9,0.18,31,1.0,0.5,0.8,0};
void setp(const D*p,int n){for(int i=0;i<n;i++)P[i]=p[i];}

typedef struct{D m,I[3],c[3];}Body;
static Body BB={31,{1.3,1.1,.5},{0,0,.18}},BL[3]={{4.5,{.06,.06,.01},{0,0,-.2}},{3,{.04,.04,.005},{0,0,-.2}},{1.2,{.001,.004,.004},{.035,0,-.04}}};
// kinematics
static D bp[3],bv[3],bw[3],RB[9];
static D jp[2][6][3],ja[2][6][3],RL[2][3][9],fp[2][3],fv[2][3],fw[2][3];
static D J[2][36]; // rows lin3, ang3 at ankle(sole-centre ref = ankle point)
static const int BJ[3]={2,3,5}; // joint after which body hangs
static void kin(const D*p,const D*v,const D*rpy,const D*wb,const D*q,const D*dq){
 D A[9],B[9];rot(2,rpy[2],A);rot(1,rpy[1],B);mm(A,B,RB);rot(0,rpy[0],B);mm(RB,B,RB);
 F3{bp[i]=p[i];bv[i]=v[i];}mv(RB,wb,bw);
 for(int s=0;s<2;s++){D R[9],x[3],off[3]={0,s?-.105:.105,-.06};memcpy(R,RB,72);mv(R,off,x);F3 x[i]+=p[i];
  for(int j=0;j<6;j++){
   if(j==3||j==4){D o[3]={0,0,-.4};mv(R,o,o);F3 x[i]+=o[i];}
   F3{jp[s][j][i]=x[i];ja[s][j][i]=R[3*i+AX[j]];}
   rot(AX[j],q[6*s+j],A);mm(R,A,R);
   for(int b=0;b<3;b++)if(BJ[b]==j)memcpy(RL[s][b],R,72);}
  F3 fp[s][i]=x[i];
  D r[3];F3 r[i]=x[i]-bp[i];cross(bw,r,fv[s]);F3{fv[s][i]+=bv[i];fw[s][i]=bw[i];}
  for(int j=0;j<6;j++){D l[3];F3 r[i]=x[i]-jp[s][j][i];cross(ja[s][j],r,l);
   F3{J[s][i*6+j]=l[i];J[s][(3+i)*6+j]=ja[s][j][i];fv[s][i]+=l[i]*dq[6*s+j];fw[s][i]+=ja[s][j][i]*dq[6*s+j];}}
 }}
// forward accel + newton euler. ab,alb: base acc(world), qdd. out: total F, M about base origin, joint torque; also foot acc
static D FAL[2][3],FAA[2][3];
static void addbody(const Body*b,const D*R,const D*o,const D*ao,const D*w,const D*al,D*F,D*N,D*c){
 D r[3],t[3],u[3];mv(R,b->c,r);cross(al,r,t);cross(w,r,u);cross(w,u,u);F3{c[i]=o[i]+r[i];F[i]=b->m*(ao[i]+t[i]+u[i]);}F[2]+=b->m*G;
 D wl[3],all[3],Iw[3],n[3];mtv(R,w,wl);mtv(R,al,all);F3 Iw[i]=b->I[i]*wl[i];cross(wl,Iw,n);F3 n[i]+=b->I[i]*all[i];mv(R,n,N);}
static void id(const D*ab,const D*alb,const D*dq,const D*qdd,D*Ft,D*Mt,D*tau){
 D F[3],N[3],c[3],r[3],t[3];addbody(&BB,RB,bp,ab,bw,alb,F,N,c);F3 r[i]=c[i]-bp[i];cross(r,F,t);F3{Ft[i]=F[i];Mt[i]=N[i]+t[i];}
 for(int s=0;s<2;s++){D w[3],al[3],a[3],x[3];F3{w[i]=bw[i];al[i]=alb[i];a[i]=ab[i];x[i]=bp[i];}
  D bF[3][3],bN[3][3],bc[3][3];int b=0;
  for(int j=0;j<6;j++){F3 r[i]=jp[s][j][i]-x[i];cross(al,r,t);D u[3];cross(w,r,u);cross(w,u,u);F3{a[i]+=t[i]+u[i];x[i]=jp[s][j][i];}
   D qd=dq[6*s+j],qa=qdd[6*s+j];cross(w,ja[s][j],t);F3{al[i]+=ja[s][j][i]*qa+t[i]*qd;}F3 w[i]+=ja[s][j][i]*qd;
   if(b<3&&BJ[b]==j){D o[3];F3 o[i]=x[i];addbody(&BL[b],RL[s][b],o,a,w,al,bF[b],bN[b],bc[b]);b++;}}
  F3{FAL[s][i]=a[i];FAA[s][i]=al[i];}
  for(b=0;b<3;b++){F3 r[i]=bc[b][i]-bp[i];cross(r,bF[b],t);F3{Ft[i]+=bF[b][i];Mt[i]+=bN[b][i]+t[i];}}
  for(int j=0;j<6;j++){D s0=0;for(b=0;b<3;b++)if(BJ[b]>=j){F3 r[i]=bc[b][i]-jp[s][j][i];cross(r,bF[b],t);s0+=dot(ja[s][j],t)+dot(ja[s][j],bN[b]);}tau[6*s+j]=s0;}
 }}
static void addL(const Body*b,const D*R,const D*w,const D*x,const D*v,D*L){D wl[3],l[3];mtv(R,w,wl);F3 wl[i]*=b->I[i];mv(R,wl,l);D t[3];cross(x,v,t);F3 L[i]+=l[i]+b->m*t[i];}
static D LC[3],MT;
static void comcalc(const D*dq,D*c,D*vc){D M=BB.m,r[3],t[3];mv(RB,BB.c,r);cross(bw,r,t);F3 LC[i]=0;{D v[3];F3 v[i]=bv[i]+t[i];addL(&BB,RB,bw,r,v,LC);}F3{c[i]=BB.m*(bp[i]+r[i]);vc[i]=BB.m*(bv[i]+t[i]);}
 for(int s=0;s<2;s++)for(int b=0;b<3;b++){D x[3],v[3];mv(RL[s][b],BL[b].c,x);int k=b==0?2:b==1?3:4;F3 x[i]+=jp[s][k][i];
  D wbod[3];F3 r[i]=x[i]-bp[i];cross(bw,r,v);F3{v[i]+=bv[i];wbod[i]=bw[i];}for(int j=0;j<=BJ[b];j++){F3 wbod[i]+=ja[s][j][i]*dq[6*s+j];F3 r[i]=x[i]-jp[s][j][i];cross(ja[s][j],r,t);F3 v[i]+=t[i]*dq[6*s+j];}
  F3 r[i]=x[i]-bp[i];addL(&BL[b],RL[s][b],wbod,r,v,LC);
  F3{c[i]+=BL[b].m*x[i];vc[i]+=BL[b].m*v[i];}M+=BL[b].m;}
 F3{c[i]/=M;vc[i]/=M;}MT=M;F3 r[i]=c[i]-bp[i];cross(r,vc,t);F3 LC[i]-=M*t[i];}

// gait state
static int st=0,init=0;static D tph,sw0[3],swy0,swp0,swr0,vdc[2],head,tgt[2],integ[2],bias[2],zi,vavg[2],slip,mu;static D lastT;static D stp[2];static int nstep;static D Tc=.33,trb;static D kg[2]={1,1},vexp,dz;static D lam;
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
void reset(void){init=0;bias[0]=bias[1]=0;}
static void footrp(int s,D*y,D*p,D*r){D*R=RL[s][2];*y=atan2(R[3],R[0]);*p=asin(clip(-R[6],-1,1));*r=atan2(R[7],R[8]);}
static void beginstep(int stance,D z){st=stance;tph=0;Tc=P[P_T];int w=1-st;F3 sw0[i]=fp[w][i];footrp(w,&swy0,&swp0,&swr0);tgt[0]=tgt[1]=1e9;stp[0]=fp[st][0];stp[1]=fp[st][1];nstep++;}
// in: t(s) p3 v3 rpy3 w3 q12 dq12 contact2 goal2  => 1+12+24+4=41
void step(const D*in,D*out,D*dbg){
 const D dt=.002;D t=in[0];D p[3],v[3],rpy[3];const D*q=in+13,*dq=in+25,*con=in+37,*goal=in+39;
 F3{p[i]=in[1+i];v[i]=in[4+i];rpy[i]=in[7+i];}
 rpy[0]-=bias[0];rpy[1]-=bias[1];
 BB.m=P[P_MB];BB.c[2]=P[P_COMZ];BB.c[0]=P[P_CX];
 kin(p,v,rpy,in+10,q,dq);
 D c[3],vc[3];comcalc(dq,c,vc);
 if(!init){init=1;nstep=0;head=rpy[2];vdc[0]=vdc[1]=integ[0]=integ[1]=0;zi=0;slip=0;mu=.8;trb=0;vexp=v[2];vavg[0]=vavg[1]=0;beginstep(1,0);}
 D floorz=0;
 // desired velocity
 D gx=goal[0]-p[0],gy=goal[1]-p[1],gd=hypot(gx,gy);D gdir=gd>.05?atan2(gy,gx):head;
 D he=wrap(gdir-head);head=wrap(head+clip(3*he,-P[P_TURN],P[P_TURN])*dt);
 {D ye=wrap(head-rpy[2]);if(fabs(ye)>.6)head=wrap(rpy[2]+clip(ye,-.6,.6));he=wrap(gdir-head);}
 D gm=fmax(kg[0],kg[1]);D weak=clip((gm-1.1)/.5,0,1);
 D vm=P[P_V]*(1-.25*weak)*(1-.4*trb)*clip(1.15-.6*fabs(he),.35,1);
 D sp=hypot(vdc[0],vdc[1]);D sd=sp+clip(vm-sp,-1.5*dt,P[P_ACC]*dt);
 if(t<0.0)sd=0;
 D mdir=head+clip(he,-.5,.5);
 vdc[0]=sd*cos(mdir);vdc[1]=sd*sin(mdir);
 // step timing
 D T=Tc;tph=(tph/T*T)+dt;int sw=1-st;
 D h=clip(c[2]-floorz,.6,1.2),om=sqrt(G/h);
 D ch=cos(head),sh=sin(head);
 if((tph>.65*T&&con[sw]>.5)||tph>T+.12){beginstep(sw,0);sw=1-st;}
 D ve[2]={vc[0]+LC[1]/(MT*h),vc[1]-LC[0]/(MT*h)};D xi[2]={c[0]+ve[0]/om,c[1]+ve[1]/om};
 for(int i=0;i<2;i++){vavg[i]+=(vc[i]-vavg[i])*dt/.6;integ[i]=clip(integ[i]*(sd<vm-.02?.998:1)+(sd<vm-.02?0:1)*P[P_KI]*(vdc[i]-vavg[i])*dt,-.15,.15);}
 D vx=vdc[0]+integ[0],vy=vdc[1]+integ[1];
 D rem=fmax(T-.01-tph,0),e=exp(om*rem),eT=exp(om*T);
 // foot centre reference for cop: ankle projected + 0.035 forward
 D fy,fpi,fr;footrp(st,&fy,&fpi,&fr);
 D cf=cos(fy),sf=sin(fy);D ax=fp[st][0],ay=fp[st][1];
 D sgn=sw==0?1:-1; // swing on left => +y
 // offsets xi relative to the foot at touchdown
 D bL=1/(eT-1);D wb=P[P_W]/(1+eT);
 // xi_end nominal rel. to new foot: forward vT/(e-1); lateral inward
 D nx=vx*T*bL + sgn*wb*sh, ny=vy*T*bL - sgn*wb*ch;
 // desired CoP to bring xi to the nominal location : nominal next foot relative to stance foot
 D Sx=vx*T - sgn*P[P_W]*sh, Sy=vy*T + sgn*P[P_W]*ch;
 D cx=ax+.03*cf,cy=ay+.03*sf; // nominal cop
 D rx=cx+Sx+nx,ry=cy+Sy+ny; // xi reference at end of step
 D e2=exp(om*fmax(rem,.08));
 D px=(rx-xi[0]*e2)/(1-e2),py=(ry-xi[1]*e2)/(1-e2);
 px=cx+P[P_COPG]*(px-cx);py=cy+P[P_COPG]*(py-cy);
 D lx=(px-ax)*cf+(py-ay)*sf,ly=-(px-ax)*sf+(py-ay)*cf;lx=clip(lx,-.05,.105);ly=clip(ly,-.04,.04);
 px=ax+lx*cf-ly*sf;py=ay+lx*sf+ly*cf;
 // predicted xi at end
 D ex=px+(xi[0]-px)*e,ey=py+(xi[1]-py)*e;
 D tx=ex-nx-.03*ch,ty=ey-ny-.03*sh; // ankle target
 // limits relative to stance foot in heading frame
 {D dx=tx-ax,dy=ty-ay;D l=dx*ch+dy*sh,m=(-dx*sh+dy*ch)*sgn;l=clip(l,-.7,1.0);
  {D b=fmax(m-.36,.08-m);D k_=clip(b/.15,0,1);trb=k_>trb?trb+(k_-trb)*dt/.03:trb*(1-dt/.6);
   D ph_=tph/T;if(ph_<.75){D Tn=P[P_T]*(1-.25*k_);if(Tn<Tc){Tc+=(Tn-Tc)*dt/.03;tph=ph_*Tc;T=Tc;rem=fmax(T-.01-tph,0);}}}
  m=clip(m,.13,.6);tx=ax+l*ch-sgn*m*sh;ty=ay+l*sh+sgn*m*ch;}
 {D hx=p[0]+v[0]*rem-sgn*.105*sh,hy=p[1]+v[1]*rem+sgn*.105*ch,hh=p[2]-.06-floorz-.06;D R=sqrt(fmax(.78*.78-hh*hh,.01));D dx=tx-hx,dy=ty-hy,d=hypot(dx,dy);if(d>R){tx=hx+dx*R/d;ty=hy+dy*R/d;}}
 if(tgt[0]>1e8){tgt[0]=tx;tgt[1]=ty;}
 D k=rem<.05?dt/.05:dt/.02;tgt[0]+=k*(tx-tgt[0]);tgt[1]+=k*(ty-tgt[1]);
 // swing reference
 D ph=clip(tph/T,0,1),s,sd1,sdd;{const D a=.42,V=1/(1-a);if(ph<a){s=V*ph*ph/2/a;sd1=V*ph/a;sdd=V/a;}else if(ph<1-a){s=V*(ph-a/2);sd1=V;sdd=0;}else{D z=1-ph;s=1-V*z*z/2/a;sd1=V*z/a;sdd=-V/a;}if(tph>=T)sd1=sdd=0;sd1/=T;sdd/=T*T;}
 D xr[3],vr[3],ar[3];D dd[3]={tgt[0]-sw0[0],tgt[1]-sw0[1],floorz+.06-sw0[2]};
 F3{xr[i]=sw0[i]+s*dd[i];vr[i]=sd1*dd[i];ar[i]=sdd*dd[i];}
 D H=P[P_LIFT];D sn=sin(M_PI*ph),cs=cos(M_PI*ph);
 xr[2]+=H*sn*sn;if(tph<T){vr[2]+=H*2*sn*cs*M_PI/T;ar[2]+=H*2*(cs*cs-sn*sn)*M_PI*M_PI/T/T;}
 else{xr[2]-=.5*(tph-T);vr[2]-=.5;}
 // swing foot orientation error (world)
 D wy=wrap(wrap(rpy[2]+clip(wrap(head-rpy[2]),-.35,.35))-swy0);D yr=swy0+s*wy,pr=swp0*(1-clip(ph*2.5,0,1)),rr=swr0*(1-clip(ph*2.5,0,1));
 {D sp_=asin(clip(-RL[sw][1][6],-1,1));pr=fmax(pr,sp_-.6);}
 D A[9],B[9],Rd[9];rot(2,yr,A);rot(1,pr,B);mm(A,B,Rd);rot(0,rr,B);mm(Rd,B,Rd);
 D eo[3]={0,0,0};{D*R=RL[sw][2];for(int j=0;j<3;j++){D a[3]={R[j],R[3+j],R[6+j]},b[3]={Rd[j],Rd[3+j],Rd[6+j]},x[3];cross(a,b,x);F3 eo[i]+=.5*x[i];}}
 D at[6];F3{at[i]=ar[i]+P[P_KPS]*(xr[i]-fp[sw][i])+P[P_KDS]*(vr[i]-fv[sw][i]);at[3+i]=700*eo[i]-45*fw[sw][i];}
 at[5]+=45*sd1*wy;
 for(int i=0;i<6;i++)at[i]=clip(at[i],i<3?-150:-500,i<3?150:500);
 // base
 D Rb[9];rot(2,head,Rb);D eb[3]={0,0,0};
 {D lean=0.0;D X[9];rot(1,lean,X);mm(Rb,X,Rb);for(int j=0;j<3;j++){D a[3]={RB[j],RB[3+j],RB[6+j]},b[3]={Rb[j],Rb[3+j],Rb[6+j]},x[3];cross(a,b,x);F3 eb[i]+=.5*x[i];}}
 D alb[3];F3 alb[i]=clip(P[P_KPO]*eb[i]-P[P_KDO]*bw[i],-60,60)*(i==2?.5:1);
 D zr=P[P_Z]+.02*weak+floorz;{D d=hypot(jp[st][2][0]-fp[st][0],jp[st][2][1]-fp[st][1]);D zc=sqrt(fmax(.77*.77-d*d,.25))+.12+floorz;zr=fmin(zr,zc);}D ez=zr-bp[2];zi=clip(zi+5*ez*dt*(con[st]>.5),-3,3.5);
 zi*=1-weak*dt/.1;
 vexp+=20*(bv[2]-vexp)*dt;dz=20*(bv[2]-vexp);
 if(con[st]>.5&&tph>.06){D d_=dz<-1?dz+1:dz>1.5?.5*(dz-1.5):0;if(bp[2]>zr+.02&&d_<0)d_=0;kg[st]=clip(kg[st]+(-d_/G/.08+(ez>0?10:6)*(ez-.004))*dt,1,2.4);}
 zr+=.0;
 D az=clip(P[P_KPZ]*ez-P[P_KDZ]*bv[2]+zi,-7,6);
 vexp+=az*dt;
 // three evaluations of ID
 D W[3][6],TA[3][12],Q[3][12];
 D zero[12]={0},ta[12];D Ft[3],Mt[3];D FF[3],MM[3],tau[12],qdd[12],pc[3]={px,py,floorz},t0[12],F0[3];D a0=at[0],a1=at[1];lam=1;
 D al2=alb[2],alz=0,m1=0,a1z=0;
 for(int pass=0;pass<6;pass++){alb[2]=al2+alz;
  if(pass==0){at[0]=at[1]=0;}
  else if(pass<=4){at[0]=a0;at[1]=a1;}
  else{D l=1;for(int i=0;i<12;i++){int j=i%6;if(j<1||j>3||(j==3&&i/6==st))continue;D m=.93*TMAX[j],d=tau[i]-t0[i];if(fabs(tau[i])>m&&fabs(tau[i])>fabs(t0[i])){D k_=fabs(d)<1e-6?1:((d>0?m:-m)-t0[i])/d;l=fmin(l,k_);}}
   if(l>=1)break;lam=fmax(l,.25);at[0]=a0*lam;at[1]=a1*lam;}
 for(int kx=0;kx<3;kx++){D ab[3]={kx==1,kx==2,az};
  id(ab,alb,dq,zero,Ft,Mt,ta); // gives foot acc w/o qdd
  for(int sd_=0;sd_<2;sd_++){D b[6],AA[36];memcpy(AA,J[sd_],sizeof AA);
   for(int i=0;i<3;i++){b[i]=(sd_==sw?at[i]:0)-FAL[sd_][i];b[3+i]=(sd_==sw?at[3+i]:0)-FAA[sd_][i];}
   // damped least squares
   D N_[36],g[6];for(int i=0;i<6;i++){g[i]=0;for(int m=0;m<6;m++)g[i]+=AA[m*6+i]*b[m]*(m<3?4:.3);for(int j=0;j<6;j++){D x=0;for(int m=0;m<6;m++)x+=AA[m*6+i]*AA[m*6+j]*(m<3?4:.3);N_[i*6+j]=x+(i==j?.004:0);}}
   if(sd_==sw){D qk=q[6*sw+3],w=clip((.4-qk)/.3,0,1);w=w*w*.6;D ph_=tph/T,w2=.8*clip((.35-ph_)/.2,0,1)*clip((.9-qk)/.4,0,1);N_[21]+=w+w2;g[3]+=w*clip(400*(.4-qk)-20*dq[6*sw+3],-50,250)+w2*clip(400*(1.-qk)-20*dq[6*sw+3],-50,300);}
   solve(6,N_,g);for(int j=0;j<6;j++)Q[kx][6*sd_+j]=clip(g[j],-600,600);}
  id(ab,alb,dq,Q[kx],Ft,Mt,TA[kx]);F3{W[kx][i]=Ft[i];W[kx][3+i]=Mt[i];}}
 // moment about cop point zero in x,y : M_c = Mt + (bp-c)xF
 D Mc[3][3];for(int kx=0;kx<3;kx++){D r[3],x[3];F3 r[i]=bp[i]-pc[i];cross(r,W[kx],x);F3 Mc[kx][i]=W[kx][3+i]+x[i];}
 D A2[4]={Mc[1][0]-Mc[0][0],Mc[2][0]-Mc[0][0],Mc[1][1]-Mc[0][1],Mc[2][1]-Mc[0][1]},b2[2]={-Mc[0][0],-Mc[0][1]};
 solve(2,A2,b2);b2[0]=clip(b2[0],-12,12);b2[1]=clip(b2[1],-12,12);
 F3{FF[i]=W[0][i]+b2[0]*(W[1][i]-W[0][i])+b2[1]*(W[2][i]-W[0][i]);MM[i]=Mc[0][i]+b2[0]*(Mc[1][i]-Mc[0][i])+b2[1]*(Mc[2][i]-Mc[0][i]);}
 for(int i=0;i<12;i++){tau[i]=TA[0][i]+b2[0]*(TA[1][i]-TA[0][i])+b2[1]*(TA[2][i]-TA[0][i]);qdd[i]=Q[0][i]+b2[0]*(Q[1][i]-Q[0][i])+b2[1]*(Q[2][i]-Q[0][i]);}
 // friction
 D fh=hypot(FF[0],FF[1]),fm=mu*fmax(FF[2],0);if(fh>fm&&fh>1){FF[0]*=fm/fh;FF[1]*=fm/fh;}
 MM[0]=MM[1]=0;{D ed=fmin(lx+.08,.15-lx);D ml=P[P_YM]*fmax(FF[2],100),M=MM[2],goalM=clip(M,-ml,ml);if(pass==1){m1=M;a1z=alz;alz+=(goalM-M)/1.3;}else if(pass==2){D sl=fabs(alz-a1z)>1e-6?(M-m1)/(alz-a1z):1.3;if(sl<.3)sl=.3;alz+=(clip(m1,-ml,ml)-M)/sl;}MM[2]=clip(M,-1.15*ml,1.15*ml);}
 for(int j=0;j<6;j++){D r[3],x[3];F3 r[i]=pc[i]-jp[st][j][i];cross(r,FF,x);F3 x[i]+=MM[i];tau[6*st+j]-=dot(ja[st][j],x);}
 for(int i=0;i<12;i++){int j=i%6;D l=(i/6==st&&0)?0:1;tau[i]+=l*(ARM*qdd[i])+DMP*dq[i];}
 if(pass==0){alz=0;}
 if(pass==3){double hx=tau[6*st+2],m=.9*TMAX[2];alb[1]+=clip((hx-clip(hx,-m,m))/2.2,-P[P_TA],P[P_TA]);}
 if(pass==0)memcpy(t0,tau,sizeof t0);}
 for(int k_=0;k_<2;k_++)tau[6*k_+3]*=kg[k_];
 {D qk=q[6*st+3],d_=dq[6*st+3];if(qk<.22)tau[6*st+3]+=400*(.22-qk)-(d_<0?8*d_*clip((.22-qk)/.1,0,1):0);}
 for(int i=0;i<12;i++)out[i]=clip(tau[i]/TMAX[i%6],-1,1);
 // orientation bias from flat stance foot
 if(con[st]>.5&&tph>.25*T&&tph<.65*T){D Rt[9];rot(2,-fy,A);mm(A,RL[st][2],Rt); // small tilt in foot heading frame
  D px_=asin(clip(Rt[2],-1,1)),rx_=asin(clip(Rt[7],-1,1));
  // to body-yaw frame
  D dy=fy-rpy[2];D ex_=rx_*cos(dy)-px_*sin(dy),ey_=rx_*sin(dy)+px_*cos(dy);
  bias[0]=clip(bias[0]+clip(ex_,-.05,.05)*dt/1.0,-.4,.4);bias[1]=clip(bias[1]+clip(ey_,-.05,.05)*dt/1.0,-.4,.4);}
 dbg[0]=st;dbg[1]=tph;dbg[2]=fp[0][0];dbg[3]=fp[0][1];dbg[4]=fp[0][2];dbg[5]=fp[1][0];dbg[6]=fp[1][1];dbg[7]=fp[1][2];dbg[8]=xi[0];dbg[9]=xi[1];dbg[10]=tgt[0];dbg[11]=tgt[1];dbg[12]=lx;dbg[13]=ly;dbg[14]=bias[0];dbg[15]=bias[1];dbg[16]=fpi;dbg[17]=fr;dbg[18]=FF[0];dbg[19]=FF[1];dbg[20]=FF[2];dbg[21]=head;dbg[22]=sd;dbg[23]=hypot(fv[st][0],fv[st][1]);dbg[24]=fmax(kg[0],kg[1])*100+zi/10;
 {D ch_=cos(head),sh_=sin(head);D a=xi[0]-fp[st][0],b=xi[1]-fp[st][1];dbg[25]=a*ch_+b*sh_;dbg[26]=-a*sh_+b*ch_;a=rx-fp[st][0];b=ry-fp[st][1];dbg[27]=a*ch_+b*sh_;dbg[28]=-a*sh_+b*ch_;a=xr[0]-fp[sw][0];b=xr[1]-fp[sw][1];dbg[29]=a*ch_+b*sh_;dbg[30]=-a*sh_+b*ch_;dbg[31]=xr[2]-fp[sw][2];dbg[32]=fp[sw][2]-floorz-.06;a=tgt[0]-fp[st][0];b=tgt[1]-fp[st][1];dbg[33]=a*ch_+b*sh_;dbg[34]=-a*sh_+b*ch_;D ms=0,mw=0;for(int j=0;j<6;j++){D o=fabs(out[6*st+j]);if(o>ms){ms=o;dbg[36]=j;}o=fabs(out[6*sw+j]);if(o>mw){mw=o;dbg[37]=j;}}dbg[35]=ms;dbg[38]=mw;dbg[39]=vc[0]*ch_+vc[1]*sh_;dbg[40]=asin(clip(-RL[sw][2][6],-1,1));dbg[41]=lam;dbg[42]=con[st];}
}
