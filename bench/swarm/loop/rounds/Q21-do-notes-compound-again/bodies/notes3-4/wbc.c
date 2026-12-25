#include <math.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#define NV 18
#define MX 42
#define MC 160
#define DT 0.002
#define G 9.81
typedef double D;
static D clampd(D x,D a,D b){return x<a?a:(x>b?b:x);}
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mul(const D A[3][3],const D B[3][3],D C[3][3]){D T[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,T,sizeof T);}
static void mv(const D A[3][3],const D*b,D*c){D t[3];for(int i=0;i<3;i++)t[i]=A[i][0]*b[0]+A[i][1]*b[1]+A[i][2]*b[2];memcpy(c,t,sizeof t);}
static void rot(int ax,D a,D R[3][3]){D c=cos(a),s=sin(a);memset(R,0,72);R[ax][ax]=1;int i=(ax+1)%3,j=(ax+2)%3;R[i][i]=c;R[i][j]=-s;R[j][i]=s;R[j][j]=c;}

/* ---------- robot model ---------- */
static const int AX[6]={2,0,1,1,1,0};
static const D TL[12]={90,140,180,180,110,80,90,140,180,180,110,80};
static const D QLO[6]={-25,-28,-75,-5,-45,-25},QHI[6]={25,28,55,115,45,25};
typedef struct{
  D M[NV][NV],h[NV];           /* M a + h = S'tau + J'f ; h includes gravity+damping */
  D m,com[3],vcom[3],Jc[3][NV],bc[3];
  D sole[2][3],vs[2][3],ws[2][3],Rf[2][3][3],Js[2][6][NV],bs[2][6]; /* point under the ankle on the sole */
  D R0[3][3],w0[3],fyaw[2];
  D Lb[7][3],pb[7][3],vb[7][3],mb[7];
} Model;
static void addbody(Model*o,int id,D m,const D*I,const D R[3][3],const D*p,const D*v,const D*ab,const D*w,const D*al,D Jv[3][NV],D Jw[3][NV]){
  D Iw[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)Iw[i][j]=R[i][0]*I[0]*R[j][0]+R[i][1]*I[1]*R[j][1]+R[i][2]*I[2]*R[j][2];
  D IJ[3][NV];for(int i=0;i<3;i++)for(int k=0;k<NV;k++)IJ[i][k]=Iw[i][0]*Jw[0][k]+Iw[i][1]*Jw[1][k]+Iw[i][2]*Jw[2][k];
  D Lw[3],t[3],n[3],F[3];mv(Iw,w,Lw);cross(w,Lw,t);mv(Iw,al,n);
  for(int i=0;i<3;i++){n[i]+=t[i];F[i]=m*(ab[i]+(i==2?G:0));}
  for(int a=0;a<NV;a++){
    for(int b=0;b<NV;b++)for(int i=0;i<3;i++)o->M[a][b]+=m*Jv[i][a]*Jv[i][b]+Jw[i][a]*IJ[i][b];
    for(int i=0;i<3;i++)o->h[a]+=Jv[i][a]*F[i]+Jw[i][a]*n[i];
  }
  for(int i=0;i<3;i++){o->com[i]+=m*p[i];o->vcom[i]+=m*v[i];o->bc[i]+=m*ab[i];for(int k=0;k<NV;k++)o->Jc[i][k]+=m*Jv[i][k];o->Lb[id][i]=Lw[i];o->pb[id][i]=p[i];o->vb[id][i]=v[i];}
  o->mb[id]=m;o->m+=m;
}
typedef struct{D p[3],v[3],rpy[3],gy[3],q[12],dq[12];}Raw;
static void model(Model*o,const Raw*s,D mtr){
  memset(o,0,sizeof*o);
  D A[3][3],B[3][3];rot(2,s->rpy[2],A);rot(1,s->rpy[1],B);mul(A,B,A);rot(0,s->rpy[0],B);mul(A,B,o->R0);
  mv(o->R0,s->gy,o->w0);
  D Jv0[3][NV]={{0}},Jw0[3][NV]={{0}};for(int i=0;i<3;i++)Jw0[i][3+i]=1;
  static const D z3[3]={0,0,0};
  #define POINT(r_,w_,al_,pv,vv,av,Pout,Vout,Aout) {D t1[3],t2[3];cross(w_,r_,t1);cross(w_,t1,t2);D t3[3];cross(al_,r_,t3);for(int i=0;i<3;i++){Pout[i]=pv[i]+r_[i];Vout[i]=vv[i]+t1[i];Aout[i]=av[i]+t2[i]+t3[i];}}
  /* trunk */
  {D c[3]={0,0,0.20},r[3],p[3],v[3],a[3];mv(o->R0,c,r);POINT(r,o->w0,z3,s->p,s->v,z3,p,v,a);
   D Jv[3][NV]={{0}};for(int i=0;i<3;i++){Jv[i][i]=1;}
   for(int k=0;k<3;k++){D e[3]={0},c2[3];e[k]=1;cross(e,r,c2);for(int i=0;i<3;i++)Jv[i][3+k]=c2[i];}
   D I[3]={1.1,1.0,0.35};addbody(o,0,mtr,I,o->R0,p,v,a,o->w0,z3,Jv,Jw0);}
  for(int L=0;L<2;L++){
    D R[3][3];memcpy(R,o->R0,72);D w[3],al[3]={0,0,0};memcpy(w,o->w0,24);
    D off[3]={0,L==0?0.105:-0.105,-0.06},r[3],p[3],v[3],a[3];mv(R,off,r);POINT(r,w,al,s->p,s->v,z3,p,v,a);
    D ax[6][3],org[6][3];D Jw[3][NV];memcpy(Jw,Jw0,sizeof Jw);
    #define JAC(P_,nj,Jv) memset(Jv,0,sizeof Jv);for(int i=0;i<3;i++)Jv[i][i]=1;for(int k=0;k<3;k++){D e[3]={0},rr[3],c2[3];e[k]=1;for(int i=0;i<3;i++)rr[i]=P_[i]-s->p[i];cross(e,rr,c2);for(int i=0;i<3;i++)Jv[i][3+k]=c2[i];}for(int k=0;k<nj;k++){D rr[3],c2[3];for(int i=0;i<3;i++)rr[i]=P_[i]-org[k][i];cross(ax[k],rr,c2);for(int i=0;i<3;i++)Jv[i][6+6*L+k]=c2[i];}
    for(int j=0;j<6;j++){
      int k=6*L+j;D e[3]={0};e[AX[j]]=1;mv(R,e,ax[j]);memcpy(org[j],p,24);
      D wa[3];cross(w,ax[j],wa);for(int i=0;i<3;i++){al[i]+=wa[i]*s->dq[k];w[i]+=ax[j][i]*s->dq[k];Jw[i][6+k]=ax[j][i];}
      D Q[3][3];rot(AX[j],s->q[k],Q);mul(R,Q,R);
      if(j==2||j==3||j==5){
        D c[3]={0,0,-0.2},rc[3],pc[3],vc[3],ac[3],Jv[3][NV];if(j==5){c[0]=0.035;c[2]=-0.035;}
        mv(R,c,rc);POINT(rc,w,al,p,v,a,pc,vc,ac);JAC(pc,(j+1),Jv);
        D I2[3]={0.065,0.065,0.01},I3[3]={0.042,0.042,0.005},I5[3]={0.0015,0.0055,0.0065};
        addbody(o,1+3*L+(j==2?0:j==3?1:2),j==2?4.5:j==3?3.0:1.2,j==2?I2:j==3?I3:I5,R,pc,vc,ac,w,al,Jv,Jw);
        if(j!=5){D l[3]={0,0,-0.4},rl[3],p2[3],v2[3],a2[3];mv(R,l,rl);POINT(rl,w,al,p,v,a,p2,v2,a2);memcpy(p,p2,24);memcpy(v,v2,24);memcpy(a,a2,24);}
        else{D l[3]={0,0,-0.06},rl[3];mv(R,l,rl);POINT(rl,w,al,p,v,a,o->sole[L],o->vs[L],ac);JAC(o->sole[L],6,Jv);
          for(int i=0;i<3;i++){o->bs[L][i]=ac[i];o->bs[L][3+i]=al[i];o->ws[L][i]=w[i];for(int n=0;n<NV;n++){o->Js[L][i][n]=Jv[i][n];o->Js[L][3+i][n]=Jw[i][n];}}
          memcpy(o->Rf[L],R,72);o->fyaw[L]=atan2(R[1][0],R[0][0]);}
      }
    }
  }
  for(int i=0;i<3;i++){o->com[i]/=o->m;o->vcom[i]/=o->m;o->bc[i]/=o->m;for(int k=0;k<NV;k++)o->Jc[i][k]/=o->m;}
  for(int j=0;j<12;j++){o->M[6+j][6+j]+=0.08;o->h[6+j]+=1.8*s->dq[j];}
}
static void angmom(const Model*o,const D*c,D*L){L[0]=L[1]=L[2]=0;for(int b=0;b<7;b++){D r[3],t[3];for(int i=0;i<3;i++)r[i]=o->pb[b][i]-c[i];cross(r,o->vb[b],t);for(int i=0;i<3;i++)L[i]+=o->mb[b]*t[i]+o->Lb[b][i];}}

