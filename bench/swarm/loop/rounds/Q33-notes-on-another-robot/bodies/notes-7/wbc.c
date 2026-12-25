#include <math.h>
#include <string.h>
#include <stdio.h>
#define NV 18
#define MAXN 42
#define MAXC 60
#define G 9.81
#define DT 0.002
typedef double D;
static D clampd(D x,D a,D b){return x<a?a:(x>b?b:x);}
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mm(const D*A,const D*B,D*C){D T[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,T,sizeof T);}
static void mv(const D*A,const D*b,D*c){D t[3];for(int i=0;i<3;i++)t[i]=A[3*i]*b[0]+A[3*i+1]*b[1]+A[3*i+2]*b[2];memcpy(c,t,sizeof t);}
static void rot(int ax,D a,D*R){D c=cos(a),s=sin(a);int j=(ax+1)%3,k=(ax+2)%3;memset(R,0,72);R[4*ax]=1;R[4*j]=c;R[4*k]=c;R[3*j+k]=-s;R[3*k+j]=s;}
/* ---------- parameters ---------- */
static const D TMAX[12]={60,95,240,240,190,120,60,95,240,240,190,120};
#define DEG (M_PI/180)
static const D QLO[12]={-15*DEG,-45*DEG,0.08,-75*DEG,-28*DEG,-25*DEG,-15*DEG,-45*DEG,0.08,-75*DEG,-28*DEG,-25*DEG};
static const D QHI[12]={15*DEG,45*DEG,115*DEG,55*DEG,28*DEG,25*DEG,15*DEG,45*DEG,115*DEG,55*DEG,28*DEG,25*DEG};
enum{NBODY=7};
#include "params.h"
/* ---------- kinematics/dynamics ---------- */
typedef struct{
  D p[3],v[3],R[9],w[3],q[12],dq[12];
  D m[NBODY],c[NBODY][3],vc[NBODY][3],ac[NBODY][3],Iw[NBODY][9],wb[NBODY][3],al[NBODY][3];
  D Jv[NBODY][3][NV],Jw[NBODY][3][NV];
  D Rf[2][9],sole[2][3],vs[2][3],as[2][3],Js[2][3][NV],Jfw[2][3][NV],wf[2][3],alf[2][3],ank[2][3];
  D corner[2][4][3],Jc[2][4][3][NV];
  D ax[12][3],org[12][3];
  D M[NV][NV],h[NV],com[3],vcom[3],acom[3],Jcom[3][NV],mt;
}Kin;
static void pointJ(Kin*k,int leg,int nj,const D*r,D J[3][NV]){
  memset(J,0,sizeof(D)*3*NV);
  D d[3]={r[0]-k->p[0],r[1]-k->p[1],r[2]-k->p[2]};
  for(int i=0;i<3;i++)J[i][i]=1;
  J[0][4]=d[2];J[0][5]=-d[1];J[1][3]=-d[2];J[1][5]=d[0];J[2][3]=d[1];J[2][4]=-d[0];
  for(int n=0;n<nj;n++){int j=leg*6+5-n;D e[3]={r[0]-k->org[j][0],r[1]-k->org[j][1],r[2]-k->org[j][2]},c[3];cross(k->ax[j],e,c);for(int i=0;i<3;i++)J[i][6+j]=c[i];}
}
static void angJ(Kin*k,int leg,int nj,D J[3][NV]){
  memset(J,0,sizeof(D)*3*NV);for(int i=0;i<3;i++)J[i][3+i]=1;
  for(int n=0;n<nj;n++){int j=leg*6+5-n;for(int i=0;i<3;i++)J[i][6+j]=k->ax[j][i];}
}
static void ptva(const D*o,const D*vo,const D*ao,const D*w,const D*al,const D*r,D*v,D*a){
  D d[3]={r[0]-o[0],r[1]-o[1],r[2]-o[2]},t[3],u[3],s[3];cross(w,d,t);cross(w,t,u);cross(al,d,s);
  for(int i=0;i<3;i++){D vv=vo[i]+t[i],aa=ao[i]+u[i]+s[i];v[i]=vv;a[i]=aa;}
}
static void setbody(Kin*k,int b,D m,const D*R,const D*lc,D ix,D iy,D iz,const D*o,const D*vo,const D*ao,const D*w,const D*al,int leg,int nj){
  k->m[b]=m;D t[3];mv(R,lc,t);for(int i=0;i<3;i++)k->c[b][i]=o[i]+t[i];
  D I[3]={ix,iy,iz};
  for(int i=0;i<3;i++)for(int j=0;j<3;j++){D s=0;for(int l=0;l<3;l++)s+=R[3*i+l]*I[l]*R[3*j+l];k->Iw[b][3*i+j]=s;}
  ptva(o,vo,ao,w,al,k->c[b],k->vc[b],k->ac[b]);memcpy(k->wb[b],w,24);memcpy(k->al[b],al,24);
  pointJ(k,leg,nj,k->c[b],k->Jv[b]);angJ(k,leg,nj,k->Jw[b]);
}
static void kin(Kin*k,D madd){
  static const D z3[3]={0,0,0};
  D lt[3]={TCX,0,TCZ};D mt=MTRUNK+madd,sc=mt/MTRUNK;
  setbody(k,0,mt,k->R,lt,ITX*sc,ITY*sc,ITZ*sc,k->p,k->v,z3,k->w,z3,0,0);
  for(int s=0;s<2;s++){
    D R[9],Rj[9],w[3],al[3],o[3],vo[3],ao[3],l[3]={0,s?0.105:-0.105,-0.05},t[3];
    memcpy(R,k->R,72);memcpy(w,k->w,24);memset(al,0,24);
    mv(R,l,t);for(int i=0;i<3;i++)o[i]=k->p[i]+t[i];
    ptva(k->p,k->v,z3,w,al,o,vo,ao);
    static const int axs[6]={2,0,1,1,1,0};
    for(int n=0;n<6;n++){
      int j=s*6+5-n;
      if(n==3||n==4){D lk[3]={0,0,n==3?-0.48:-0.36},no[3];mv(R,lk,t);for(int i=0;i<3;i++)no[i]=o[i]+t[i];
        D nv[3],na[3];ptva(o,vo,ao,w,al,no,nv,na);memcpy(o,no,24);memcpy(vo,nv,24);memcpy(ao,na,24);}
      D a[3]={R[axs[n]],R[3+axs[n]],R[6+axs[n]]};
      memcpy(k->ax[j],a,24);memcpy(k->org[j],o,24);
      D ad[3]={a[0]*k->dq[j],a[1]*k->dq[j],a[2]*k->dq[j]},c[3];cross(w,ad,c);
      for(int i=0;i<3;i++){al[i]+=c[i];w[i]+=ad[i];}
      rot(axs[n],k->q[j],Rj);mm(R,Rj,R);
      if(n==2){D lc[3]={0,0,-0.24};setbody(k,1+3*s,6.1,R,lc,.117,.117,.012,o,vo,ao,w,al,s,3);}
      if(n==3){D lc[3]={0,0,-0.18};setbody(k,2+3*s,4.1,R,lc,.044,.044,.006,o,vo,ao,w,al,s,4);}
    }
    D lc[3]={0.0235,0,-0.035};setbody(k,3+3*s,1.6,R,lc,.002,.0035,.005,o,vo,ao,w,al,s,6);
    memcpy(k->Rf[s],R,72);memcpy(k->ank[s],o,24);memcpy(k->wf[s],w,24);memcpy(k->alf[s],al,24);
    D ls[3]={0,0,-0.06};mv(R,ls,t);for(int i=0;i<3;i++)k->sole[s][i]=o[i]+t[i];
    ptva(o,vo,ao,w,al,k->sole[s],k->vs[s],k->as[s]);
    pointJ(k,s,6,k->sole[s],k->Js[s]);angJ(k,s,6,k->Jfw[s]);
    for(int c=0;c<4;c++){D lp[3]={c&1?0.094:-0.047,c&2?0.05:-0.05,-0.06};mv(R,lp,t);for(int i=0;i<3;i++)k->corner[s][c][i]=o[i]+t[i];pointJ(k,s,6,k->corner[s][c],k->Jc[s][c]);}
  }
  memset(k->M,0,sizeof k->M);memset(k->h,0,sizeof k->h);memset(k->com,0,24);memset(k->vcom,0,24);memset(k->acom,0,24);memset(k->Jcom,0,sizeof k->Jcom);k->mt=0;
  for(int b=0;b<NBODY;b++){
    D m=k->m[b],IJ[3][NV];k->mt+=m;
    for(int i=0;i<3;i++)for(int a=0;a<NV;a++){IJ[i][a]=0;for(int l=0;l<3;l++)IJ[i][a]+=k->Iw[b][3*i+l]*k->Jw[b][l][a];}
    D Ia[3],Iww[3],gy[3];mv(k->Iw[b],k->al[b],Ia);mv(k->Iw[b],k->wb[b],Iww);cross(k->wb[b],Iww,gy);
    for(int a=0;a<NV;a++){
      for(int c=0;c<=a;c++){D s=0;for(int i=0;i<3;i++)s+=m*k->Jv[b][i][a]*k->Jv[b][i][c]+k->Jw[b][i][a]*IJ[i][c];k->M[a][c]+=s;}
      for(int i=0;i<3;i++)k->h[a]+=m*k->Jv[b][i][a]*(k->ac[b][i]+(i==2?G:0))+k->Jw[b][i][a]*(Ia[i]+gy[i]);
      for(int i=0;i<3;i++)k->Jcom[i][a]+=m*k->Jv[b][i][a];
    }
    for(int i=0;i<3;i++){k->com[i]+=m*k->c[b][i];k->vcom[i]+=m*k->vc[b][i];k->acom[i]+=m*k->ac[b][i];}
  }
  for(int i=0;i<3;i++){k->com[i]/=k->mt;k->vcom[i]/=k->mt;k->acom[i]/=k->mt;for(int a=0;a<NV;a++)k->Jcom[i][a]/=k->mt;}
  for(int a=0;a<NV;a++)for(int c=0;c<a;c++)k->M[c][a]=k->M[a][c];
  for(int j=0;j<12;j++){k->M[6+j][6+j]+=0.08;k->h[6+j]+=1.8*k->dq[j];}
}
static void angmom(Kin*k,const D*s,D*L){
  L[0]=L[1]=L[2]=0;
  for(int b=0;b<NBODY;b++){D r[3]={k->c[b][0]-s[0],k->c[b][1]-s[1],k->c[b][2]-s[2]},c[3],Iw[3];cross(r,k->vc[b],c);mv(k->Iw[b],k->wb[b],Iw);for(int i=0;i<3;i++)L[i]+=k->m[b]*c[i]+Iw[i];}
}
/* ---------- QP: min 1/2 x'Hx+g'x, A x>=b  (Goldfarb-Idnani) ---------- */
static int qp(int n,int m,D H[MAXN][MAXN],D*g,D A[MAXC][MAXN],D*b,D*x,int*act,int*nact){
  static D L[MAXN][MAXN],J[MAXN][MAXN],Rr[MAXN][MAXN];D d[MAXN],z[MAXN],r[MAXN],u[MAXN+1];
  for(int j=0;j<n;j++){D s=H[j][j];for(int k=0;k<j;k++)s-=L[j][k]*L[j][k];if(!(s>1e-14))return -1;L[j][j]=sqrt(s);
    for(int i=j+1;i<n;i++){D t=H[i][j];for(int k=0;k<j;k++)t-=L[i][k]*L[j][k];L[i][j]=t/L[j][j];}}
  for(int c=0;c<n;c++){ /* J=L^-T : column form; compute L^-1 rows */
    for(int i=0;i<n;i++){if(i<c){J[c][i]=0;continue;}D s=(i==c);for(int k=c;k<i;k++)s-=L[i][k]*J[c][k];J[c][i]=s/L[i][i];}}
  /* J[c][i]=(L^-1)[i][c] => J=L^-T */
  for(int i=0;i<n;i++){D s=0;for(int k=0;k<n;k++)s+=J[k][i]*g[k];d[i]=s;}
  for(int i=0;i<n;i++){D s=0;for(int k=i;k<n;k++)s+=J[i][k]*d[k];x[i]=-s;}
  int q=0;char on[MAXC]={0};int it=0;
  for(;it<120;it++){
    int ip=-1;D best=-1e-7;
    for(int c=0;c<m;c++)if(!on[c]){D s=-b[c];for(int k=0;k<n;k++)s+=A[c][k]*x[k];if(s<best){best=s;ip=c;}}
    if(ip<0||q>=n)break;
    D up=0;D*np=A[ip];
    for(int in=0;in<80;in++){
      for(int i=0;i<n;i++){D s=0;for(int k=0;k<n;k++)s+=J[k][i]*np[k];d[i]=s;}
      for(int i=0;i<n;i++){D s=0;for(int k=q;k<n;k++)s+=J[i][k]*d[k];z[i]=s;}
      for(int i=q-1;i>=0;i--){D s=d[i];for(int k=i+1;k<q;k++)s-=Rr[i][k]*r[k];r[i]=s/Rr[i][i];}
      D t1=1e30;int l=-1;for(int i=0;i<q;i++)if(r[i]>1e-12&&u[i]/r[i]<t1){t1=u[i]/r[i];l=i;}
      D zn=0;for(int i=0;i<n;i++)zn+=z[i]*np[i];
      D s=-b[ip];for(int k=0;k<n;k++)s+=np[k]*x[k];
      D t2=zn>1e-12?-s/zn:1e30;D t=t1<t2?t1:t2;
      if(t>=1e29){*nact=q;return -2;}
      if(t2<1e29)for(int i=0;i<n;i++)x[i]+=t*z[i];
      for(int i=0;i<q;i++)u[i]-=t*r[i];up+=t;
      if(t==t2){ /* add */
        for(int i=n-1;i>q;i--){D a=d[i-1],bb=d[i],h=hypot(a,bb);if(h<1e-300)continue;D c=a/h,sn=bb/h;d[i-1]=h;d[i]=0;
          for(int k=0;k<n;k++){D v1=J[k][i-1],v2=J[k][i];J[k][i-1]=c*v1+sn*v2;J[k][i]=-sn*v1+c*v2;}}
        for(int i=0;i<=q;i++)Rr[i][q]=d[i];
        u[q]=up;act[q]=ip;on[ip]=1;q++;break;
      }
      on[act[l]]=0;for(int i=l;i<q-1;i++){act[i]=act[i+1];u[i]=u[i+1];for(int k=0;k<n;k++)Rr[k][i]=Rr[k][i+1];}
      q--;
      for(int i=l;i<q;i++){D a=Rr[i][i],bb=Rr[i+1][i],h=hypot(a,bb);if(h<1e-300)continue;D c=a/h,sn=bb/h;
        for(int k=i;k<q;k++){D v1=Rr[i][k],v2=Rr[i+1][k];Rr[i][k]=c*v1+sn*v2;Rr[i+1][k]=-sn*v1+c*v2;}
        for(int k=0;k<n;k++){D v1=J[k][i],v2=J[k][i+1];J[k][i]=c*v1+sn*v2;J[k][i+1]=-sn*v1+c*v2;}}
    }
  }
  *nact=q;return it;
}
/* ---------- controller state ---------- */
typedef struct{
  int init,walking,st,nstep,cnt; D t0,ts,T,psi,r,V,zref,off;
  D psis,sw0[3],tgt[2],tgtv[2],xi0[2];int tgtok;
  D kn[2],madd,qdd[NV];int have;
  D vzh[32],aeh[32];int hi;
  D b[2],in[2],dh[2][24];int di,dn,trig;
  D prog,dg,gx,gy,tstart;int gok;
  D dist,ylat; D lastlen; D spd; int sat; D offy; D tdown; D sgood; D Vs,Vn,fl,rs,rn,cz; D xh[16][2],xr[16][2];
}S;
static S s;
static void hpr(D V,D r,D T,D E,D sig,D W,D*o){ /* start capture offset in heading frame */
  D a=r*T,cr=E-cos(a),ci=-sin(a),nx=V*T*cos(a/2),ny=V*T*sin(a/2),den=cr*cr+ci*ci;
  o[0]=(nx*cr+ny*ci)/den;o[1]=(ny*cr-nx*ci)/den+sig*W/(E+1);
}
void reset(void){memset(&s,0,sizeof s);s.kn[0]=s.kn[1]=1;}
static D H[MAXN][MAXN],gv[MAXN],A[MAXC][MAXN],bb[MAXC];static int NN;
static void row(const D*a,D b,D w){for(int i=0;i<NN;i++)if(a[i]!=0){D t=w*a[i];for(int j=0;j<=i;j++)H[i][j]+=t*a[j];gv[i]-=t*b;}}
/* in: t,x,y,z,v3,rpy3,w3,q12,dq12,cl,cr,gx,gy,ok */
int step(const D*in,D*cmd,D*nt){
  D t=in[0]*DT;static Kin k;
  if(in[41]<0.5){ /* down */
    S o=s;memset(&s,0,sizeof s);s.kn[0]=o.kn[0];s.kn[1]=o.kn[1];s.madd=o.madd;s.cz=o.cz;s.b[0]=o.b[0];s.b[1]=o.b[1];s.prog=o.prog;s.off=0;
    memset(cmd,0,96);return 0;}
  /* tilt */
  D rp[2]={in[7]-s.b[0],in[8]-s.b[1]};const D*gy=in+10;
  if(!s.dn){s.in[0]=rp[0];s.in[1]=rp[1];}
  D ph=s.in[0],th=s.in[1];
  {D a=rp[0],b=rp[1];if(s.trig){a=ph;b=th;}
   D pd=gy[0]+(sin(a)*gy[1]+cos(a)*gy[2])*tan(b),td=cos(a)*gy[1]-sin(a)*gy[2];
   s.in[0]+=pd*DT;s.in[1]+=td*DT;}
  for(int i=0;i<2;i++)s.dh[i][s.di]=rp[i]-s.in[i];
  s.di=(s.di+1)%24;if(s.dn<24)s.dn++;
  if(s.dn>=24){D nw[2]={0},ol[2]={0};for(int i=0;i<2;i++){for(int j=0;j<8;j++){nw[i]+=s.dh[i][(s.di+23-j)%24]/8;ol[i]+=s.dh[i][(s.di+j)%24]/8;}}
    if(fabs(nw[0]-ol[0])>0.018||fabs(nw[1]-ol[1])>0.018){s.trig++;
      if(s.trig>=9){for(int i=0;i<2;i++){D j=nw[i]-ol[i];s.b[i]+=j;for(int l=0;l<24;l++)s.dh[i][l]=ol[i];rp[i]-=j;}s.trig=0;}
      else for(int i=0;i<2;i++)rp[i]=s.in[i]+ol[i];
    }else s.trig=0;}
  /* state, predicted ahead */
  D Rz[9],Ry[9],Rx[9];
  D dl=s.have?PRED:0;
  rot(2,in[9],Rz);rot(1,rp[1],Ry);rot(0,rp[0],Rx);mm(Rz,Ry,k.R);mm(k.R,Rx,k.R);
  mv(k.R,gy,k.w);
  for(int i=0;i<3;i++){k.p[i]=in[1+i]+dl*in[4+i];k.v[i]=in[4+i]+VPRED*dl*s.qdd[i];k.w[i]+=VPRED*dl*s.qdd[3+i];}
  {D a=sqrt(k.w[0]*k.w[0]+k.w[1]*k.w[1]+k.w[2]*k.w[2]);if(a>1e-6){D u[3]={k.w[0]/a,k.w[1]/a,k.w[2]/a},c=cos(a*dl),sn=sin(a*dl),Q[9];
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)Q[3*i+j]=(i==j?c:0)+(1-c)*u[i]*u[j];
    Q[1]-=sn*u[2];Q[2]+=sn*u[1];Q[3]+=sn*u[2];Q[5]-=sn*u[0];Q[6]-=sn*u[1];Q[7]+=sn*u[0];mm(Q,k.R,k.R);}}
  for(int j=0;j<12;j++){k.dq[j]=in[25+j]+VPRED*dl*s.qdd[6+j];k.q[j]=in[13+j]+dl*in[25+j];}
  kin(&k,s.madd);
  D yaw=atan2(k.R[3],k.R[0]);int con[2]={in[38]>0.5,in[37]>0.5}; /* index 0 right, 1 left */
  if(!s.init){s.init=1;s.t0=t;if(s.cz<=0)s.cz=CMZ;s.fl=0.5*(k.sole[0][2]+k.sole[1][2]);s.psi=yaw;s.zref=k.p[2];s.st=0;s.T=TSTEP;s.gok=0;s.V=0;s.r=0;}
  /* progress */
  D gdx=in[39]-k.p[0],gdy=in[40]-k.p[1],gd=hypot(gdx,gdy);
  if(!s.gok||s.gx!=in[39]||s.gy!=in[40]){if(s.gok&&hypot(s.gx-in[39],s.gy-in[40])<0.3){s.prog+=s.dg-gd;}s.gok=1;s.gx=in[39];s.gy=in[40];}
  else s.prog+=s.dg-gd;
  s.dg=gd;
  /* knee strength / mass */
  s.vzh[s.hi]=k.vcom[2]-VPRED*dl*0;s.hi=(s.hi+1)%32;
  /* tilt offset from a sole that stands flat */
  {D g=0;int f0=0,f1=1;if(!s.walking){if(t-s.t0<0.35&&con[0]&&con[1])g=t-s.t0<0.15?0.06:0.02;}else if(t-s.ts>0.07&&t-s.ts<0.17&&con[s.st]){g=0.001;f0=f1=s.st;}
   if(g>0){D fp=0,fr=0,cy=cos(yaw),sy=sin(yaw);for(int f=f0;f<=f1;f++){fp+=(k.Rf[f][2]*cy+k.Rf[f][5]*sy)/(f1-f0+1);fr-=(k.Rf[f][5]*cy-k.Rf[f][2]*sy)/(f1-f0+1);}
    s.b[1]+=g*clampd(fp,-0.15,0.15);s.b[0]+=g*clampd(fr,-0.15,0.15);
    for(int i=0;i<24;i++){s.dh[0][i]-=g*clampd(fr,-0.15,0.15);s.dh[1][i]-=g*clampd(fp,-0.15,0.15);}}}
  /* balance quantities */
  D hc=k.com[2];if(hc<0.4)hc=0.4;D om=sqrt(G/hc);
  int st=s.st;D sg=st==0?1:-1; /* swing side sign */
  D xi[2];{D L[3],c[3]={k.sole[st][0],k.sole[st][1],k.sole[st][2]};if(!s.walking){c[0]=(k.sole[0][0]+k.sole[1][0])/2;c[1]=(k.sole[0][1]+k.sole[1][1])/2;}
    angmom(&k,c,L);xi[0]=k.com[0]+L[1]/(k.mt*hc)/om;xi[1]=k.com[1]-L[0]/(k.mt*hc)/om;}
  D fy=atan2(k.Rf[st][3],k.Rf[st][0]);
  /* pace & heading */
  D be=wrap(atan2(gdy,gdx)-s.psi);
  if(s.walking){
    D sp=hypot(k.vcom[0],k.vcom[1]);s.spd+=0.004*(sp-s.spd);
    D rl=fmin(s.V<0.9?1.1:RMAX,ALAT/fmax(s.spd,0.5));D rw=clampd(2.5*be,-rl,rl);
    if(t-s.ts<0.55*s.T)s.r+=clampd(rw-s.r,-RDD*DT,RDD*DT);s.psi=wrap(s.psi+s.r*DT);
    D pe=wrap(s.psi-yaw);if(fabs(pe)>0.35)s.psi=wrap(yaw+(pe>0?0.35:-0.35));
    if(t-s.ts>0.04&&fabs(k.wf[s.st][2])>1.5)s.cz=fmax(s.cz-0.0002,0.028);else s.cz=fmin(s.cz+0.00001,CMZ);
    D vm=VMAX-clampd((CMZ-s.cz-0.006)*14,0,0.25);
    {int lo=s.kn[0]<0.75||s.kn[1]<0.75;if(lo)vm=fmin(vm,VWEAK);}
    if(t>10){D need=(81.0-s.prog)/fmax(40-t,0.5)/0.9;if(need<vm)vm=fmax(need,1.2);}
    D f=clampd(1.15-0.6*fabs(be),0.45,1);D vt=vm*f;
    if(fabs(be)>0.6&&gd>1){D rad=fmax(0.3,(gd*gd-0.56)/(2*(gd*fabs(sin(be))+0.75)));vt=fmin(vt,fmax(0.5,rad*RMAX));}
    if(t<s.sgood)vt=fmin(vt,vm*VSG);
    s.V+=clampd(vt-s.V,-2.0*DT,ACC*DT);
  }
  D cp=cos(s.psi),spi=sin(s.psi);
  D cop[2],zt=ZWALK,e[2]={0,0};D tau=0,phs=0;D r1[2]={0};
  if(!s.walking){
    D tt=t-s.t0;s.zref=ZWALK+(0.945-ZWALK)*(1-clampd(tt/0.5,0,1)*clampd(tt/0.5,0,1)*(3-2*clampd(tt/0.5,0,1)));
    D E=exp(om*TSTEP),a=WST/(E+1);D c0=cos(yaw),s0=sin(yaw);
    D fx=PIV+0.01,ly=(tt>0.1)?a:0.105;
    D tx=k.sole[0][0]+c0*fx-s0*ly,ty=k.sole[0][1]+s0*fx+c0*ly;
    e[0]=xi[0]-tx;e[1]=xi[1]-ty;
    D ex=c0*e[0]+s0*e[1],ey=-s0*e[0]+c0*e[1];
    D cx=clampd(fx+ex*2.2,-0.035,0.08),cy=clampd(ly+ey*2.2,0.0,0.21);
    cop[0]=k.sole[0][0]+c0*cx-s0*cy;cop[1]=k.sole[0][1]+s0*cx+c0*cy;
    if(tt>0.5&&((fabs(ey)<0.012&&fabs(ex)<0.03)||tt>1.6)){s.walking=1;s.st=0;s.ts=t;s.nstep=0;s.psi=yaw;s.V=0.35;s.T=TSTEP;s.tgtok=0;s.psis=s.psi;memcpy(s.sw0,k.sole[1],24);s.tstart=t;}
  }
  if(s.walking){
    D tp=t-s.ts;int sw=1-st;
    phs=tp/s.T;
    D dt_=hypot(k.sole[sw][0]-s.tgt[0],k.sole[sw][1]-s.tgt[1]);
    int td=(con[sw]&&(phs>0.93||(phs>0.6&&dt_<0.12&&k.sole[sw][2]<0.03)))||tp>s.T+0.15;
    if(s.nstep==0&&phs<0.7)td=0;
    if(td){
      /* learn */
      s.st=st=1-st;sw=1-st;sg=-sg;s.ts=t;s.nstep++;s.psis=s.psi;memcpy(s.sw0,k.sole[sw],24);s.tgtok=0;tp=0;phs=0;s.T=TSTEP;
      D L[3];angmom(&k,k.sole[st],L);xi[0]=k.com[0]+L[1]/(k.mt*hc)/om;xi[1]=k.com[1]-L[0]/(k.mt*hc)/om;
      fy=atan2(k.Rf[st][3],k.Rf[st][0]);
    }
    D cf=cos(fy),sf=sin(fy);
    D piv[2]={k.sole[st][0]+PIV*cf,k.sole[st][1]+PIV*sf};
    D E=exp(om*TSTEP),r0[2];if(tp==0)s.Vs=s.nstep?s.Vn:s.V;s.Vn=s.V;if(tp==0)s.rs=s.nstep?s.rn:s.r;s.rn=s.r;hpr(s.Vs,s.rs,TSTEP,E,sg,WST,r0);
    D c1=cos(s.psis),s1=sin(s.psis);
    D g0=exp(om*tp);D rr[2]={(c1*r0[0]-s1*r0[1])*g0,(s1*r0[0]+c1*r0[1])*g0};
    e[0]=xi[0]-piv[0]-rr[0];e[1]=xi[1]-piv[1]-rr[1];
    if(tp==0&&s.nstep>3){D ef=c1*e[0]+s1*e[1];s.off=clampd(s.off+0.3*ef,-0.12,0.12);D el=-s1*e[0]+c1*e[1];s.offy=clampd(s.offy+0.25*clampd(el,-0.08,0.08),-0.05,0.05);}
    if(s.nstep>5&&hypot(e[0],e[1])>SGT)s.sgood=t+0.8;
    /* within-step cop */
    D X[2]={xi[0]-piv[0],xi[1]-piv[1]};
    D ex=cf*e[0]+sf*e[1],ey=-sf*e[0]+cf*e[1];
    D cx=clampd(KCOP*ex,CXB,CXF),cy=clampd(KCOP*ey,-CY,CY);
    if((s.kn[st]<0.75))cx=fmin(cx,0.045);
    cop[0]=piv[0]+cf*cx-sf*cy;cop[1]=piv[1]+sf*cx+cf*cy;
    /* predict to touchdown */
    tau=fmax(s.T-tp,0.0);
    {int n=(int)(tau/0.01)+1;D d=tau/n,gg=exp(om*d);D rx=rr[0],ry=rr[1];
     for(int i=0;i<n;i++){D ax=X[0]-rx,ay=X[1]-ry;D bx=clampd(KCOP*(cf*ax+sf*ay),CXB,CXF),by=clampd(KCOP*(-sf*ax+cf*ay),-CY,CY);
       D wx=cf*bx-sf*by,wy=sf*bx+cf*by;X[0]=wx+(X[0]-wx)*gg;X[1]=wy+(X[1]-wy)*gg;rx*=gg;ry*=gg;}}
    D psT=s.psi+s.r*tau,cT=cos(psT),sT=sin(psT);
    hpr(s.V,s.r,TSTEP,E,-sg,WST,r1);
    /* target ankle rel to stance ankle, in heading-T frame */
    D dx=X[0]+PIV*cf,dy=X[1]+PIV*sf;
    D lx=cT*dx+sT*dy-r1[0]-PIV+s.off,ly=-sT*dx+cT*dy-r1[1]+s.offy;
    D wl=ly*sg;wl=clampd(wl,LATMIN,0.48);ly=wl*sg;lx=clampd(lx,-0.5,LMAX);
    s.lastlen=lx;s.ylat=wl;
    {D sc=1;if(lx>LSH)sc=fmin(sc,LSH/lx);if(wl>WSH)sc=fmin(sc,WSH/wl);sc=fmax(sc,0.78);D Tn=TSTEP*sc;if(phs<0.75)s.T+=clampd(Tn-s.T,-0.004,0.002);}
    D tg[2]={k.sole[st][0]+cT*lx-sT*ly,k.sole[st][1]+sT*lx+cT*ly};
    if(!s.tgtok){s.tgt[0]=tg[0];s.tgt[1]=tg[1];s.tgtok=1;}
    else for(int i=0;i<2;i++)s.tgt[i]+=(tg[i]-s.tgt[i])/8;
    zt=ZWALK-clampd((lx-0.52)*ZL,0,ZLM);
    s.zref+=clampd(zt-s.zref,-0.4*DT,0.3*DT);
  }
  if(!s.walking||(t-s.ts>0.08&&t-s.ts<0.2&&con[st]))s.fl+=0.01*(k.sole[st][2]-s.fl);
  /* ---- QP assembly ---- */
  int nf=s.walking?1:2;int feet[2]={s.walking?st:0,1};int N=18+12*nf;NN=N;D FS=k.mt*G;
  memset(H,0,sizeof H);memset(gv,0,sizeof gv);
  D a[MAXN];
  for(int i=0;i<6;i++){memset(a,0,sizeof a);for(int j=0;j<18;j++)a[j]=k.M[i][j]/k.mt;for(int f=0;f<nf;f++)for(int c=0;c<4;c++)for(int l=0;l<3;l++)a[18+12*f+3*c+l]=-k.Jc[feet[f]][c][l][i]*G;row(a,-k.h[i]/k.mt,2e4);}
  for(int f=0;f<nf;f++){int F=feet[f];for(int i=0;i<3;i++){
    memset(a,0,sizeof a);memcpy(a,k.Js[F][i],144);row(a,-k.as[F][i]-20*k.vs[F][i],300);
    memset(a,0,sizeof a);memcpy(a,k.Jfw[F][i],144);row(a,-k.alf[F][i]-20*k.wf[F][i],i==2?WSTZ:30);}}
  D vzw=clampd(6.8*(s.zref-k.p[2]),-0.5,0.3),azw=clampd(22*(vzw-k.vcom[2]),-7,9);
  memset(a,0,sizeof a);memcpy(a,k.Jcom[2],144);row(a,azw-k.acom[2],100);
  for(int d=0;d<2;d++){memset(a,0,sizeof a);for(int f=0;f<nf;f++)for(int c=0;c<4;c++)a[18+12*f+3*c+2]=11.5*(k.corner[feet[f]][c][d]-cop[d]);row(a,0,WCOP);}
  /* trunk */
  {D Rd[9],Rp[9];rot(2,yaw,Rd);rot(1,PITCH,Rp);mm(Rd,Rp,Rd);D er[3]={0,0,0};
   for(int c=0;c<3;c++){D u[3]={k.R[c],k.R[3+c],k.R[6+c]},v[3]={Rd[c],Rd[3+c],Rd[6+c]},x[3];cross(u,v,x);for(int i=0;i<3;i++)er[i]+=0.5*x[i];}
   D soft=t<s.sgood?0.6:1;
   for(int i=0;i<2;i++){memset(a,0,sizeof a);a[3+i]=1;row(a,160*soft*er[i]-24*k.w[i],WTR);}
   memset(a,0,sizeof a);a[5]=1;row(a,clampd(100*wrap(s.psi-yaw)+18*(s.r-k.w[2]),-40,40),WYAW);}
  if(s.walking){int sw=1-st;D tp=t-s.ts,T=s.T,ph=clampd(tp/T,0,1);
    D sc=(1-cos(M_PI*ph))/2,sd=M_PI/T*sin(M_PI*ph)/2,sdd=M_PI*M_PI/T/T*cos(M_PI*ph)/2;if(ph>=1)sd=sdd=0;
    D lh[2]={-sin(s.psi)*sg,cos(s.psi)*sg};
    D l0=(s.sw0[0]-k.sole[st][0])*lh[0]+(s.sw0[1]-k.sole[st][1])*lh[1],l1=(s.tgt[0]-k.sole[st][0])*lh[0]+(s.tgt[1]-k.sole[st][1])*lh[1];
    D bow=clampd(CLEAR-0.7*fmin(l0,l1)-0.3*fmax(l0,l1),0,0.14);
    int lock=k.q[sw*6+2]<KLK&&ph<0.6;if(lock){memset(a,0,sizeof a);a[6+sw*6+2]=1;row(a,clampd(400*(0.75-k.q[sw*6+2])-30*k.dq[sw*6+2],0,250),20);}D bs=bow*sin(M_PI*ph)*sin(M_PI*ph),bd=bow*M_PI/T*sin(2*M_PI*ph),bdd=bow*2*M_PI*M_PI/T/T*cos(2*M_PI*ph);if(ph>=1)bd=bdd=0;
    for(int i=0;i<2;i++){D dd=s.tgt[i]-s.sw0[i];D pd=s.sw0[i]+dd*sc+lh[i]*bs,vd=dd*sd+lh[i]*bd,ad=dd*sdd+lh[i]*bdd;
      D ac=clampd(ad+500*(pd-k.sole[sw][i])+40*(vd-k.vs[sw][i]),-150,150);
      memset(a,0,sizeof a);memcpy(a,k.Js[sw][i],144);row(a,ac-k.as[sw][i],lock?0.3*WSWH:WSWH);}
    D zd,zv,za;
    zd=HSW*sin(M_PI*ph)*sin(M_PI*ph);zv=HSW*M_PI/T*sin(2*M_PI*ph);za=HSW*2*M_PI*M_PI/T/T*cos(2*M_PI*ph);
    zd+=s.sw0[2]*(1-ph)+(s.fl-0.002)*ph;
    if(ph>=1){zd=s.fl-0.002-0.8*(tp-T);zv=-0.8;za=0;}
    D ac=clampd(za+600*(zd-k.sole[sw][2])+45*(zv-k.vs[sw][2]),-120,120);
    memset(a,0,sizeof a);memcpy(a,k.Js[sw][2],144);row(a,ac-k.as[sw][2],lock?0.1*WSWZ:WSWZ);
    D Rd[9],er[3]={0,0,0};rot(2,s.psi+s.r*fmax(T-tp,0),Rd);
    for(int c=0;c<3;c++){D u[3]={k.Rf[sw][c],k.Rf[sw][3+c],k.Rf[sw][6+c]},v[3]={Rd[c],Rd[3+c],Rd[6+c]},x[3];cross(u,v,x);for(int i=0;i<3;i++)er[i]+=0.5*x[i];}
    for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,k.Jfw[sw][i],144);row(a,clampd(500*er[i]-40*k.wf[sw][i],-200,200)-k.alf[sw][i],i==2?WSFY:WSFO);}
  }
  for(int j=0;j<12;j++){D mg=j%6==2?0.02:0.03;D lo=QLO[j]+mg,hi=QHI[j]-mg,qa=k.q[j]+0.03*k.dq[j];
    if(qa<lo){memset(a,0,sizeof a);a[6+j]=1;row(a,clampd(400*(lo-k.q[j])-32*k.dq[j],0,300),20);}
    if(qa>hi){memset(a,0,sizeof a);a[6+j]=1;row(a,clampd(400*(hi-k.q[j])-32*k.dq[j],-300,0),20);}}
  for(int i=0;i<18;i++)H[i][i]+=1e-3;for(int i=18;i<N;i++)H[i][i]+=(i%3==2)?RFZ:RFT;
  for(int i=0;i<N;i++)for(int j=0;j<i;j++)H[j][i]=H[i][j];
  int m=0;memset(A,0,sizeof A);
  for(int j=0;j<12;j++){D lim=TMAX[j]*0.98;if(j%6==2)lim*=clampd(s.kn[j/6],0.36,1);
    D tr[MAXN];memset(tr,0,sizeof tr);for(int l=0;l<18;l++)tr[l]=k.M[6+j][l]/lim;
    for(int f=0;f<nf;f++)for(int c=0;c<4;c++)for(int l=0;l<3;l++)tr[18+12*f+3*c+l]=-k.Jc[feet[f]][c][l][6+j]*FS/lim;
    D h0=k.h[6+j]/lim;for(int l=0;l<N;l++){A[m][l]=tr[l];A[m+1][l]=-tr[l];}bb[m]=-1-h0;bb[m+1]=-1+h0;m+=2;}
  for(int f=0;f<nf;f++)for(int c=0;c<4;c++){int o=18+12*f+3*c;for(int d=0;d<2;d++)for(int g=-1;g<=1;g+=2){A[m][o+2]=MU;A[m][o+d]=g;bb[m]=0;m++;}}
  for(int f=0;f<nf;f++){int F=feet[f];for(int g=-1;g<=1;g+=2){for(int c=0;c<4;c++){int o=18+12*f+3*c;D rx=k.corner[F][c][0]-k.sole[F][0],ry=k.corner[F][c][1]-k.sole[F][1];
      rx-=0.0235*k.Rf[F][0];ry-=0.0235*k.Rf[F][3];A[m][o+1]=10*g*rx;A[m][o]=-10*g*ry;A[m][o+2]=10*s.cz;}bb[m]=0;m++;}}
  D x[MAXN];int act[MAXN],na=0;int it=qp(N,m,H,gv,A,bb,x,act,&na);
  int bad=it<0;for(int i=0;i<N;i++)if(!isfinite(x[i]))bad=1;
  D tq[12]={0};int sat=0;
  if(!bad){for(int j=0;j<12;j++){D q=k.h[6+j];for(int l=0;l<18;l++)q+=k.M[6+j][l]*x[l];
      for(int f=0;f<nf;f++)for(int c=0;c<4;c++)for(int l=0;l<3;l++)q-=k.Jc[feet[f]][c][l][6+j]*FS*x[18+12*f+3*c+l];
      tq[j]=q;D c=q/TMAX[j];if(j%6==2)c/=clampd(s.kn[j/6],0.36,1.1);cmd[j]=clampd(c,-1,1);if(fabs(cmd[j])>0.97)sat|=1<<j;}
    memcpy(s.qdd,x,sizeof s.qdd);s.have=1;}
  else s.have=0;
  /* expected com accel */
  D ae=k.acom[2];for(int l=0;l<18;l++)ae+=k.Jcom[2][l]*x[l];
  s.aeh[(s.hi+31)%32]=bad?0:ae;
  D am=0,ax=0;
  if(s.walking){D tp=t-s.ts;
    if(tp>0.05&&k.q[st*6+2]>0.3&&con[st]){am=(s.vzh[(s.hi+31)%32]-s.vzh[(s.hi+31-14)%32])/(14*DT);for(int i=0;i<14;i++)ax+=s.aeh[(s.hi+31-ADEL-i)%32]/14;
      D ra=clampd((am+G)/fmax(ax+G,4),0.3,1.5);
      s.kn[st]=clampd(s.kn[st]+KNRATE*s.kn[st]*(ra-1),0.36,1.05);}
    if(tp==0&&s.nstep>4){D c=fmax(s.kn[0],s.kn[1]);if(c<0.97&&fabs(s.kn[0]-s.kn[1])<0.12){D dm=clampd(0.4*(1-c)*k.mt,0,2);if(s.madd+dm<16){s.madd+=dm;s.kn[0]*=1+dm/k.mt;s.kn[1]*=1+dm/k.mt;}}
      if(c>1.04&&s.madd>0){D dm=clampd(0.4*(1-c)*k.mt,-1,0);s.madd+=dm;s.kn[0]*=1+dm/k.mt;s.kn[1]*=1+dm/k.mt;}}
  }
  D cc=cos(s.psi),ss=sin(s.psi);int sw=1-st;
  D qc[2]={0,0},fzz=1e-9,mz=0,fh[2]={0,0};for(int f=0;f<nf;f++)for(int c=0;c<4;c++){D*p=x+18+12*f+3*c,*cr=k.corner[feet[f]][c];fzz+=p[2];qc[0]+=p[2]*cr[0];qc[1]+=p[2]*cr[1];fh[0]+=p[0];fh[1]+=p[1];mz+=(cr[0]-k.sole[st][0])*p[1]-(cr[1]-k.sole[st][1])*p[0];}
  qc[0]/=fzz;qc[1]/=fzz;
  static int xc=0;static D xt[16];int xi0=xc%16,x1=(xc+4)%16;s.xh[xi0][0]=xi[0];s.xh[xi0][1]=xi[1];for(int i=0;i<2;i++)s.xr[xi0][i]=om*(xi[i]-qc[i]);xt[xi0]=t-s.ts;xc++;
  D rm[2]={0,0},re[2]={0,0};if(t-s.ts>0.03)for(int i=0;i<2;i++){rm[i]=(xi[i]-s.xh[x1][i])/(12*DT);for(int j=0;j<12;j++)re[i]+=s.xr[(xi0+16-j)%16][i]/12;}
  D rq[2]={k.com[0]-k.sole[st][0],k.com[1]-k.sole[st][1]};D ve[2]={(xi[0]-k.com[0])*om,(xi[1]-k.com[1])*om};
  D fz=0;for(int f=0;f<nf;f++)for(int c=0;c<4;c++)fz+=x[18+12*f+3*c+2];
  D o[]={s.walking?s.nstep:-1,st,t-s.ts,s.T,s.V,cc*k.vcom[0]+ss*k.vcom[1],cc*e[0]+ss*e[1],-ss*e[0]+cc*e[1],s.offy,s.lastlen,s.ylat,k.sole[sw][2],s.zref,k.p[2],k.vcom[2],wrap(fy-s.psi),wrap(yaw-s.psi),k.vs[st][0],k.vs[st][1],k.wf[st][2],sat,it,s.kn[0],s.kn[1],s.cz,s.b[0],s.b[1],s.prog,ae,fz,rp[0],rp[1],be,s.r,cc*(qc[0]-k.sole[st][0])+ss*(qc[1]-k.sole[st][1]),-ss*(qc[0]-k.sole[st][0])+cc*(qc[1]-k.sole[st][1]),cc*(cop[0]-k.sole[st][0])+ss*(cop[1]-k.sole[st][1]),mz/fzz,hypot(fh[0],fh[1])/fzz,cc*rm[0]+ss*rm[1],cc*re[0]+ss*re[1],-ss*rm[0]+cc*rm[1],-ss*re[0]+cc*re[1],cc*ve[0]+ss*ve[1],cc*rq[0]+ss*rq[1],-ss*rq[0]+cc*rq[1],cc*(k.sole[sw][0]-s.tgt[0])+ss*(k.sole[sw][1]-s.tgt[1]),k.Rf[sw][2]*cc+k.Rf[sw][5]*ss,k.Rf[sw][5]*cc-k.Rf[sw][2]*ss,wrap(atan2(k.Rf[sw][3],k.Rf[sw][0])-s.psi),k.q[6*sw+2],k.q[6*st+2]};
  memcpy(nt,o,sizeof o);return sizeof o/sizeof(D);
}
/* maths check: M,h via finite differences done in python */
void dbg(const D*in,D*M,D*h,D*en){static Kin k;D Rz[9],Ry[9],Rx[9];memcpy(k.p,in,24);memcpy(k.v,in+3,24);rot(2,in[8],Rz);rot(1,in[7],Ry);rot(0,in[6],Rx);mm(Rz,Ry,k.R);mm(k.R,Rx,k.R);memcpy(k.w,in+9,24);memcpy(k.q,in+12,96);memcpy(k.dq,in+24,96);kin(&k,0);memcpy(M,k.M,sizeof k.M);memcpy(h,k.h,sizeof k.h);
  en[0]=k.mt;for(int i=0;i<3;i++){en[1+i]=k.com[i];en[4+i]=k.vcom[i];en[7+i]=k.acom[i];en[10+i]=k.sole[0][i];en[13+i]=k.vs[0][i];en[16+i]=k.as[0][i];}
  angmom(&k,k.com,en+19);}
