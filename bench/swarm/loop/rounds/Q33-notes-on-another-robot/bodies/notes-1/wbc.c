#include <math.h>
#include <string.h>
#include <complex.h>
#undef I
#define G 9.81
typedef double D; typedef double complex C;
#define NV 18
#define NX 42
/* ---------- parameters (set from python) ---------- */
enum {P_V,P_T,P_W,P_Z,P_H,P_PIV,P_CB,P_CF,P_CS,P_KCP,P_ACC,P_TD,P_MT,P_ZT,P_MU,P_LEAN,P_RMAX,P_ALAT,P_WSW,P_WYAW,P_VZUP,P_IFF,P_IXX,P_IYY,P_IZZ,P_ADAPT,P_KNEEMIN,P_LAUNCH,P_TDV,P_VMINF,P_ZS,P_XT,P_HZ,P_L1,P_L2,P_M1,P_M2,P_MF,P_C1,P_C2,P_XF,P_ZF,P_DMP,P_WSL,P_PASS,P_WSY,P_ILO,P_VWK,P_ZEND,P_CMIN,P_SLOW,P_VICE,P_MUICE,P_KACC,P_VPUSH,NP};
D P[64];
void setp(const D*p,int n){for(int i=0;i<n;i++)P[i]=p[i];}
static const D LIM[12]={60,95,240,240,190,120,60,95,240,240,190,120};
static inline void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mm(const D*A,const D*B,D*R){D t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(R,t,72);}
static void mv(const D*A,const D*v,D*r){D a=A[0]*v[0]+A[1]*v[1]+A[2]*v[2],b=A[3]*v[0]+A[4]*v[1]+A[5]*v[2],c=A[6]*v[0]+A[7]*v[1]+A[8]*v[2];r[0]=a;r[1]=b;r[2]=c;}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);R[0]=R[4]=R[8]=1;
 if(ax==0){R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}else if(ax==1){R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
/* ---------- QP: min .5x'Hx+g'x, G x>=b ; Goldfarb-Idnani ---------- */
static int qp(int n,D H[NX][NX],D*g,int m,D Gm[][NX],D*b,D*x,int*act,int*nact){
 static D L[NX][NX],J[NX][NX],R[NX][NX];D d[NX],z[NX],r[NX],u[NX+1];int A[NX+1],q=0;static char in[128];
 for(int j=0;j<n;j++){D s=H[j][j];for(int k=0;k<j;k++)s-=L[j][k]*L[j][k];if(s<=1e-12)return -2;s=sqrt(s);L[j][j]=s;
  for(int i=j+1;i<n;i++){D t=H[i][j];for(int k=0;k<j;k++)t-=L[i][k]*L[j][k];L[i][j]=t/s;}}
 /* J=L^-T */
 for(int c=0;c<n;c++){for(int i=0;i<n;i++)J[c][i]=0; /* column c of L^-1 => row c of J */
  for(int i=c;i<n;i++){D s=(i==c);for(int k=c;k<i;k++)s-=L[i][k]*J[c][k];J[c][i]=s/L[i][i];}}
 /* x=-J J' g */
 for(int k=0;k<n;k++){D s=0;for(int i=0;i<=k;i++)s+=J[i][k]*g[i];d[k]=-s;}
 for(int i=0;i<n;i++){D s=0;for(int k=i;k<n;k++)s+=J[i][k]*d[k];x[i]=s;}
 memset(in,0,sizeof in);
 for(int it=0;it<150;it++){
  int p=-1;D w=-1e-7;for(int i=0;i<m;i++)if(!in[i]){D s=-b[i];for(int k=0;k<n;k++)s+=Gm[i][k]*x[k];if(s<w){w=s;p=i;}}
  if(p<0){*nact=q;for(int i=0;i<q;i++)act[i]=A[i];return it;}
  D up=0;D s=w;
  for(int it2=0;it2<100;it2++){
   for(int k=0;k<n;k++)d[k]=0;for(int i=0;i<n;i++){D gi=Gm[p][i];if(gi!=0)for(int k=0;k<n;k++)d[k]+=J[i][k]*gi;}
   for(int i=0;i<n;i++){D t=0;for(int k=q;k<n;k++)t+=J[i][k]*d[k];z[i]=t;}
   for(int i=q-1;i>=0;i--){D t=d[i];for(int k=i+1;k<q;k++)t-=R[i][k]*r[k];r[i]=t/R[i][i];}
   D t1=1e300;int l=-1;for(int i=0;i<q;i++)if(r[i]>1e-12){D t=u[i]/r[i];if(t<t1){t1=t;l=i;}}
   D zz=0;for(int k=q;k<n;k++)zz+=d[k]*d[k];
   D t2=zz>1e-13?-s/zz:1e300;D t=t1<t2?t1:t2;
   if(t>1e299)return -1;
   for(int i=0;i<q;i++)u[i]-=t*r[i];up+=t;
   if(t2<1e299){for(int i=0;i<n;i++)x[i]+=t*z[i];s+=t*zz;}
   if(t==t2){ /* add */
    for(int k=n-1;k>q;k--){D a=d[k-1],bb=d[k];if(bb==0)continue;D h=hypot(a,bb),c=a/h,sn=bb/h;d[k-1]=h;d[k]=0;
     for(int i=0;i<n;i++){D j1=J[i][k-1],j2=J[i][k];J[i][k-1]=c*j1+sn*j2;J[i][k]=-sn*j1+c*j2;}}
    for(int i=0;i<=q;i++)R[i][q]=d[i];
    A[q]=p;u[q]=up;in[p]=1;q++;break;}
   /* drop l */
   in[A[l]]=0;
   for(int j=l;j<q-1;j++){A[j]=A[j+1];u[j]=u[j+1];for(int i=0;i<=j+1;i++)R[i][j]=R[i][j+1];}
   q--;
   for(int j=l;j<q;j++){D a=R[j][j],bb=R[j+1][j];if(bb==0)continue;D h=hypot(a,bb),c=a/h,sn=bb/h;R[j][j]=h;R[j+1][j]=0;
    for(int k=j+1;k<q;k++){D x1=R[j][k],x2=R[j+1][k];R[j][k]=c*x1+sn*x2;R[j+1][k]=-sn*x1+c*x2;}
    for(int i=0;i<n;i++){D j1=J[i][j],j2=J[i][j+1];J[i][j]=c*j1+sn*j2;J[i][j+1]=-sn*j1+c*j2;}}
  }}
 return -3;}
/* ---------- model ---------- */
/* leg index 0=right,1=left; joint j = 6*leg + {ar,ap,kn,hp,hr,hy}, dof=6+j */
static D M[NV][NV],hh[NV],Rb[9],com[3],vcom[3],mass,Lang[3]; /* Lang about com */
static D Jc[3][NV],acb[3];
static D ank[2][3],vank[2][3],wft[2][3],Rf[2][9],Jank[2][6][NV],abank[2][6];
static D corner[2][4][3],Jcor[2][4][3][NV];
static D ALPHA_dummy;
static void addbody(D m,const D*I3,const D*Rw,const D*r,const D*v,const D*w,const D*ab,const D*alb,int nj,D ax[][3],D o[][3],const int*id,const D*pb){
 D Jv[3][NV],Jw[3][NV];memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);int cols[12],nc=0;
 for(int k=0;k<3;k++){Jv[k][k]=1;cols[nc++]=k;}
 for(int j=0;j<nj;j++){D d[3]={r[0]-o[j][0],r[1]-o[j][1],r[2]-o[j][2]},c[3];cross(ax[j],d,c);for(int k=0;k<3;k++){Jv[k][id[j]]=c[k];Jw[k][id[j]]=ax[j][k];}cols[nc++]=id[j];}
 D Iw[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){D s=0;for(int k=0;k<3;k++)s+=Rw[3*i+k]*I3[k]*Rw[3*j+k];Iw[3*i+j]=s;}
 D H[3],t[3],fa[3],na[3];mv(Iw,w,H);cross(w,H,t);mv(Iw,alb,na);for(int k=0;k<3;k++){na[k]+=t[k];fa[k]=m*(ab[k]+(k==2?G:0));}
 for(int a=0;a<nc;a++){int i=cols[a];D IJ[3]={0,0,0};for(int k=0;k<3;k++)for(int l=0;l<3;l++)IJ[k]+=Iw[3*k+l]*Jw[l][i];
  for(int b=0;b<nc;b++){int j=cols[b];D s=0;for(int k=0;k<3;k++)s+=m*Jv[k][i]*Jv[k][j]+IJ[k]*Jw[k][j];M[i][j]+=s;}
  for(int k=0;k<3;k++){hh[i]+=Jv[k][i]*fa[k]+Jw[k][i]*na[k];Jc[k][i]+=m*Jv[k][i];}}
 for(int k=0;k<3;k++){com[k]+=m*r[k];vcom[k]+=m*v[k];acb[k]+=m*ab[k];}
 D L[3];cross(r,v,L);for(int k=0;k<3;k++)Lang[k]+=m*L[k]+H[k];mass+=m;}