/* ---------- QP: least squares rows, inequalities a'x>=b, dual active set ---------- */
typedef struct{int n,nc;D H[MX][MX],g[MX],A[MC][MX],b[MC];D x[MX];int na,act[MX],it,id[MC];}QP;
static void task(QP*q,const D*a,D b,D w){D w2=w*w;for(int i=0;i<q->n;i++){if(a[i]==0)continue;D t=w2*a[i];q->g[i]+=t*b;for(int j=0;j<=i;j++)q->H[i][j]+=t*a[j];}}
static void ineq(QP*q,const D*a,D b){memcpy(q->A[q->nc],a,sizeof(D)*q->n);q->b[q->nc++]=b;}
static void solve(QP*q){
  int n=q->n;static __thread D L[MX][MX],Y[MC][MX];D z[MX],ny[MC];
  for(int i=0;i<n;i++)for(int j=0;j<=i;j++){D s=q->H[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j)L[i][i]=sqrt(s>1e-12?s:1e-12);else L[i][j]=s/L[j][j];}
  for(int i=0;i<n;i++){D s=q->g[i];for(int k=0;k<i;k++)s-=L[i][k]*z[k];z[i]=s/L[i][i];}
  for(int c=0;c<q->nc;c++){D t=0;for(int i=0;i<n;i++){D s=q->A[c][i];for(int k=0;k<i;k++)s-=L[i][k]*Y[c][k];Y[c][i]=s/L[i][i];t+=Y[c][i]*Y[c][i];}ny[c]=sqrt(t)+1e-12;}
  int A[MX],na=0;D u[MX+1];char ign[MC]={0};int it=0;
  while(it<150){
    int p=-1;D worst=1e-7;
    for(int c=0;c<q->nc;c++){if(ign[c])continue;D s=-q->b[c];for(int i=0;i<n;i++)s+=Y[c][i]*z[i];s=-s/ny[c];if(s>worst){int in=0;for(int k=0;k<na;k++)if(A[k]==c)in=1;if(!in){worst=s;p=c;}}}
    if(p<0)break;
    D up=0;
    while(it++<150){
      D C[MX][MX],r[MX],d[MX];
      for(int i=0;i<na;i++){D s=0;for(int k=0;k<n;k++)s+=Y[A[i]][k]*Y[p][k];r[i]=s;for(int j=0;j<=i;j++){D t=0;for(int k=0;k<n;k++)t+=Y[A[i]][k]*Y[A[j]][k];for(int k=0;k<j;k++)t-=C[i][k]*C[j][k];if(i==j)C[i][i]=sqrt(t>1e-14?t:1e-14);else C[i][j]=t/C[j][j];}}
      for(int i=0;i<na;i++){for(int k=0;k<i;k++)r[i]-=C[i][k]*r[k];r[i]/=C[i][i];}
      for(int i=na-1;i>=0;i--){for(int k=i+1;k<na;k++)r[i]-=C[k][i]*r[k];r[i]/=C[i][i];}
      D dd=0,s=q->b[p];for(int k=0;k<n;k++){D t=Y[p][k];for(int i=0;i<na;i++)t-=Y[A[i]][k]*r[i];d[k]=t;dd+=t*t;s-=Y[p][k]*z[k];}
      D t1=1e300,t2=dd>1e-9*ny[p]*ny[p]&&na<n?s/dd:1e300;int jd=-1;
      for(int i=0;i<na;i++)if(r[i]>1e-12&&u[i]/r[i]<t1){t1=u[i]/r[i];jd=i;}
      if(t1>1e299&&t2>1e299){ign[p]=1;break;}
      D t=t1<t2?t1:t2;
      if(t2<1e299)for(int k=0;k<n;k++)z[k]+=t*d[k];
      for(int i=0;i<na;i++)u[i]-=t*r[i];up+=t;
      if(t2<=t1){A[na]=p;u[na++]=up;break;}
      for(int i=jd;i<na-1;i++){A[i]=A[i+1];u[i]=u[i+1];}na--;
    }
  }
  q->it=it;q->na=na;memcpy(q->act,A,sizeof A);
  for(int i=n-1;i>=0;i--){D s=z[i];for(int k=i+1;k<n;k++)s-=L[k][i]*q->x[k];q->x[i]=s/L[i][i];}
}

/* ---------- parameters ---------- */
enum{P_V,P_T,P_W,P_ZP,P_PIV,P_KCP,P_CPF,P_CPB,P_CPS,P_HSW,P_WYAW,P_ACC,P_RMAX,P_MU,P_WSW,P_PASS,P_PITCH,P_WCOP,P_LAT,P_PACE,P_CAUT,P_KZ,P_WSL,P_N};
static const D PDEF[P_N]={2.0,0.28,0.20,0.80,0.03,2.0,0.10,0.08,0.035,0.075,2,1.25,0.7,0.6,2.0,0.20,0.0,150,1.1,81,0,6.8,2.0};
#define NDBG 54
typedef struct{
  D P[P_N];int n;            /* ticks since (re)start */
  int phase;                 /* 0 stand/shift, 1 walk */
  int st;D ph,ts,T;          /* stance leg, phase, time in step, step time */
  D V,r,psi,V0;              /* setting, turn rate, heading */
  D piv[2],s0[2],psi0;       /* pivot of stance, reference start (world) */
  D lift[3],tgt[2],tgt0[2];int tinit;D offx[2],ex0;D zlow,zref;D tyaw;
  D dist;                    /* disturbance timer */
  D goal[2],gd;int hg;D prog;D tt;
  D rint[2],win[24][2];int nw,jc;D bias[2];
  D fk[2],madd;D baz[14],bexp[14],bsu[14],bvz[15];int nb;
  D dbg[NDBG];char ev[600];int nev;int ntrip;
  D wcur,x0[2];D vfil,vx;D wdt;
  Model o;QP q;
}Ctl;
Ctl*ctl_new(const D*p){Ctl*c=calloc(1,sizeof*c);memcpy(c->P,p?p:PDEF,sizeof PDEF);c->fk[0]=c->fk[1]=1;c->V=0;return c;}
void ctl_def(D*p){memcpy(p,PDEF,sizeof PDEF);}
int ctl_np(void){return P_N;}
void ctl_restart(Ctl*c){c->n=0;c->phase=0;c->nw=0;c->jc=0;c->nb=0;c->V=0;c->r=0;c->dist=0;c->offx[0]=c->offx[1]=0;c->ex0=0;c->tinit=0;}
const char*ctl_ev(Ctl*c){c->ev[c->nev]=0;c->nev=0;return c->ev;}

#define TDF 0.935
static void refstart(Ctl*c,D w,D V,D r,int st,D psi,D T,D*s){ /* start offset of the capture point from the pivot, world */
  D E=exp(w*T),a=r*T;
  D dr=E-cos(a),di=-sin(a),nr=V*T*cos(a/2),ni=V*T*sin(a/2),dn=dr*dr+di*di;
  D fx=(nr*dr+ni*di)/dn,fy=(ni*dr-nr*di)/dn;
  fy+=(st==0?-1:1)*c->P[P_W]/(E+1);
  s[0]=cos(psi)*fx-sin(psi)*fy;s[1]=sin(psi)*fx+cos(psi)*fy;
}
static void coprule(Ctl*c,const D*e,D fy,D*p,int st){ /* CoP shift from pivot, world, for capture error e */
  D k=c->P[P_KCP],cy=cos(fy),sy=sin(fy);D a=k*(cy*e[0]+sy*e[1]),b=k*(-sy*e[0]+cy*e[1]);
  D cf=c->P[P_CPF];if(c->fk[st]<0.7)cf=fmin(cf,0.055);
  a=clampd(a,-c->P[P_CPB],cf);{D eb=fabs(b)/k,cs=c->P[P_CPS]+clampd((eb-0.06)*0.2,0,0.010);b=clampd(b,-cs,cs);}
  p[0]=cy*a-sy*b;p[1]=sy*a+cy*b;
}
static void begin_step(Ctl*c,int st,D w,D V,const D*xi){
  Model*o=&c->o;c->st=st;c->ts=0;c->ph=0;c->T=c->P[P_T];if(c->fk[st]<0.7)c->T*=0.87;
  D fy=o->fyaw[st];c->piv[0]=o->sole[st][0]+c->P[P_PIV]*cos(fy);c->piv[1]=o->sole[st][1]+c->P[P_PIV]*sin(fy);
  c->psi0=c->psi;refstart(c,w,V,c->r,st,c->psi,c->P[P_T]*TDF*(c->fk[st]<0.7?0.87:1),c->s0);
  memcpy(c->lift,o->sole[1-st],24);c->tinit=0;c->zlow=0;c->nb=0;
  c->x0[0]=xi[0];c->x0[1]=xi[1];
}