static void ptva(const D*o,const D*vo,const D*ao,const D*w,const D*al,const D*d,D*r,D*v,D*a){D t[3],t2[3],t3[3];cross(w,d,t);cross(al,d,t2);cross(w,t,t3);for(int k=0;k<3;k++){r[k]=o[k]+d[k];v[k]=vo[k]+t[k];a[k]=ao[k]+t2[k]+t3[k];}}
static void model(const D*p,const D*v,const D*rpy,const D*wb,const D*q,const D*dq,D mt){
 memset(M,0,sizeof M);memset(hh,0,sizeof hh);memset(Jc,0,sizeof Jc);for(int k=0;k<3;k++)com[k]=vcom[k]=acb[k]=Lang[k]=0;mass=0;
 D t[9];rot(2,rpy[2],Rb);rot(1,rpy[1],t);mm(Rb,t,Rb);rot(0,rpy[0],t);mm(Rb,t,Rb);
 D w[3];mv(Rb,wb,w);D z3[3]={0,0,0};
 D ax[9][3],o[9][3];int id[9];for(int j=0;j<3;j++){for(int k=0;k<3;k++){ax[j][k]=Rb[3*k+j];o[j][k]=p[k];}id[j]=3+j;}
 D I3[3]={P[P_IXX]*mt/41.6,P[P_IYY]*mt/41.6,P[P_IZZ]*mt/41.6},d[3],r[3],vv[3],aa[3];D l0[3]={P[P_XT],0,P[P_ZT]};mv(Rb,l0,d);ptva(p,v,z3,w,z3,d,r,vv,aa);
 addbody(mt,I3,Rb,r,vv,w,aa,z3,3,ax,o,id,p);
 for(int g=0;g<2;g++){D hl[3]={0,g?0.105:-0.105,-P[P_HZ]};mv(Rb,hl,d);D O[3],vo[3],ao[3];ptva(p,v,z3,w,z3,d,O,vo,ao);
  D R[9];memcpy(R,Rb,72);D W[3]={w[0],w[1],w[2]},al[3]={0,0,0};int n=3;
  static const int seq[6]={5,4,3,2,1,0},axs[6]={2,0,1,1,1,0};
  for(int s=0;s<6;s++){int j=6*g+seq[s];D a[3]={R[axs[s]],R[3+axs[s]],R[6+axs[s]]};
   for(int k=0;k<3;k++){ax[n][k]=a[k];o[n][k]=O[k];}id[n]=6+j;n++;
   D c[3];cross(W,a,c);for(int k=0;k<3;k++){al[k]+=c[k]*dq[j];W[k]+=a[k]*dq[j];}
   rot(axs[s],q[j],t);mm(R,t,R);
   if(s==2||s==3){D len=s==2?P[P_L1]:P[P_L2],m=s==2?P[P_M1]:P[P_M2];D lc[3]={0,0,-len*(s==2?P[P_C1]:P[P_C2])},le[3]={0,0,-len};D I=m*len*len/12;D Ib[3]={I,I,m*0.0018};
    mv(R,lc,d);ptva(O,vo,ao,W,al,d,r,vv,aa);addbody(m,Ib,R,r,vv,W,aa,al,n,ax,o,id,p);
    mv(R,le,d);D O2[3],v2[3],a2[3];ptva(O,vo,ao,W,al,d,O2,v2,a2);memcpy(O,O2,24);memcpy(vo,v2,24);memcpy(ao,a2,24);}
  }
  D lf[3]={P[P_XF],0,-P[P_ZF]},If[3]={0.0022,0.0035,0.0048};mv(R,lf,d);ptva(O,vo,ao,W,al,d,r,vv,aa);addbody(P[P_MF],If,R,r,vv,W,aa,al,n,ax,o,id,p);
  memcpy(Rf[g],R,72);memset(Jank[g],0,sizeof Jank[g]);
  for(int k=0;k<3;k++){ank[g][k]=O[k];vank[g][k]=vo[k];wft[g][k]=W[k];abank[g][k]=ao[k];abank[g][3+k]=al[k];Jank[g][k][k]=1;}
  for(int j=0;j<n;j++){D e[3]={O[0]-o[j][0],O[1]-o[j][1],O[2]-o[j][2]},c[3];cross(ax[j],e,c);for(int k=0;k<3;k++){Jank[g][k][id[j]]=c[k];Jank[g][3+k][id[j]]=ax[j][k];}}
  for(int i=0;i<4;i++){D lc[3]={i&1?0.1:-0.053,i&2?0.055:-0.055,-P[P_ZS]};mv(R,lc,d);memset(Jcor[g][i],0,sizeof Jcor[g][i]);
   for(int k=0;k<3;k++){corner[g][i][k]=O[k]+d[k];Jcor[g][i][k][k]=1;}
   for(int j=0;j<n;j++){D e[3],c[3];for(int k=0;k<3;k++)e[k]=corner[g][i][k]-o[j][k];cross(ax[j],e,c);for(int k=0;k<3;k++)Jcor[g][i][k][id[j]]=c[k];}}
 }
 for(int j=0;j<12;j++){M[6+j][6+j]+=0.08;hh[6+j]+=P[P_DMP]*dq[j];}
 for(int g=0;g<2;g++){int j=6*g+1;if(q[j]<-0.78)hh[6+j]-=1500*(-0.78-q[j]);}
 for(int k=0;k<3;k++){com[k]/=mass;vcom[k]/=mass;acb[k]/=mass;for(int j=0;j<NV;j++)Jc[k][j]/=mass;}
 D L[3];cross(com,vcom,L);for(int k=0;k<3;k++)Lang[k]-=mass*L[k];}