/* in: t,x,y,z,v3,rpy,gyro,q12,dq12,contact2,goal2 = 41 ; out: 12 commands */
void ctl_step(Ctl*c,const D*in,D*out){
  const D*P=c->P;Raw s;memcpy(s.p,in+1,24);memcpy(s.v,in+4,24);memcpy(s.rpy,in+7,24);memcpy(s.gy,in+10,24);memcpy(s.q,in+13,96);memcpy(s.dq,in+25,96);
  D t=in[0]*DT;const D*con=in+37,*goal=in+39;Model*o=&c->o;c->tt=t;
  /* tilt jumps the gyro did not feel */
  {
    D ro=s.rpy[0]-c->bias[0],pi=s.rpy[1]-c->bias[1];
    D rd=s.gy[0]+tan(pi)*(sin(ro)*s.gy[1]+cos(ro)*s.gy[2]),pd=cos(ro)*s.gy[1]-sin(ro)*s.gy[2];
    if(c->nw==0){c->rint[0]=c->rint[1]=0;}
    c->rint[0]+=rd*DT;c->rint[1]+=pd*DT;
    memmove(c->win[0],c->win[1],sizeof(D)*46);c->win[23][0]=s.rpy[0]-c->rint[0];c->win[23][1]=s.rpy[1]-c->rint[1];c->nw++;
    if(c->nw>=24){
      D d[2];for(int k=0;k<2;k++){D a=0,b=0;for(int i=0;i<8;i++){a+=c->win[23-i][k];b+=c->win[i][k];}d[k]=(a-b)/8;}
      if(fabs(d[0])>0.02||fabs(d[1])>0.02)c->jc++;else c->jc=0;
      if(c->jc>=9){c->bias[0]+=d[0];c->bias[1]+=d[1];c->nw=0;c->jc=0;
        if(c->nev<450)c->nev+=sprintf(c->ev+c->nev,"BIAS %.3f %.3f;",d[0],d[1]);}
    }
    s.rpy[0]-=c->bias[0];s.rpy[1]-=c->bias[1];
  }
  model(o,&s,31+c->madd);
  D zc=clampd(o->com[2],0.7,1.0),w=sqrt(G/zc);
  D gx=goal[0]-s.p[0],gy=goal[1]-s.p[1],gd=hypot(gx,gy);
  if(!c->hg||hypot(goal[0]-c->goal[0],goal[1]-c->goal[1])>0.1){c->hg=1;c->goal[0]=goal[0];c->goal[1]=goal[1];c->gd=gd;}
  c->prog+=c->gd-gd;c->gd=gd;
  if(c->n==0){c->psi=s.rpy[2];c->zref=s.p[2];c->phase=0;c->st=0;c->V=0;c->r=0;c->vfil=0;}
  c->n++;D tr=c->n*DT;
  int st=c->st,sw=1-st;
  /* pace and heading */
  D be=wrap(atan2(gy,gx)-c->psi),ab=fabs(be);
  D weak=fmin(c->fk[0],c->fk[1]);
  D Vs=P[P_V];if(weak<0.7)Vs=fmin(Vs,2.45);
  {D v=hypot(s.v[0],s.v[1]);c->vfil+=0.01*(v-c->vfil);}
  if(t>10&&P[P_PACE]>0){D need=(P[P_PACE]-c->prog)/fmax(40-t,0.5);Vs=fmin(Vs,fmax(1.3,need/0.88));}
  D vt=Vs*clampd(1.15-0.6*ab,0.45,1);
  D rmax=fmin(P[P_RMAX],P[P_LAT]/fmax(c->vfil,0.3));
  {D sb=ab>M_PI/2?1:sin(ab);D den=2*gd*sb-1.5;if(den>0.01){D R=fmax((gd*gd-0.5625)/den,0.3);if(ab>0.5)vt=fmin(vt,fmax(0.5,R*P[P_RMAX]/0.9));}}
  D rt=clampd(2.5*be,-rmax,rmax);
  if(c->dist>0){c->dist-=DT;vt*=0.92;rt*=0.6;}
  if(c->phase){
    c->V+=clampd(vt-c->V,-2.0*DT,P[P_ACC]*DT);
    c->r+=clampd(rt-c->r,-2*DT,2*DT);c->psi=c->psi+c->r*DT;
    D ey=wrap(c->psi-s.rpy[2]);if(fabs(ey)>0.5)c->psi=s.rpy[2]+(ey>0?0.5:-0.5);
  }
  /* capture point */
  D xi[2],copd[2],cpe[2]={0,0};int nf;D zpr=P[P_ZP];if(weak<0.7)zpr+=0.010;
  D cps[2];
  D L[3];D cen[3];
  if(c->phase==0){cen[0]=0.5*(o->sole[0][0]+o->sole[1][0]);cen[1]=0.5*(o->sole[0][1]+o->sole[1][1]);cen[2]=0;}
  else{memcpy(cen,o->sole[st],24);cen[2]=0;}
  angmom(o,cen,L);D ve[2]={L[1]/(o->m*zc),-L[0]/(o->m*zc)};
  xi[0]=o->com[0]+ve[0]/w;xi[1]=o->com[1]+ve[1]/w;
  /* touchdown */
  if(c->phase==0&&tr>0.60&&c->n>2){
    c->phase=1;c->V=0.35;begin_step(c,0,w,c->V,xi);st=0;sw=1;
  } else if(c->phase==1){
    D dt2=hypot(o->sole[sw][0]-c->tgt[0],o->sole[sw][1]-c->tgt[1]);
    if((con[sw]>0.5&&(c->ph>0.93||(c->ph>0.6&&dt2<0.22)))||c->ts>c->T+0.15){
      D dur=c->ts,ph=c->ph;
      if(c->nev<450)c->nev+=sprintf(c->ev+c->nev,"%c%.2f e%+.0f%+.0f d%.0f z%.0f c%d;",sw?'R':'L',dur,c->x0[0]*0+c->ex0*100,0.0,dt2*100,o->sole[sw][2]*1000,(int)con[sw]);
      (void)ph;
      begin_step(c,sw,w,c->V,xi);st=c->st;sw=1-st;
      /* forward error at the start of the step -> offset */
      D e0=xi[0]-c->piv[0]-c->s0[0],e1=xi[1]-c->piv[1]-c->s0[1];
      D ef=cos(c->psi)*e0+sin(c->psi)*e1;c->ex0=ef;
      {int weakk=fmin(c->fk[0],c->fk[1])<0.7;D dv=0;if(ef<-0.10)dv=(ef+0.10)*2.5;if(ef>0.12)dv=(ef-0.12)*2.0;c->V=clampd(c->V+dv,0.4,fmax(2.5,c->V));
      c->offx[st]=clampd(c->offx[st]+0.3*clampd(ef,-0.06,0.05),weakk?-0.15:-0.07,0.12);}
      angmom(o,(D[3]){o->sole[st][0],o->sole[st][1],0},L);
      xi[0]=o->com[0]+L[1]/(o->m*zc)/w;xi[1]=o->com[1]-L[0]/(o->m*zc)/w;
    }
  }
  D swp[3]={0},swv[3]={0},swa[3]={0};D sd=0,wzsw=5;
  if(c->phase==0){
    nf=2;D a=clampd((tr-0.1)/0.4,0,1);a=a*a*(3-2*a);
    D fy=o->fyaw[0];D s0[2];refstart(c,w,0.35,0,0,c->psi,P[P_T],s0);
    D tx=o->sole[0][0]+P[P_PIV]*cos(fy)+s0[0],ty=o->sole[0][1]+P[P_PIV]*sin(fy)+s0[1];
    D mx=cen[0]+0.02*cos(fy),my=cen[1]+0.02*sin(fy);tx=mx+a*(tx-mx);ty=my+a*(ty-my);
    cpe[0]=xi[0]-tx;cpe[1]=xi[1]-ty;copd[0]=xi[0]+1.2*cpe[0];copd[1]=xi[1]+1.2*cpe[1];
    /* keep inside the feet */
    D cy=cos(c->psi),sy=sin(c->psi),lx=cy*(copd[0]-cen[0])+sy*(copd[1]-cen[1]),ly=-sy*(copd[0]-cen[0])+cy*(copd[1]-cen[1]);
    lx=clampd(lx,-0.05,0.12);ly=clampd(ly,-0.135,0.135);copd[0]=cen[0]+cy*lx-sy*ly;copd[1]=cen[1]+sy*lx+cy*ly;
    D b=clampd(tr/0.5,0,1);c->zref+=clampd(zpr-c->zref,-0.3*DT,0.3*DT);(void)b;
  }else{
    nf=1;c->ts+=DT;
    D fy=o->fyaw[st];
    D ex=exp(w*c->ts);D exc=fmin(ex,exp(w*(c->T+0.03)));
    cpe[0]=xi[0]-c->piv[0]-c->s0[0]*exc;cpe[1]=xi[1]-c->piv[1]-c->s0[1]*exc;
    coprule(c,cpe,fy,cps,st);copd[0]=c->piv[0]+cps[0];copd[1]=c->piv[1]+cps[1];
    if(hypot(cpe[0],cpe[1])>0.13&&c->ts>0.02&&tr>3)c->dist=1.0;
    /* predict the capture point at touchdown */
    D rem=fmax((TDF-c->ph)*c->T,0.0);D X[2]={xi[0],xi[1]};
    {int N=12;D h=rem/N,ea=exp(w*h);for(int i=0;i<N;i++){D rx=exp(w*fmin(c->ts+i*h,c->T+0.03));D e[2]={X[0]-c->piv[0]-c->s0[0]*rx,X[1]-c->piv[1]-c->s0[1]*rx},cp[2];coprule(c,e,fy,cp,st);for(int k=0;k<2;k++){D q=c->piv[k]+cp[k];X[k]=q+(X[k]-q)*ea;}}}
    D psn=c->psi+c->r*rem,sn[2];refstart(c,w,c->V+0*rem,c->r,sw,psn,P[P_T]*TDF*(c->fk[sw]<0.7?0.87:1),sn);
    D cn=cos(psn),sn_=sin(psn);
    D nt[2]={X[0]-sn[0]+(c->offx[sw]-P[P_PIV])*cn,X[1]-sn[1]+(c->offx[sw]-P[P_PIV])*sn_};
    /* relative to the stance foot: limits */
    D dx=nt[0]-o->sole[st][0],dy=nt[1]-o->sole[st][1];D lx=cn*dx+sn_*dy,ly=-sn_*dx+cn*dy;D side=sw==0?1:-1;
    D ls=ly*side,lraw=ls;ls=clampd(ls,0.13,0.52);lx=clampd(lx,-0.5,0.85);ly=ls*side;
    nt[0]=o->sole[st][0]+cn*lx-sn_*ly;nt[1]=o->sole[st][1]+sn_*lx+cn*ly;
    if(!c->tinit){c->tgt[0]=nt[0];c->tgt[1]=nt[1];c->tinit=1;}
    for(int k=0;k<2;k++)c->tgt[k]+=(nt[k]-c->tgt[k])/8;
    D Tn=P[P_T]*(c->fk[st]<0.7?0.87:1);D sc=1;if(lx>0.66)sc=0.66/lx;if(ls>0.32)sc=fmin(sc,0.32/ls);if(lraw<0.10&&tr>2)sc=fmin(sc,1-(0.10-lraw)*2.0);sc=clampd(sc,lraw<0.10?0.72:0.8,1);
    c->T+=(Tn*sc-c->T)/10;
    c->ph+=DT/c->T;D S=fmin(c->ph,1),sdot=c->ph<1?1/c->T:0;
    D g,gd1,gdd;{ /* trapezoidal acceleration: lower peak than a cosine */
      D a=0.05,AA=1/((0.5-a)*0.5),SS=S<0.5?S:1-S,ac,ve,po; /* ramp a up, hold, ramp a down to zero at 0.5 */
      D b=0.5-a;
      if(SS<a){ac=AA*SS/a;ve=AA*SS*SS/2/a;po=AA*SS*SS*SS/6/a;}
      else if(SS<b){D u=SS-a;ac=AA;ve=AA*a/2+AA*u;po=AA*a*a/6+AA*a/2*u+AA*u*u/2;}
      else{D u=SS-b,v0=AA*a/2+AA*(b-a),p0=AA*a*a/6+AA*a/2*(b-a)+AA*(b-a)*(b-a)/2;ac=AA*(1-u/a);ve=v0+AA*(u-u*u/2/a);po=p0+v0*u+AA*(u*u/2-u*u*u/6/a);}
      g=S<0.5?po:1-po;gd1=ve*sdot;gdd=(S<0.5?ac:-ac)*sdot*sdot;}if(c->ph>=1)gdd=0;
    /* bow round the standing leg */
    D l0=(-sn_*(c->lift[0]-o->sole[st][0])+cn*(c->lift[1]-o->sole[st][1]))*side;
    D f0=(cn*(c->lift[0]-o->sole[st][0])+sn_*(c->lift[1]-o->sole[st][1]));
    D bow=0;{D fr=(lx-f0)>0.05?clampd(-f0/(lx-f0),0,1):0.5;if(f0*lx<0||fabs(f0)<0.1){D lat=l0+(ls-l0)*fr;D sf=sin(M_PI*acos(clampd(1-2*fr,-1,1))/M_PI);bow=clampd((P[P_PASS]-lat)/fmax(sf,0.5),0,0.14);}}
    D bs=sin(M_PI*S)*bow,bv=M_PI*cos(M_PI*S)*sdot*bow,ba=-M_PI*M_PI*bs*sdot*sdot;
    D bd[2]={-sn_*side,cn*side};
    for(int k=0;k<2;k++){swp[k]=c->lift[k]+(c->tgt[k]-c->lift[k])*g+bs*bd[k];swv[k]=(c->tgt[k]-c->lift[k])*gd1+bv*bd[k];swa[k]=(c->tgt[k]-c->lift[k])*gdd+ba*bd[k];}
    D H=P[P_HSW],z0=c->lift[2],sp=sin(M_PI*S);
    swp[2]=z0*(1-S)*(1-S)+H*sp*sp;swv[2]=(-2*z0*(1-S)+H*M_PI*sin(2*M_PI*S))*sdot;swa[2]=(2*z0+2*H*M_PI*M_PI*cos(2*M_PI*S))*sdot*sdot;
    if(c->ph>=1){c->zlow+=0.8*DT;swp[2]=-c->zlow;swv[2]=-0.8;swa[2]=0;}
    swp[2]-=0.008*S*S;
    wzsw=S<0.5?5:20;sd=lx;c->tyaw=psn;
    D zr=zpr-clampd((lx-0.68)*0.5,0,0.05);c->zref+=clampd(zr-c->zref,-0.4*DT,0.3*DT);
  }
  /* ---- whole body least squares ---- */
  QP*q=&c->q;int nc=nf*4;q->n=NV+3*nc;q->nc=0;memset(q->H,0,sizeof q->H);memset(q->g,0,sizeof q->g);
  const D FS=100;D row[MX];
  D JF[NV][24];memset(JF,0,sizeof JF);D cx[8][3];
  for(int f=0;f<nf;f++){int l=nf==2?f:st;for(int k=0;k<4;k++){
    D lc[3]={k<2?0.145:-0.075,(k&1)?0.05:-0.05,0},rr[3];mv(o->Rf[l],lc,rr);int id=4*f+k;
    for(int i=0;i<3;i++)cx[id][i]=o->sole[l][i]+rr[i];
    for(int a=0;a<NV;a++){D jw[3]={o->Js[l][3][a],o->Js[l][4][a],o->Js[l][5][a]},cr[3];cross(jw,rr,cr);for(int i=0;i<3;i++)JF[a][3*id+i]=o->Js[l][i][a]+cr[i];}
  }}
  #define CLR memset(row,0,sizeof row)
  for(int a=0;a<6;a++){D sc=a<3?1/o->m:1/10.0;CLR;for(int k=0;k<NV;k++)row[k]=o->M[a][k]*sc;for(int k=0;k<3*nc;k++)row[NV+k]=-JF[a][k]*FS*sc;task(q,row,-o->h[a]*sc,1000);}
  D wst=nf==1?clampd((s.q[6*st+3]-0.02)/0.10,0.1,1):1;
  for(int f=0;f<nf;f++){int l=nf==2?f:st;for(int i=0;i<6;i++){CLR;memcpy(row,o->Js[l][i],sizeof(D)*NV);D v=i<3?o->vs[l][i]:o->ws[l][i-3];task(q,row,-20*v-o->bs[l][i],(i<3?300:(i==5&&nf==1?20:100))*wst);}}
  D zt=c->zref;if(nf==1){D pv=clampd(c->T-c->ts,0.05,0.11);D ax=o->sole[st][0]+0.06*o->Rf[st][0][2]-s.p[0]-pv*s.v[0],ay=o->sole[st][1]+0.06*o->Rf[st][1][2]-s.p[1]-pv*s.v[1];
    D hx=-0.105*(st==0?-sin(s.rpy[2]):sin(s.rpy[2])),hy2=-0.105*(st==0?cos(s.rpy[2]):-cos(s.rpy[2]));ax+=hx;ay+=hy2;
    D d2=ax*ax+ay*ay,R2=0.782*0.782;zt=fmin(zt,0.12+(R2-d2>0.25?sqrt(R2-d2):0.5));}
  D vz=s.v[2],vw=clampd(P[P_KZ]*(zt-s.p[2]),-0.7,0.30),azd=clampd(22*(vw-vz),-6,10);
  CLR;memcpy(row,o->Jc[2],sizeof(D)*NV);task(q,row,azd-o->bc[2],azd>-1&&nf==1&&c->fk[st]<0.65?8:(nf==1&&azd>-1?4+36*clampd((s.q[6*st+3]-0.10)/0.15,0,1):40));
  for(int k=0;k<2;k++){CLR;for(int i=0;i<nc;i++)row[NV+3*i+2]=(cx[i][k]-copd[k])*FS/(o->m*zc);task(q,row,0,P[P_WCOP]);}
  {
    D lag=nf==1?hypot(swp[0]-o->sole[sw][0],swp[1]-o->sole[sw][1]):0,wyaw=P[P_WYAW]*(1-0.75*clampd((lag-0.12)/0.15,0,1));
    D soft=c->dist>0?0.7:1,kp=160*soft,kd=24*sqrt(soft);D cy=cos(s.rpy[2]),sy=sin(s.rpy[2]);
    D er=-s.rpy[0],ep=P[P_PITCH]-s.rpy[1];
    D e[3]={cy*er-sy*ep,sy*er+cy*ep,wrap(c->psi-s.rpy[2])};
    for(int i=0;i<3;i++){CLR;row[3+i]=1;D des=i<2?kp*e[i]-kd*o->w0[i]:100*e[2]+18*(c->r-o->w0[2]);task(q,row,des,i<2?20:wyaw);}
  }
  if(nf==1){
    for(int i=0;i<3;i++){CLR;memcpy(row,o->Js[sw][i],sizeof(D)*NV);D kp=i<2?500:600,kd=i<2?40:45;
      D a=swa[i]+kp*(swp[i]-o->sole[sw][i])+kd*(swv[i]-o->vs[sw][i]);a=clampd(a,-150,150);
      task(q,row,a-o->bs[sw][i],i<2?P[P_WSW]:wzsw);}
    {D sy=sin(c->psi),cy=cos(c->psi);CLR;for(int k=0;k<NV;k++)row[k]=-sy*o->Js[sw][0][k]+cy*o->Js[sw][1][k];D ax=clampd(swa[0]+500*(swp[0]-o->sole[sw][0])+40*(swv[0]-o->vs[sw][0]),-150,150)-o->bs[sw][0],ay=clampd(swa[1]+500*(swp[1]-o->sole[sw][1])+40*(swv[1]-o->vs[sw][1]),-150,150)-o->bs[sw][1];task(q,row,-sy*ax+cy*ay,P[P_WSL]);}
    /* foot flat and along the heading at landing */
    D (*R)[3]=o->Rf[sw];D cy=cos(c->tyaw),sy=sin(c->tyaw);
    D Rd[3][3]={{cy,-sy,0},{sy,cy,0},{0,0,1}},er[3]={0,0,0};
    for(int j=0;j<3;j++){D a[3]={R[0][j],R[1][j],R[2][j]},b[3]={Rd[0][j],Rd[1][j],Rd[2][j]},cr[3];cross(a,b,cr);for(int i=0;i<3;i++)er[i]+=0.5*cr[i];}
    for(int i=0;i<3;i++){CLR;memcpy(row,o->Js[sw][3+i],sizeof(D)*NV);D wd=i==2?c->r:0;D a=clampd(400*er[i]+36*(wd-o->ws[sw][i]),-300,300);task(q,row,a-o->bs[sw][3+i],i<2?(c->ph<0.4?0.5:3.0):1.0);}
  }
  for(int i=0;i<q->n;i++)q->H[i][i]+=i<6?1e-6:(i<NV?1e-4*1.0:(((i-NV)%3)==2?1e-2:4e-2));
  D lim[12];for(int j=0;j<12;j++)lim[j]=TL[j]*0.985;for(int l=0;l<2;l++)if(c->fk[l]<0.65)lim[3+6*l]*=c->fk[l];
  D trow[12][MX];
  for(int j=0;j<12;j++){
    memset(trow[j],0,sizeof trow[j]);for(int k=0;k<NV;k++)trow[j][k]=o->M[6+j][k];for(int k=0;k<3*nc;k++)trow[j][NV+k]=-JF[6+j][k]*FS;
    ineq(q,trow[j],-lim[j]-o->h[6+j]);for(int k=0;k<q->n;k++)row[k]=-trow[j][k];ineq(q,row,-lim[j]+o->h[6+j]);
  }
  D mu=P[P_MU],hy=c->psi;D chy=cos(hy),shy=sin(hy);
  for(int i=0;i<nc;i++){int b=NV+3*i;CLR;row[b+2]=1;ineq(q,row,0);for(int k=0;k<8;k++){D an=k*M_PI/4;CLR;row[b+2]=(k&1)?0.96*mu:mu;row[b]=chy*cos(an)-shy*sin(an);row[b+1]=shy*cos(an)+chy*sin(an);ineq(q,row,0);}}
  for(int j=0;j<12;j++){int jj=j%6;D lo=QLO[jj]*M_PI/180+0.0,hi=QHI[jj]*M_PI/180-0.0;if(jj==3)lo=(nf==1&&j/6==st)?-0.01:0.08;if(jj==4&&(nf==2||j/6==st))lo-=0.03;
    int id=100+2*j;D ml=s.q[j]-lo,mh=hi-s.q[j];D vl=ml>0?-sqrt(2*250*ml):fmin(-ml*15,2),vh=mh>0?sqrt(2*250*mh):-fmin(-mh*15,2);
    if(ml>0)vl=fmax(vl,-ml*60);if(mh>0)vh=fmin(vh,mh*60);
    D al=clampd((vl-s.dq[j])/0.008,-1e4,j/6==st&&nf==1?(jj==3?40:100):300),ah=clampd((vh-s.dq[j])/0.008,j/6==st&&nf==1?-100:-300,1e4);
    if(al>-300){CLR;row[6+j]=1;q->id[q->nc]=id;ineq(q,row,al);}if(ah<300){CLR;row[6+j]=-1;q->id[q->nc]=id+1;ineq(q,row,-ah);}}
  solve(q);
  D tau[12];
  for(int j=0;j<12;j++){D a=o->h[6+j];for(int k=0;k<q->n;k++)a+=trow[j][k]*q->x[k];tau[j]=a;}
  D eff=0;
  for(int j=0;j<12;j++){D f=j==3?c->fk[0]:j==9?c->fk[1]:1;out[j]=clampd(tau[j]/TL[j]/f,-1,1);if(!(out[j]==out[j]))out[j]=0;eff+=out[j]*out[j]/12;if(fabs(tau[j])>0.97*lim[j])c->dbg[20+j]+=1;}
  /* knee strength / payload from the missing lift */
  D az=o->bc[2];for(int k=0;k<NV;k++)az+=o->Jc[2][k]*q->x[k];
  int kn=st*6+3;
  if(c->phase==1&&c->ts>0.02){
    D K[24][25];memset(K,0,sizeof K);
    for(int a=0;a<NV;a++){for(int b=0;b<NV;b++)K[a][b]=o->M[a][b];for(int i=0;i<6;i++){K[a][NV+i]=-o->Js[st][i][a];K[NV+i][a]=o->Js[st][i][a];}}
    K[6+kn][24]=1;
    for(int i=0;i<24;i++){int p=i;for(int r=i+1;r<24;r++)if(fabs(K[r][i])>fabs(K[p][i]))p=r;if(p!=i)for(int k=0;k<25;k++){D x=K[i][k];K[i][k]=K[p][k];K[p][k]=x;}
      for(int r=0;r<24;r++)if(r!=i&&K[r][i]!=0){D f=K[r][i]/K[i][i];for(int k=i;k<25;k++)K[r][k]-=f*K[i][k];}}
    D S=0;for(int k=0;k<NV;k++)S+=o->Jc[2][k]*K[k][24]/K[k][k];
    int N=14;memmove(c->bexp,c->bexp+1,sizeof(D)*(N-1));memmove(c->bsu,c->bsu+1,sizeof(D)*(N-1));memmove(c->bvz,c->bvz+1,sizeof(D)*N);
    c->bexp[N-1]=az;c->bsu[N-1]=S*out[kn]*180;c->bvz[N]=o->vcom[2];c->nb++;
    if(c->nb>N+2&&c->ts>0.05&&s.q[kn]>0.4&&con[sw]<0.5){
      D e=0,su=0;for(int i=0;i<N;i++){e+=c->bexp[i]/N;su+=c->bsu[i]/N;}
      /* expected values belong to the interval after each sample */
      D am=(c->bvz[N]-c->bvz[0])/(N*DT);
      c->dbg[12]=am-e;c->dbg[13]=su;
      if(su>2){D fe=clampd(c->fk[st]+(am-e)/su,0.3,1.2);c->fk[st]=clampd(c->fk[st]+0.03*(fe-c->fk[st]),0.36,1.1);}
    }
    D mxf=fmax(c->fk[0],c->fk[1]);
    c->madd=clampd(c->madd+clampd(0.96-mxf,-0.05,0.15)*DT*60*(mxf<0.96||c->madd>0),0,14);
  }
  D*d=c->dbg;d[0]=c->phase?st:-1;d[1]=c->ph;d[2]=cos(c->psi)*cpe[0]+sin(c->psi)*cpe[1];d[3]=-sin(c->psi)*cpe[0]+cos(c->psi)*cpe[1];d[4]=c->V;d[5]=c->r;d[6]=c->psi;d[7]=c->zref;d[8]=sd;d[9]=c->offx[st];d[10]=c->fk[0];d[11]=c->fk[1];
  d[14]=c->madd;d[15]=c->prog;d[16]+=eff;d[17]=o->ws[st][2];d[18]=q->it;d[19]=hypot(o->vs[st][0],o->vs[st][1]);
  d[32]=swp[0]-o->sole[sw][0];d[33]=swp[1]-o->sole[sw][1];d[34]=swp[2]-o->sole[sw][2];d[35]=c->T;d[36]=be;for(int i=0;i<14;i++)d[40+i]=i<q->na?(q->act[i]<24+9*nc?q->act[i]:q->id[q->act[i]]):-1;d[37]=0;d[38]=0;for(int i=0;i<nc;i++)d[37]+=q->x[NV+3*i+2]*FS;
  for(int i=0;i<nc;i++)d[38]+=((cx[i][0]-copd[0])*q->x[NV+3*i+1]-(cx[i][1]-copd[1])*q->x[NV+3*i])*FS/fmax(d[37],50);
  d[39]=s.rpy[1]+s.q[sw*6+2]+s.q[sw*6+3]+s.q[sw*6+4];
}
void ctl_dbg(Ctl*c,D*o){memcpy(o,c->dbg,sizeof c->dbg);memset(c->dbg+20,0,12*sizeof(D));c->dbg[16]=0;}
/* for checks */
void ctl_model(const D*in,D*M,D*h,D*com,D*L,D*Jc,D*sole,D*Js){static Model o;Raw s;memcpy(s.p,in+1,24);memcpy(s.v,in+4,24);memcpy(s.rpy,in+7,24);memcpy(s.gy,in+10,24);memcpy(s.q,in+13,96);memcpy(s.dq,in+25,96);model(&o,&s,31);memcpy(M,o.M,sizeof o.M);memcpy(h,o.h,sizeof o.h);memcpy(com,o.com,24);memcpy(com+3,o.vcom,24);D z[3]={0,0,0};angmom(&o,z,L);memcpy(Jc,o.Jc,sizeof o.Jc);memcpy(sole,o.sole,48);memcpy(sole+6,o.vs,48);memcpy(Js,o.Js,sizeof o.Js);}