/* ---------- controller state ---------- */
static int mode,st,sat;static D ts,tt,psi,rate,V,Vs,rs,Ts,off,swp0[3],tgt[2],zref,z0,qdd[NV],dist,E0,progress,g0[2],lastd,steps,pend,psi0;
static C xs0;static int havet,tcount,launchst;static D az_exp;static D str[12],dbg[40];static D slowt;
static D hv[64],ha[64];static int hn;static D mtr;static D kraw[2],slip;static int ice;static C X_prev,RR,erp,dpp;static D tpush,Rmax;static int rn_;
static D vacc(D V,D e){D d=e-0.05;if(d<=0||V<1)return V;D v=V+P[P_KACC]*d/0.175;D m=V>P[P_V]+0.1?V:P[P_V]+0.1;return v>m?m:v;}
static D clip(D a,D l,D h){return a<l?l:a>h?h:a;}
void reset(int full){mode=0;tt=ts=0;slip*=0.7;if(full){slip=ice=0;tpush=0;Rmax=0;}off=full?0.0:off;hn=0;havet=0;V=0;rate=0;memset(qdd,0,sizeof qdd);slowt=0;steps=0;if(full){for(int i=0;i<12;i++)str[i]=1;mtr=P[P_MT];progress=0;lastd=-1;g0[0]=g0[1]=1e9;}}
static C xi0(D v,D r,D T,D w,int swing){D E=exp(w*T);return v*T*cexp(_Complex_I*r*T/2)/(E-cexp(_Complex_I*r*T))+_Complex_I*(swing?1:-1)*P[P_W]/(E+1);}
static D H[NX][NX],gg[NX],Gm[80][NX],bb[80];static int n;
static void row(const D*a,D b,D w){D w2=w*w;int nz[NX],c=0;for(int i=0;i<n;i++)if(a[i]!=0)nz[c++]=i;for(int i=0;i<c;i++){D t=w2*a[nz[i]];for(int j=0;j<c;j++)H[nz[i]][nz[j]]+=t*a[nz[j]];gg[nz[i]]-=t*b;}}
#define FS 100.0
/* in: t,p3,v3,rpy3,w3,q12,dq12,contact2(L,R),goal2 */
int step(const D*in,D*out,D*dbgo){
 D t=in[0],p[3],v[3],rpy[3],wb[3],q[12],dq[12];D td=P[P_TD],tdv=P[P_TDV];const D dt=0.002;
 for(int k=0;k<3;k++){v[k]=in[4+k]+clip(qdd[k],-20,20)*tdv;p[k]=in[1+k]+v[k]*td;wb[k]=in[10+k]+clip(qdd[3+k],-60,60)*tdv;}
 {D r=in[7],pi=in[8];D a=wb[1]*sin(r)+wb[2]*cos(r);rpy[0]=r+td*(wb[0]+tan(pi)*a);rpy[1]=pi+td*(wb[1]*cos(r)-wb[2]*sin(r));rpy[2]=in[9]+td*a/cos(pi);}
 for(int j=0;j<12;j++){dq[j]=in[25+j]+clip(qdd[6+j],-300,300)*tdv;q[j]=in[13+j]+dq[j]*td;}
 int con[2]={in[38]>0.5,in[37]>0.5};
 model(p,v,rpy,wb,q,dq,mtr);
 D hc=com[2];if(hc<0.5)hc=0.5;D w=sqrt(G/hc);
 /* progress */
 D gx=in[39]-p[0],gy=in[40]-p[1],dg=hypot(gx,gy);
 if(lastd<0||in[39]!=g0[0]||in[40]!=g0[1]){g0[0]=in[39];g0[1]=in[40];}else progress+=lastd-dg;lastd=dg;
 if(!havet){havet=1;psi=rpy[2];psi0=psi;z0=p[2];zref=z0;launchst=1;E0=t;}
 tt+=dt;
 /* pace & turn */
 D be=remainder(atan2(gy,gx)-psi,2*M_PI);
 D Vt=P[P_V];
 {D left=40-t;if(t>10&&left>0.5){D need=(81-progress)/left/0.88;if(need<Vt)Vt=need<1.2?1.2:need;}}
 {D ms=fmin(str[2],str[8]);if(ms<0.8&&Vt>P[P_VWK])Vt=P[P_VWK];}
 if(tpush>0){D ph=fmod(t-tpush,8.0);if((ph>7.0||ph<1.3)&&Vt>P[P_VPUSH])Vt=P[P_VPUSH];}
 if(ice&&Vt>P[P_VICE])Vt=P[P_VICE];
 if(slowt>0){slowt-=dt;Vt*=P[P_SLOW];}
 D vn=V>0.5?V*0.9:0.45;
 D f=clip(1.15-0.6*fabs(be),P[P_VMINF],1);D Vw=Vt*f;
 if(fabs(be)>0.6){D rm=dg>1?(dg*dg-0.5625)/(2*(dg*fabs(sin(be))+0.75)):0.3;D vm=rm*P[P_RMAX]/0.9;if(vm<Vw)Vw=vm<0.4?0.4:vm;}
 D rl=clip(P[P_ALAT]/vn,0,P[P_RMAX]);if(slowt>0)rl*=0.6;if(tpush>0&&fmod(t-tpush+0.1,8.0)<1.2&&rl>0.15)rl=0.15;D rw=clip(2.5*be,-rl,rl);
 if(mode==1){rate+=clip(rw-rate,-2*dt,2*dt);V+=clip(Vw-V,-2.0*dt,P[P_ACC]*dt);}
 psi+=rate*dt;
 D zt=P[P_Z];
 int nf;int feet[2];C cop;C X=0,er=0;D copw=30;
 D Lx,Ly;
 if(mode==0){ /* double support shift */
  C cm=(ank[0][0]+ank[1][0])/2+_Complex_I*(ank[0][1]+ank[1][1])/2;C rh=cexp(_Complex_I*psi);cm+=rh*P[P_PIV];
  D rx=com[0]-creal(cm),ry=com[1]-cimag(cm),rz=com[2];D r3[3]={rx,ry,rz},l[3];cross(r3,vcom,l);Lx=Lang[0]+mass*l[0];Ly=Lang[1]+mass*l[1];
  X=com[0]+Ly/(mass*hc)/w+_Complex_I*(com[1]-Lx/(mass*hc)/w);
  st=launchst;C piv=ank[st][0]+_Complex_I*ank[st][1]+rh*P[P_PIV];
  C des=tt<0.12?cm:piv+rh*xi0(P[P_LAUNCH],0,P[P_T],w,!st);
  C e=(X-des)*conj(rh);cop=(X+rh*e*1.3-cm)*conj(rh);
  cop=clip(creal(cop),-0.055,0.06)+_Complex_I*clip(cimag(cop),-0.14,0.14);cop=cm+rh*cop;er=e;
  zref+=clip(zt-zref,-0.35*dt,0.35*dt);
  if((tt>0.25&&cabs(e)<0.025)||tt>0.9){mode=1;ts=0;V=Vs=P[P_LAUNCH];rs=0;Ts=P[P_T];rate=0;xs0=xi0(Vs,0,Ts,w,!st);psi0=psi;memcpy(swp0,ank[!st],24);tcount=0;}
 }
 int sw=!st;C P0=0,xref;D th=0;
 if(mode==1){
  ts+=dt;th=ts/Ts;
  D d2=cabs((ank[sw][0]-tgt[0])+_Complex_I*(ank[sw][1]-tgt[1]));
  int land=tcount&&((con[sw]&&(th>0.93||(th>0.6&&d2<0.22&&ank[sw][2]<0.085)))||ts>Ts+0.15);
  if(land){st=sw;sw=!st;memcpy(swp0,ank[sw],24);ts=0;{C rh1=cexp(_Complex_I*psi);D ee=creal((X_prev-ank[st][0]-_Complex_I*ank[st][1])*conj(rh1))-P[P_PIV]-creal(xi0(V,rate,P[P_T],w,sw));V=vacc(V,ee);}th=0;tcount=0;steps++;psi0=psi;Vs=V;rs=rate;Ts=P[P_T];xs0=xi0(Vs,rs,Ts,w,sw);}
  C rh=cexp(_Complex_I*psi0);D fy=atan2(Rf[st][3],Rf[st][0]);C rf=cexp(_Complex_I*fy);
  P0=ank[st][0]+_Complex_I*ank[st][1]+rf*P[P_PIV];
  D r3[3]={com[0]-creal(P0),com[1]-cimag(P0),com[2]},l[3];cross(r3,vcom,l);Lx=Lang[0]+mass*l[0];Ly=Lang[1]+mass*l[1];
  X=com[0]+Ly/(mass*hc)/w+_Complex_I*(com[1]-Lx/(mass*hc)/w);
  if(land){C e=(X-P0)*conj(rh)-xs0;D lo=P[P_IFF];if(steps>2)off=clip(off+0.3*clip(creal(e),-0.08,0.08),P[P_ILO],lo);if(steps>3&&cabs(e)>0.11)slowt=1.0;dbg[0]=creal(e);dbg[1]=cimag(e);}
  X_prev=X;
  xref=P0+rh*xs0*exp(w*ts);er=(X-xref)*conj(rf);
  C dp=P[P_KCP]*er;dp=clip(creal(dp),-P[P_CB],P[P_CF])+_Complex_I*clip(cimag(dp),-P[P_CS],P[P_CS]);cop=P0+rf*dp;
  if(ts>0.02&&steps>4){if(rn_){C r=er-erp-w*(erp-dpp)*dt;RR=RR*(1-dt/0.1)+r;}rn_=1;erp=er;dpp=dp;
   if(cabs(RR)>Rmax)Rmax=cabs(RR);
   if(t>9.9&&cabs(RR)>0.055&&cabs(er)<0.3){D ph=tpush>0?fmod(t-tpush,8.0):4;if(tpush<=0||(ph>2.0&&ph<7.5)){tpush=t;}}}else{rn_=0;RR=0;}
  /* predict */
  D rem=Ts-ts;if(rem<0)rem=0;C e=er;{int N=12;D h=rem/N,Eh=exp(w*h);for(int i=0;i<N;i++){C u=P[P_KCP]*e;u=clip(creal(u),-P[P_CB],P[P_CF])+_Complex_I*clip(cimag(u),-P[P_CS],P[P_CS]);e=u+(e-u)*Eh;}}
  C Xe=P0+rh*xs0*exp(w*(ts+rem))+rf*e;D pn=psi0+rs*Ts;C rn=cexp(_Complex_I*pn);
  C xn=xi0(V,rate,P[P_T],w,st);{D ee=creal((Xe-ank[st][0]-_Complex_I*ank[st][1])*conj(rn));(void)ee;D ef=creal(e*rf*conj(rn));if(ef>0.05)xn=xi0(vacc(V,ef),rate,P[P_T],w,st);}C Pn=Xe-rn*xn+rn*off; C an=Pn-rn*P[P_PIV];
  C sa=ank[st][0]+_Complex_I*ank[st][1];C rel=(an-sa)*conj(rn);D sg=sw?1:-1;D lat=sg*cimag(rel),fw=creal(rel);
  lat=clip(lat,0.12,0.50);fw=clip(fw,-0.6,0.85);
  {D c=1;if(fw>0.66)c=fmin(c,0.66/fw);if(lat>0.32)c=fmin(c,1-(lat-0.32)*1.2);if(c<P[P_CMIN])c=P[P_CMIN];D Tn=P[P_T]*c;if(tcount==0)Ts=Tn;else if(th<0.7)Ts+=clip(Tn-Ts,-0.002,0.0005);}
  an=sa+rn*(fw+_Complex_I*sg*lat);
  if(!tcount){tgt[0]=creal(an);tgt[1]=cimag(an);}else{tgt[0]+=(creal(an)-tgt[0])/8;tgt[1]+=(cimag(an)-tgt[1])/8;}
  tcount++;
  D fl=hypot(tgt[0]-ank[st][0],tgt[1]-ank[st][1]);zt-=clip((fl-0.60)*0.4,0,0.06);
  zref+=clip(zt-zref,-0.35*dt,0.35*dt);
 }
 /* ---- build QP ---- */
 nf=mode==0?2:1;feet[0]=st;feet[1]=!st;n=NV+12*nf;
 memset(H,0,sizeof H);memset(gg,0,sizeof gg);D a[NX];
 for(int i=0;i<NV;i++)H[i][i]+=1e-4;for(int i=NV;i<n;i++)H[i][i]+=0.02;
 for(int i=0;i<6;i++){memset(a,0,sizeof a);for(int j=0;j<NV;j++)a[j]=M[i][j]/mass;for(int c=0;c<4*nf;c++)for(int k=0;k<3;k++)a[NV+3*c+k]=-Jcor[feet[c/4]][c%4][k][i]*FS/mass;row(a,-hh[i]/mass,1000);}
 for(int s=0;s<nf;s++){int g=feet[s];for(int k=0;k<6;k++){memset(a,0,sizeof a);memcpy(a,Jank[g][k],sizeof(D)*NV);D ve=k<3?vank[g][k]:wft[g][k-3];row(a,-20*ve-abank[g][k],300);}}
 /* com vertical */
 {memset(a,0,sizeof a);memcpy(a,Jc[2],sizeof(D)*NV);D vd=clip(6.8*(zref-p[2]),-0.6,P[P_VZUP]);D ad=clip(22*(vd-vcom[2]),-7,12);D F=mode==1?ts/Ts:0;row(a,ad-acb[2],F<1.0?100:F<1.2?100-350*(F-1.0):30);}
 /* cop */
 for(int k=0;k<2;k++){memset(a,0,sizeof a);D pc=k?cimag(cop):creal(cop);for(int c=0;c<4*nf;c++){a[NV+3*c+2]=(corner[feet[c/4]][c%4][k]-pc)*FS/(mass*hc);}row(a,0,copw);}
 /* trunk */
 {D Rd[9],tm[9];rot(2,psi,Rd);rot(1,P[P_LEAN],tm);mm(Rd,tm,Rd);D e[3]={0,0,0};for(int c=0;c<3;c++){D x[3]={Rb[c],Rb[3+c],Rb[6+c]},y[3]={Rd[c],Rd[3+c],Rd[6+c]},z[3];cross(x,y,z);for(int k=0;k<3;k++)e[k]+=0.5*z[k];}
  D W[3];mv(Rb,wb,W);for(int k=0;k<3;k++){memset(a,0,sizeof a);for(int j=0;j<3;j++)a[3+j]=Rb[3*k+j];D acc=k<2?160*e[k]-24*W[k]:100*e[k]+18*(rate-W[2]);row(a,acc,k<2?(mode==1&&ts>0.85*Ts?10:20):P[P_WYAW]);}}
 if(mode==1){
  D ph=clip(ts/(0.96*Ts),0,1),TT=0.96*Ts;D s=0.5*(1-cos(M_PI*ph)),sd=ph<1?0.5*M_PI/TT*sin(M_PI*ph):0,sdd=ph<1?0.5*M_PI*M_PI/TT/TT*cos(M_PI*ph):0;
  /* bow */
  C rn=cexp(_Complex_I*psi);C sa=ank[st][0]+_Complex_I*ank[st][1];C A=((swp0[0]+_Complex_I*swp0[1])-sa)*conj(rn),B=((tgt[0]+_Complex_I*tgt[1])-sa)*conj(rn);
  D fr=0.5;if(fabs(creal(B-A))>0.05)fr=clip(-creal(A)/creal(B-A),0.15,0.85);D sg=sw?1:-1;D latm=sg*(cimag(A)+fr*cimag(B-A));D bow=clip(P[P_PASS]-latm,0,0.14)*sg;C bo=_Complex_I*bow*rn;
  D acs[2],eh[2];D bs=sin(M_PI*s),bd=M_PI*cos(M_PI*s)*sd,bdd=M_PI*cos(M_PI*s)*sdd-M_PI*M_PI*bs*sd*sd;
  for(int k=0;k<2;k++){D b0=k?cimag(bo):creal(bo);D dl=tgt[k]-swp0[k];D pr=swp0[k]+dl*s+b0*bs,vr=dl*sd+b0*bd,ar=dl*sdd+b0*bdd;
   D ac=ar+500*(pr-ank[sw][k])+40*(vr-vank[sw][k]);acs[k]=ac-abank[sw][k];eh[k]=pr-ank[sw][k];}
  dbgo[33]=cos(psi)*eh[0]+sin(psi)*eh[1];dbgo[34]=-sin(psi)*eh[0]+cos(psi)*eh[1];dbgo[35]=fr<0.16||fr>0.84?0:latm;
  for(int k=0;k<2;k++){D cx=k?-sin(psi):cos(psi),cy=k?cos(psi):sin(psi);memset(a,0,sizeof a);for(int j=0;j<NV;j++)a[j]=cx*Jank[sw][0][j]+cy*Jank[sw][1][j];row(a,cx*acs[0]+cy*acs[1],(k?P[P_WSL]:P[P_WSW])*(ts>0.75*Ts?2:1));}
  D zr,zv,za;D F=ts/Ts;D zb=P[P_ZS],dz=swp0[2]-zb;if(F<1){D o=M_PI/Ts;D HH=P[P_H];zr=zb+HH*sin(o*ts)*sin(o*ts)-P[P_ZEND]*F*F*F*F+dz*(1-F)*(1-F);zv=HH*o*sin(2*o*ts)-4*P[P_ZEND]*F*F*F/Ts-2*dz*(1-F)/Ts;za=HH*2*o*o*cos(2*o*ts)-12*P[P_ZEND]*F*F/Ts/Ts+2*dz/Ts/Ts;}
  else{zr=zb-P[P_ZEND]-0.8*(ts-Ts);zv=-0.8;za=0;}
  memset(a,0,sizeof a);memcpy(a,Jank[sw][2],sizeof(D)*NV);row(a,za+600*(zr-ank[sw][2])+45*(zv-vank[sw][2])-abank[sw][2],F<0.5?5:F<0.7?15:40);
  dbg[2]=zr-ank[sw][2];dbg[3]=hypot(tgt[0]-ank[sw][0],tgt[1]-ank[sw][1]);
  D Rd[9];rot(2,psi0+rs*Ts,Rd);D e[3]={0,0,0};for(int c=0;c<3;c++){D*R=Rf[sw];D x[3]={R[c],R[3+c],R[6+c]},y[3]={Rd[c],Rd[3+c],Rd[6+c]},z[3];cross(x,y,z);for(int k=0;k<3;k++)e[k]+=0.5*z[k];}
  for(int k=0;k<3;k++){memset(a,0,sizeof a);memcpy(a,Jank[sw][3+k],sizeof(D)*NV);row(a,500*e[k]-40*wft[sw][k]-abank[sw][3+k],k==2?P[P_WSY]:1.0);}
 }
 /* constraints */
 int m=0;memset(Gm,0,sizeof Gm);
 for(int j=0;j<12;j++){D L=LIM[j]*0.99*clip(str[j],0.2,1),sc=1/50.0;memset(a,0,sizeof a);for(int i=0;i<NV;i++)a[i]=M[6+j][i]*sc;for(int c=0;c<4*nf;c++)for(int k=0;k<3;k++)a[NV+3*c+k]=-Jcor[feet[c/4]][c%4][k][6+j]*FS*sc;
  for(int i=0;i<n;i++){Gm[m][i]=a[i];Gm[m+1][i]=-a[i];}bb[m]=(-L-hh[6+j])*sc;bb[m+1]=(-L+hh[6+j])*sc;m+=2;}
 D mu=ice?P[P_MUICE]:P[P_MU];for(int c=0;c<4*nf;c++){int b=NV+3*c;Gm[m++][b+2]=1;bb[m-1]=0.0;for(int k=0;k<2;k++)for(int s=-1;s<2;s+=2){Gm[m][b+k]=s;Gm[m][b+2]=mu;bb[m++]=0;}}
 int mk=m;for(int g=0;g<2;g++){int j=6*g+2;Gm[m][6+j]=0.02;bb[m++]=0.02*clip(500*(P[P_KNEEMIN]-q[j])-45*dq[j],-3000,400);}
 if(mode==1){int j=6*(!st)+1;Gm[m][6+j]=0.02;bb[m++]=0.02*clip(500*(-0.74-q[j])-45*dq[j],-3000,400);}
 for(int g=0;g<2;g++)for(int s2=-1;s2<2;s2+=2){int j=6*g+5;Gm[m][6+j]=-0.02*s2;bb[m++]=0.02*clip(300*(s2*q[j]-0.38)+35*s2*dq[j],-3000,300);}
 D x[NX];int act[NX+2],na=0;int rc=qp(n,H,gg,m,Gm,bb,x,act,&na);if(rc==-1)rc=qp(n,H,gg,mk,Gm,bb,x,act,&na)-100;
 int ok=1;for(int i=0;i<n;i++)if(!isfinite(x[i]))ok=0;
 if(rc==-2||rc==-3||!ok){for(int j=0;j<12;j++)out[j]=0;dbgo[39]=rc;return rc;}
 memcpy(qdd,x,sizeof qdd);int lim=0;
 for(int j=0;j<12;j++){D tau=hh[6+j];for(int i=0;i<NV;i++)tau+=M[6+j][i]*x[i];for(int c=0;c<4*nf;c++)for(int k=0;k<3;k++)tau-=Jcor[feet[c/4]][c%4][k][6+j]*x[NV+3*c+k]*FS;
  D u=tau/LIM[j]/str[j];if(fabs(u)>=0.985)lim|=1<<j;out[j]=clip(u,-1,1);}
 /* strength estimate: achieved vs expected com lift */
 az_exp=acb[2];for(int j=0;j<NV;j++)az_exp+=Jc[2][j]*qdd[j];
 D fzt=0;for(int c=0;c<4*nf;c++)fzt+=x[NV+3*c+2]*FS;
 for(int i=0;i<12;i++)dbgo[i]=0;
 hv[hn%64]=vcom[2]-0*az_exp;ha[hn%64]=az_exp;hn++;
 if(mode==1&&ts<0.002)hn=0;
 dbg[4]=0;
 if(mode==1&&hn>=24&&q[6*st+2]>0.4){D meas=(hv[(hn-1)%64]-hv[(hn-15)%64])/(14*dt),ex=0;for(int i=0;i<14;i++)ex+=ha[(hn-1-4-i)%64]/14;
  D rt=(meas+G)/fmax(ex+G,3.0);dbg[4]=rt;kraw[st]=rt;
  if(P[P_ADAPT]>0){int j=6*st+2;D want=str[j]*clip(rt,0.5,1.5);
    if(P[P_ADAPT]>1.5||t>9.9)str[j]=clip(str[j]+0.03*(want-str[j]),0.36,1.05);}}
 if(P[P_ADAPT]>0&&mode==1&&t>10.5){D mx=fmax(str[2],str[8]);if(mx<0.97)mtr+=3*dt;else if(mx>1.035)mtr-=1.5*dt;mtr=clip(mtr,40,58);}
 if(mode==1&&steps>4&&t>9.8&&ts>0.07&&ts<0.2){slip+=0.004*(hypot(vank[st][0],vank[st][1])-slip);if(slip>0.32)ice=1;else if(slip<0.13)ice=0;}
 dbgo[36]=ice;dbgo[37]=slip;dbgo[38]=Rmax;Rmax*=0.9;dbgo[35]=tpush;
 dbgo[0]=mode;dbgo[1]=st;dbgo[2]=ts;dbgo[3]=Ts;dbgo[4]=creal(er);dbgo[5]=cimag(er);dbgo[6]=dbg[0];dbgo[7]=dbg[1];dbgo[8]=V;dbgo[9]=rate;dbgo[10]=psi;dbgo[11]=off;dbgo[12]=dbg[2];dbgo[13]=dbg[3];dbgo[14]=dbg[4];dbgo[15]=str[2];dbgo[16]=str[8];dbgo[17]=lim;dbgo[18]=progress;dbgo[19]=steps;dbgo[20]=zref;dbgo[21]=wft[st][2];dbgo[22]=fzt;dbgo[23]=rc;dbgo[24]=com[2];dbgo[25]=hypot(vank[st][0],vank[st][1]);dbgo[26]=ank[st][2];dbgo[27]=az_exp;
 dbgo[28]=vcom[2];dbgo[29]=mtr;dbgo[30]=ank[!st][2];
 {D pp=0,rr=0;pp=-asin(clip(-(-Rf[st][6]),-1,1));rr=atan2(Rf[st][7],Rf[st][8]);dbgo[31]=rr;dbgo[32]=pp;}
 dbgo[39]=rc;return rc;}
void setstr(int j,D s){str[j]=s;} void setmt(D m){mtr=m;}

void terms(const D*in,D*o){ /* z v3 rpy3 w3 q12 dq12 */
 D p[3]={0,0,in[0]};model(p,in+1,in+4,in+7,in+10,in+22,P[P_MT]);
 memcpy(o,M,sizeof M);memcpy(o+324,hh,sizeof hh);memcpy(o+342,Jank,sizeof Jank);memcpy(o+342+216,ank,48);memcpy(o+342+222,vank,48);memcpy(o+570,wft,48);memcpy(o+576,com,24);memcpy(o+579,Rf,sizeof Rf);}
