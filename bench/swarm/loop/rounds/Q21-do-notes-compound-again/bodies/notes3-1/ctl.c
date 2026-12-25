#include <math.h>
#include <string.h>
#include <stdlib.h>
#define DT 0.002
#define G 9.81
#define NV 18
#define NX 42
#define MAXC 96
/* ---- tunables ---- */
static const double VMAX=2.45, T0=0.28, WID=0.24, ZP=0.80, ACCV=1.25;
static const double PIV=0.03, COPF=0.105, COPB=0.08, COPL=0.045, KCOP=2.0;
static const double MU=0.6, BUMP=0.075, FULLM=81.0;
static const double TL[6]={90,140,180,180,110,80};
static const double CF=0.148, CB=-0.078, CW=0.053;
typedef struct {
  int init, mode, st; double tm, ts;      /* mode 0 = two feet, 1 = stepping; st = stance leg */
  double psi, r, V, w, T, b0[2], foff[2], h0;
  double p0[3], tgt[2], tv[2], yawf; int tgtinit;
  double slow; int nstep;
  /* imu */
  double iroll, ipitch, off[2], ring[24][2], base[2]; int nr, over, cnt;
  /* identification */
  double vprev[NV], tcmd[12], tw[14][2][2], tr[14][2], kf[2], mtr; int vok, tn; double lastest[2];
  double hold,elp,es[2];
  /* pace */
  double prog, goal[2], dgoal; int gok; double terr, tshove; double tot;
  double note[40];
} S;

static void cross(const double*a,const double*b,double*c){c[0]=a[1]*b[2]-a[2]*b[1];c[1]=a[2]*b[0]-a[0]*b[2];c[2]=a[0]*b[1]-a[1]*b[0];}
static double dot3(const double*a,const double*b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static double clip(double x,double a,double b){return x<a?a:x>b?b:x;}
static double wrap(double a){return atan2(sin(a),cos(a));}
static void mm(double A[3][3],double B[3][3],double C[3][3]){double D[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)D[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,D,sizeof D);}
static void mv(double A[3][3],const double*v,double*o){double t[3];for(int i=0;i<3;i++)t[i]=dot3(A[i],v);memcpy(o,t,24);}
static void rot(int ax,double a,double R[3][3]){double c=cos(a),s=sin(a);int i=ax,j=(ax+1)%3,k=(ax+2)%3;memset(R,0,72);R[i][i]=1;R[j][j]=c;R[k][k]=c;R[j][k]=-s;R[k][j]=s;}

typedef struct {
  double M[NV][NV], h[NV];          /* M a + h = tau + J'f  (h has gravity, coriolis, damping) */
  double com[3], vcom[3], Jcz[NV], acz, mt;
  double Rb[3][3], Rf[2][3][3], pa[2][3], va[2][3], wa[2][3];
  double Jp[2][3][NV], Jr[2][3][NV], ap[2][3], ar[2][3];
  struct {double m,c[3],v[3],Iw[3];} b[7];
} Dyn;
static const int AX[6]={2,0,1,1,1,0};

static void jacp(const double*pt,const double*pb,double pj[6][3],double aj[6][3],int n,int leg,double J[3][NV]){
  double r[3],c[3];memset(J,0,sizeof(double)*3*NV);
  for(int i=0;i<3;i++){J[i][i]=1;r[i]=pt[i]-pb[i];}
  J[0][4]=r[2];J[0][5]=-r[1];J[1][3]=-r[2];J[1][5]=r[0];J[2][3]=r[1];J[2][4]=-r[0];
  for(int j=0;j<n;j++){double d[3];for(int i=0;i<3;i++)d[i]=pt[i]-pj[j][i];cross(aj[j],d,c);for(int i=0;i<3;i++)J[i][6+6*leg+j]=c[i];}
}
static void addbody(Dyn*D,int k,double m,const double I[3],double R[3][3],const double*c,const double*v,const double*w,const double*a,const double*al,double Jp[3][NV],double Jr[3][NV]){
  double Iw[3][3];
  for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[i][j]=0;for(int q=0;q<3;q++)Iw[i][j]+=R[i][q]*I[q]*R[j][q];}
  double IJ[3][NV];
  for(int i=0;i<3;i++)for(int j=0;j<NV;j++)IJ[i][j]=Iw[i][0]*Jr[0][j]+Iw[i][1]*Jr[1][j]+Iw[i][2]*Jr[2][j];
  for(int i=0;i<NV;i++)for(int j=0;j<NV;j++){double s=0;for(int q=0;q<3;q++)s+=m*Jp[q][i]*Jp[q][j]+Jr[q][i]*IJ[q][j];D->M[i][j]+=s;}
  double f[3]={m*a[0],m*a[1],m*(a[2]+G)},n[3],Lw[3],x[3];
  mv(Iw,w,Lw);cross(w,Lw,x);mv(Iw,al,n);for(int i=0;i<3;i++)n[i]+=x[i];
  for(int i=0;i<NV;i++)for(int q=0;q<3;q++)D->h[i]+=Jp[q][i]*f[q]+Jr[q][i]*n[q];
  D->mt+=m;for(int i=0;i<3;i++){D->com[i]+=m*c[i];D->vcom[i]+=m*v[i];D->b[k].c[i]=c[i];D->b[k].v[i]=v[i];D->b[k].Iw[i]=Lw[i];}
  D->b[k].m=m;for(int i=0;i<NV;i++)D->Jcz[i]+=m*Jp[2][i];D->acz+=m*a[2];
}
static void kin(const double*w,const double*al,const double*r,const double*v0,const double*a0,double*v,double*a){
  double x[3],y[3],z[3];cross(w,r,x);cross(al,r,y);cross(w,x,z);for(int i=0;i<3;i++){v[i]=v0[i]+x[i];a[i]=a0[i]+y[i]+z[i];}}
/* s: x y z vx vy vz r p y gx gy gz q12 dq12 */
void dyn(const double*s,double mtr,Dyn*D){
  memset(D,0,sizeof*D);double A[3][3],B[3][3],R[3][3];
  rot(2,s[8],R);rot(1,s[7],A);rot(0,s[6],B);mm(R,A,R);mm(R,B,R);memcpy(D->Rb,R,72);
  double wb[3];mv(R,s+9,wb);const double*pb=s,*vb=s+3;double z3[3]={0,0,0};
  double pj[6][3],aj[6][3],Jp[3][NV],Jr[3][NV];
  {double l[3]={0,0,0.20},r[3],c[3],v[3],a[3];mv(R,l,r);for(int i=0;i<3;i++)c[i]=pb[i]+r[i];
   kin(wb,z3,r,vb,z3,v,a);jacp(c,pb,pj,aj,0,0,Jp);memset(Jr,0,sizeof Jr);for(int i=0;i<3;i++)Jr[i][3+i]=1;
   double k=mtr/31.0,I[3]={1.1*k,1.0*k,0.35*k};addbody(D,0,mtr,I,R,c,v,wb,a,z3,Jp,Jr);}
  for(int L=0;L<2;L++){
    double Rc[3][3];memcpy(Rc,R,72);double w[3],al[3]={0,0,0},p[3],v[3],a[3],l[3]={0,L?-0.105:0.105,-0.06},r[3];
    memcpy(w,wb,24);mv(R,l,r);for(int i=0;i<3;i++)p[i]=pb[i]+r[i];kin(wb,z3,r,vb,z3,v,a);
    memset(Jr,0,sizeof Jr);for(int i=0;i<3;i++)Jr[i][3+i]=1;
    for(int j=0;j<6;j++){
      double qd=s[24+6*L+j],ax[3],x[3];
      for(int i=0;i<3;i++){ax[i]=Rc[i][AX[j]];aj[j][i]=ax[i];pj[j][i]=p[i];}
      cross(w,ax,x);for(int i=0;i<3;i++){al[i]+=x[i]*qd;w[i]+=ax[i]*qd;Jr[i][6+6*L+j]=ax[i];}
      rot(AX[j],s[12+6*L+j],A);mm(Rc,A,Rc);
      double m,I[3],lc[3]={0,0,-0.2};
      if(j==2){m=4.5;I[0]=I[1]=0.065;I[2]=0.008;}else if(j==3){m=3;I[0]=I[1]=0.042;I[2]=0.004;}
      else if(j==5){m=1.2;I[0]=0.0016;I[1]=0.0055;I[2]=0.0065;lc[0]=0.035;lc[2]=-0.035;}else continue;
      double c[3],vc[3],ac[3];mv(Rc,lc,r);for(int i=0;i<3;i++)c[i]=p[i]+r[i];kin(w,al,r,v,a,vc,ac);
      jacp(c,pb,pj,aj,j+1,L,Jp);addbody(D,1+3*L+(j==2?0:j==3?1:2),m,I,Rc,c,vc,w,ac,al,Jp,Jr);
      if(j<5){double le[3]={0,0,-0.4},vn[3],an[3];mv(Rc,le,r);kin(w,al,r,v,a,vn,an);for(int i=0;i<3;i++){p[i]+=r[i];v[i]=vn[i];a[i]=an[i];}}
    }
    memcpy(D->Rf[L],Rc,72);memcpy(D->pa[L],p,24);memcpy(D->va[L],v,24);memcpy(D->wa[L],w,24);memcpy(D->ap[L],a,24);memcpy(D->ar[L],al,24);
    jacp(p,pb,pj,aj,6,L,D->Jp[L]);memcpy(D->Jr[L],Jr,sizeof Jr);
  }
  for(int i=0;i<12;i++){D->M[6+i][6+i]+=0.08;D->h[6+i]+=1.8*s[24+i];}
  for(int i=0;i<3;i++){D->com[i]/=D->mt;D->vcom[i]/=D->mt;}for(int i=0;i<NV;i++)D->Jcz[i]/=D->mt;D->acz/=D->mt;
}

/* ---- Goldfarb-Idnani:  min 1/2 x'Hx + g'x,  C x >= d ---- */
static int qp(int n,double H[NX][NX],double*g,int m,double C[MAXC][NX],double*d,double*x,int*act,int*nact){
  static __thread double L[NX][NX],J[NX][NX],R[NX][NX];
  for(int i=0;i<n;i++)for(int j=0;j<=i;j++){double s=H[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){L[i][i]=sqrt(s>1e-12?s:1e-12);}else L[i][j]=s/L[j][j];}
  /* J = L^-T : row i, col j */
  memset(J,0,sizeof J);
  for(int c=0;c<n;c++){ double y[NX];for(int i=c;i<n;i++){double s=(i==c);for(int k=c;k<i;k++)s-=L[i][k]*y[k];y[i]=s/L[i][i];J[c][i]=y[i];} }
  double y[NX];for(int j=0;j<n;j++){y[j]=0;for(int i=0;i<=j;i++)y[j]-=J[i][j]*g[i];}
  for(int i=0;i<n;i++){x[i]=0;for(int j=i;j<n;j++)x[i]+=J[i][j]*y[j];}
  int q=0,A[NX+1];double u[NX+1];char in[MAXC]={0},bad[MAXC]={0};int ret=0;
  for(int it=0;it<150;it++){
    int p=-1;double worst=-1e-6,sp=0;
    for(int i=0;i<m;i++){if(in[i]||bad[i])continue;double s=-d[i];for(int k=0;k<n;k++)s+=C[i][k]*x[k];if(s<worst){worst=s;p=i;sp=s;}}
    if(p<0){ret=it;break;}
    ret=-1;double up=0;
    for(int in2=0;in2<100;in2++){
      double dd[NX],z[NX],r[NX],zn=0;
      for(int j=0;j<n;j++){dd[j]=0;for(int i=0;i<n;i++)dd[j]+=J[i][j]*C[p][i];}
      for(int i=0;i<n;i++){z[i]=0;for(int j=q;j<n;j++)z[i]+=J[i][j]*dd[j];zn+=z[i]*C[p][i];}
      for(int i=q-1;i>=0;i--){double s=dd[i];for(int k=i+1;k<q;k++)s-=R[i][k]*r[k];r[i]=s/R[i][i];}
      double t1=1e300,t2=1e300;int l=-1;
      for(int j=0;j<q;j++)if(r[j]>1e-12&&u[j]/r[j]<t1){t1=u[j]/r[j];l=j;}
      if(zn>1e-11)t2=-sp/zn;
      double t=t1<t2?t1:t2;
      if(t>1e299){bad[p]=1;break;}
      if(t2<1e299){for(int i=0;i<n;i++)x[i]+=t*z[i];sp+=t*zn;}
      for(int j=0;j<q;j++)u[j]-=t*r[j];up+=t;
      if(t==t2){ /* add */
        for(int j=n-1;j>q;j--){double a=dd[j-1],b=dd[j],h=hypot(a,b);if(h<1e-300)continue;double c=a/h,s=b/h;dd[j-1]=h;dd[j]=0;
          for(int i=0;i<n;i++){double e=J[i][j-1],f=J[i][j];J[i][j-1]=c*e+s*f;J[i][j]=-s*e+c*f;}}
        for(int i=0;i<=q;i++)R[i][q]=dd[i];
        A[q]=p;u[q]=up;in[p]=1;q++;break;
      }
      /* drop l */
      in[A[l]]=0;for(int j=l;j<q-1;j++){A[j]=A[j+1];u[j]=u[j+1];for(int i=0;i<q;i++)R[i][j]=R[i][j+1];}
      q--;
      for(int j=l;j<q;j++){double a=R[j][j],b=R[j+1][j],h=hypot(a,b);if(h<1e-300)continue;double c=a/h,s=b/h;
        for(int k=j;k<q;k++){double e=R[j][k],f=R[j+1][k];R[j][k]=c*e+s*f;R[j+1][k]=-s*e+c*f;}
        for(int i=0;i<n;i++){double e=J[i][j],f=J[i][j+1];J[i][j]=c*e+s*f;J[i][j+1]=-s*e+c*f;}}
    }
  }
  *nact=q;for(int i=0;i<q;i++)act[i]=A[i];return ret;
}
static double H[NX][NX],gv[NX];
static void row(int n,const double*r,double b,double w){w*=w;for(int i=0;i<n;i++){if(r[i]==0)continue;double a=w*r[i];for(int j=0;j<=i;j++)H[i][j]+=a*r[j];gv[i]-=a*b;}}

static void b0loc(double V,double r,double T,double w,double lat,double*b){
  double E=exp(w*T),a=E-cos(r*T),c=sin(r*T),vx=V*T*cos(r*T/2),vy=V*T*sin(r*T/2);
  /* (E - R) b = v ; E-R = [[a, c],[-c, a]] */
  double det=a*a+c*c;b[0]=(a*vx-c*vy)/det;b[1]=(c*vx+a*vy)/det+lat*WID/(E+1);
}
static void sole(Dyn*D,int L,double fx,double fy,double*o){double l[3]={fx,fy,-0.06};mv(D->Rf[L],l,o);for(int i=0;i<3;i++)o[i]+=D->pa[L][i];}

void*cnew(void){S*c=calloc(1,sizeof(S));c->kf[0]=c->kf[1]=1;c->mtr=31;c->tshove=-1;return c;}
static void restart(S*c){c->mode=0;c->tm=0;c->init=1;c->vok=0;c->V=0;c->r=0;c->slow=0;c->nr=0;c->over=0;c->cnt=0;c->tn=0;c->nstep=0;c->foff[0]=c->foff[1]=0;c->elp=0;c->hold=0;}

/* in: s[36], cL cR, gx gy, ok, tsec */
void cstep(S*c,double*s,double*out,double*note){
  double tsec=s[41];
  memset(note,0,40*8);
  if(s[40]<0.5){memset(out,0,96);c->init=0;c->gok=0;return;}
  if(!c->init){restart(c);c->psi=s[8]-0;c->h0=s[2];c->iroll=s[6];c->ipitch=s[7];}
  /* ---- tilt offset ---- */
  {double ro=c->iroll,pi=c->ipitch;
   double rr=s[9]+tan(pi)*(s[10]*sin(ro)+s[11]*cos(ro)),pr=s[10]*cos(ro)-s[11]*sin(ro);
   c->iroll+=rr*DT;c->ipitch+=pr*DT;
   double d[2]={s[6]-c->iroll,s[7]-c->ipitch};
   memmove(c->ring[0],c->ring[1],23*16);c->ring[23][0]=d[0];c->ring[23][1]=d[1];if(c->nr<24)c->nr++;
   if(c->nr==24){double n8[2]={0,0},o8[2]={0,0};for(int i=0;i<8;i++)for(int k=0;k<2;k++){o8[k]+=c->ring[i][k]/8;n8[k]+=c->ring[16+i][k]/8;}
     if(!c->cnt){if(fabs(n8[0]-o8[0])>0.015||fabs(n8[1]-o8[1])>0.015){if(++c->over>=4){c->cnt=7;c->base[0]=o8[0];c->base[1]=o8[1];}}else c->over=0;}
     else if(--c->cnt==0){for(int k=0;k<2;k++)c->off[k]+=n8[k]-c->base[k];c->nr=0;c->over=0;}}
   /* during detection rely on gyro-integrated tilt */
   if(c->over||c->cnt){double b[2];for(int k=0;k<2;k++){if(c->cnt)b[k]=c->base[k];else{b[k]=0;for(int i=0;i<8;i++)b[k]+=c->ring[i][k]/8;}}
     s[6]=c->iroll+b[0]-c->off[0];s[7]=c->ipitch+b[1]-c->off[1];}
   else{s[6]-=c->off[0];s[7]-=c->off[1];
     /* keep integrator near the reading */
   }
  }
  Dyn D;dyn(s,c->mtr,&D);
  /* ---- actual joint torques of the standing knee ---- */
  double v[NV];memcpy(v,s+3,24);mv(D.Rb,s+9,v+3);memcpy(v+6,s+24,96);
  if(c->vok&&c->mode==1&&c->ts>0.02&&!s[36+!c->st]&&s[36+c->st]){
    int L=c->st,k=6+6*L+3;double go[2]={D.h[k-1],D.h[k+1]};double g6[6],gk=D.h[k],F[3],N[3],r[3],x[3];
    for(int i=0;i<6;i++){g6[i]=D.h[i];for(int j=0;j<NV;j++)g6[i]+=D.M[i][j]*(v[j]-c->vprev[j])/DT;}
    for(int j=0;j<NV;j++){double dv=(v[j]-c->vprev[j])/DT;gk+=D.M[k][j]*dv;go[0]+=D.M[k-1][j]*dv;go[1]+=D.M[k+1][j]*dv;}
    /* wrench at ankle: F, N(ankle) = N(base) - (pa-pb) x F */
    for(int i=0;i<3;i++){F[i]=g6[i];r[i]=D.pa[L][i]-s[i];}cross(r,F,x);for(int i=0;i<3;i++)N[i]=g6[3+i]-x[i];
    for(int i=0;i<3;i++){gk-=D.Jp[L][i][k]*F[i]+D.Jr[L][i][k]*N[i];for(int e=0;e<2;e++)go[e]-=D.Jp[L][i][k-1+2*e]*F[i]+D.Jr[L][i][k-1+2*e]*N[i];}
    int n=c->tn++%14;c->tw[n][0][0]=gk;c->tw[n][0][1]=c->tcmd[6*L+3];c->tr[n][0]=go[0]-c->tcmd[6*L+2];c->tr[n][1]=go[1]-c->tcmd[6*L+4];
    if(c->tn>=14){double a=0,b=0;for(int i=0;i<14;i++){a+=c->tw[i][0][0]/14;b+=c->tw[i][0][1]/14;}
      double r0=0,r1=0;for(int i=0;i<14;i++){r0+=c->tr[i][0]/14;r1+=c->tr[i][1]/14;}note[20]=a;note[21]=b;note[30]=r0;note[31]=r1;double om=fabs(r0)>fabs(r1)?fabs(r0):fabs(r1);
      if(fabs(b)>45&&s[12+6*L+3]>0.25&&(om<14||om<0.3*fabs(a-b))){double f=clip(a/b,0.3,1.15);c->lastest[L]=f;c->kf[L]+=0.03*(f-c->kf[L]);}}
  }else c->tn=0;
  memcpy(c->vprev,v,sizeof v);c->vok=1;
  double kuse[2];for(int L=0;L<2;L++){kuse[L]=c->kf[L];}
  {double mx=kuse[0]>kuse[1]?kuse[0]:kuse[1];int weak=(kuse[0]<0.72*mx)?0:(kuse[1]<0.72*mx)?1:-1;
   for(int L=0;L<2;L++)kuse[L]=(L==weak)?clip(kuse[L]/clip(mx,0.8,1.0),0.36,1):1.0;
   /* both look weak: the trunk is heavier */
   if(weak<0){double av=0.5*(kuse[0]+kuse[1]);(void)av;double a=0.5*(c->kf[0]+c->kf[1]);if(c->nstep>8)c->mtr=clip(c->mtr+DT*6.0*(0.97-a)*(fabs(0.97-a)>0.05),30,43);}
   c->note[0]=weak;}
  int weak=(int)c->note[0];

  /* ---- route ---- */
  double gx=s[38],gy=s[39],dist=hypot(gx-s[0],gy-s[1]);
  if(!c->gok||fabs(gx-c->goal[0])+fabs(gy-c->goal[1])>0.2){c->goal[0]=gx;c->goal[1]=gy;c->dgoal=dist;c->gok=1;}
  c->prog+=c->dgoal-dist;c->dgoal=dist;
  double err=wrap(atan2(gy-s[1],gx-s[0])-c->psi);if(dist<0.3)err=0;
  double dy=wrap(s[8]-c->psi);if(fabs(dy)>0.35)c->psi+=dy-copysign(0.35,dy);
  double vm=VMAX;
  if(weak>=0)vm=c->kf[weak]>0.46?2.45:2.36;
  if(tsec>10){double need=(FULLM-c->prog)/clip(40-tsec,0.5,40)/0.9*1.03;if(need<vm)vm=need>1.2?need:1.2;}
  if(c->slow>0){c->slow-=DT;vm*=0.84;}
  if(c->tshove>0&&weak<0){double ph=tsec-c->tshove;if((ph>6.9&&ph<8.4)||(ph>14.9&&ph<16.4))if(vm>2.05)vm=2.05;}
  double ae=fabs(err),vt=vm*clip(1.15-0.6*ae,0.45,1);if(ae>1.0)vt=0.45*vm*clip(1-(ae-1.0)/0.5,0.15,1);
  double rm=c->V<0.8?1.0:0.7;if(1.1/clip(c->V,0.5,9)<rm)rm=1.1/c->V;
  if(ae>0.6&&dist<6){ /* turning circle has to pass within 0.75 m */
    for(int k=0;k<12;k++){double rr=0.7<1.1/vt?0.7:1.1/vt,Rt=0.9*vt/rr;double lx=dist*cos(ae),ly=dist*sin(ae)-Rt;if(hypot(lx,ly)>Rt-0.7)break;vt*=0.9;if(vt<0.25)break;}}
  double rd=clip(2.5*err,-rm,rm);if(c->slow>0)rd*=0.7;
  if(c->mode==1&&fabs(c->elp)>0.10&&c->nstep>6)c->hold=0.5;
  if(c->hold>0){c->hold-=DT;rd=0;if(vt<0.84*vm)vt=0.84*vm;}
  if(c->mode==0){rd=0;vt=0;}
  c->r+=clip(rd-c->r,-1.4*DT,1.4*DT);c->psi=c->psi+c->r*DT;
  if(c->mode==1&&fabs(c->elp)>0.07)c->psi+=DT*clip(4.0*(c->elp-copysign(0.07,c->elp)),-1.6,1.6);
  c->V+=clip(vt-c->V,-2.0*DT,ACCV*DT);
  c->tm+=DT;

  /* ---- capture point ---- */
  double xi[2],piv[3];
  int st=c->st;
  double w0=sqrt(G/clip(D.com[2],0.5,1.0));
  if(c->mode==0){double a[3],b[3];sole(&D,0,PIV,0,a);sole(&D,1,PIV,0,b);for(int i=0;i<3;i++)piv[i]=0.5*(a[i]+b[i]);}
  else sole(&D,st,PIV,0,piv);
  double cz=D.com[2];
  {double Lm[3]={0,0,0};for(int k=0;k<7;k++){double r[3],x[3];for(int i=0;i<3;i++)r[i]=D.b[k].c[i]-(i<2?piv[i]:0);cross(r,D.b[k].v,x);for(int i=0;i<3;i++)Lm[i]+=D.b[k].m*x[i]+D.b[k].Iw[i];}
   xi[0]=D.com[0]+Lm[1]/(D.mt*cz)/w0;xi[1]=D.com[1]-Lm[0]/(D.mt*cz)/w0;}
  double cop[2],zref,cpsi=cos(c->psi),spsi=sin(c->psi),ef=0,el=0;
  double adsw[3]={0,0,0},alsw[3]={0,0,0};int sw=1-st;double tau=0;
  if(c->mode==0){
    /* first stance = right (1), swing left */
    double a=clip(c->tm/0.35,0,1);a=a*a*(3-2*a);
    double E=exp(w0*T0),pr[3];sole(&D,1,PIV,0,pr);
    double full[2]={pr[0]-spsi*WID/(E+1),pr[1]+cpsi*WID/(E+1)},rf[2];
    for(int i=0;i<2;i++){rf[i]=(1-a)*piv[i]+a*full[i];cop[i]=xi[i]+1.5*(xi[i]-rf[i]);}
    double z=clip(c->tm/0.5,0,1);zref=c->h0+(ZP-c->h0)*z*z*(3-2*z);
    ef=xi[0]-rf[0];el=xi[1]-rf[1];
    if((c->tm>0.5&&hypot(ef,el)<0.03)||c->tm>1.2){
      c->mode=1;c->st=st=1;sw=0;c->ts=0;c->T=T0;c->w=w0;c->tgtinit=0;memcpy(c->p0,D.pa[0],24);
      double b[2]={0,WID/(E+1)};c->b0[0]=cpsi*b[0]-spsi*b[1];c->b0[1]=spsi*b[0]+cpsi*b[1];
      sole(&D,1,PIV,0,piv);c->V=0.25;}
  }
  if(c->mode==1){
    c->ts+=DT;
    double near=hypot(D.pa[sw][0]-c->tgt[0],D.pa[sw][1]-c->tgt[1]);
    if(c->tgtinit&&((s[36+sw]&&(c->ts>0.93*c->T||(c->ts>0.6*c->T&&near<0.22)))||c->ts>c->T+0.15)){
      /* change legs */
      note[22]=c->ts;c->nstep++;
      st=c->st=sw;sw=1-st;c->ts=DT;c->T=st==weak?0.25:T0;c->w=w0;c->tgtinit=0;memcpy(c->p0,D.pa[sw],24);
      sole(&D,st,PIV,0,piv);
      double b[2];b0loc(c->V,c->r,T0,c->w,st==0?-1:1,b);
      c->b0[0]=cpsi*b[0]-spsi*b[1];c->b0[1]=spsi*b[0]+cpsi*b[1];
      double e0=xi[0]-piv[0]-c->b0[0],e1=xi[1]-piv[1]-c->b0[1],f=cpsi*e0+spsi*e1;
      if(c->nstep>2)c->foff[st]=clip(c->foff[st]+0.3*clip(f,-0.08,0.08),weak>=0?-0.22:-0.16,0.12);
      c->tn=0;
    }
    double w=c->w,ex=exp(w*c->ts);
    double e[2]={xi[0]-piv[0]-ex*c->b0[0],xi[1]-piv[1]-ex*c->b0[1]};
    ef=cpsi*e[0]+spsi*e[1];el=-spsi*e[0]+cpsi*e[1];
    if(hypot(ef,el)>(weak>=0?0.33:0.13)&&c->nstep>14)c->slow=1.0;
    double*Fx=D.Rf[st][0];double fy=atan2(D.Rf[st][1][0],Fx[0]),cf=cos(fy),sf=sin(fy);
    double elf[2]={cf*e[0]+sf*e[1],-sf*e[0]+cf*e[1]};
    double cfm=(st==weak)?0.055:COPF;
    double cl[2]={clip(KCOP*elf[0],-COPB,cfm),clip(KCOP*elf[1],-COPL,COPL)};
    cop[0]=piv[0]+cf*cl[0]-sf*cl[1];cop[1]=piv[1]+sf*cl[0]+cf*cl[1];
    /* touchdown prediction */
    double tx=0,ty=0,sfw=0,sl=0;
    for(int k=0;k<6;k++){
      double rem=c->T-c->ts;if(rem<0)rem=0;double pe[2]={elf[0],elf[1]},h=rem/16;
      for(int i=0;i<16;i++){pe[0]+=h*w*(pe[0]-clip(KCOP*pe[0],-COPB,cfm));pe[1]+=h*w*(pe[1]-clip(KCOP*pe[1],-COPL,COPL));}
      double X=exp(w*(c->ts+rem));
      double px=piv[0]+X*c->b0[0]+cf*pe[0]-sf*pe[1],py=piv[1]+X*c->b0[1]+sf*pe[0]+cf*pe[1];
      double pt=c->psi+c->r*rem,b[2];b0loc(c->V*(sw==weak||st==weak?(sw==weak?0.95:1.0):1.0),c->r,T0,w,sw==0?-1:1,b);b[0]-=c->foff[sw];
      double ct=cos(pt),sn=sin(pt);
      tx=px-(ct*b[0]-sn*b[1]);ty=py-(sn*b[0]+ct*b[1]);
      double dx=tx-piv[0],dyy=ty-piv[1];sfw=ct*dx+sn*dyy;sl=-sn*dx+ct*dyy;
      double sg=sw==0?1:-1;
      if((((sfw>0.66||sg*sl>0.37)&&c->T>0.86*T0))&&c->T-c->ts>0.03){c->T-=0.003;continue;}
      sfw=clip(sfw,-0.45,0.80);sl=sg*clip(sg*sl,sfw>0.40?0.13:0.16,0.62);
      tx=piv[0]+ct*sfw-sn*sl;ty=piv[1]+sn*sfw+ct*sl;
      c->yawf=pt+c->r*T0*0.5;break;
    }
    tx-=cos(c->yawf)*PIV;ty-=sin(c->yawf)*PIV;
    if(!c->tgtinit){c->tgt[0]=tx;c->tgt[1]=ty;c->tv[0]=c->tv[1]=0;c->tgtinit=1;}
    else{c->tgt[0]+=(tx-c->tgt[0])/8;c->tgt[1]+=(ty-c->tgt[1])/8;}
    /* swing foot path */
    double T=c->T;tau=c->ts/T;double u=tau>1?1:tau,W=M_PI/T;
    double sg=0.5*(1-cos(M_PI*u)),sd=u<1?0.5*W*sin(M_PI*u):0,sdd=u<1?0.5*W*W*cos(M_PI*u):0;
    double q2=sin(M_PI*u);q2*=q2;double q2d=u<1?W*sin(2*M_PI*u):0,q2dd=u<1?2*W*W*cos(2*M_PI*u):0;
    double lx=-spsi,ly=cpsi,sgn=sw==0?1:-1;
    double sep0=sgn*(lx*(c->p0[0]-D.pa[st][0])+ly*(c->p0[1]-D.pa[st][1])),sep1=sgn*(lx*(c->tgt[0]-D.pa[st][0])+ly*(c->tgt[1]-D.pa[st][1]));
    double bow=clip(0.215-0.5*(sep0+sep1),0,0.14)*sgn;
    double rp[3],rv[3],ra[3];
    for(int i=0;i<2;i++){double d=c->tgt[i]-c->p0[i],l=i?ly:lx;rp[i]=c->p0[i]+d*sg+bow*l*q2;rv[i]=d*sd+bow*l*q2d;ra[i]=d*sdd+bow*l*q2dd;}
    double z0=c->p0[2],z1=0.052;
    rp[2]=z0+(z1-z0)*sg+BUMP*q2;rv[2]=(z1-z0)*sd+BUMP*q2d;ra[2]=(z1-z0)*sdd+BUMP*q2dd;
    if(tau>1){rp[2]=z1-0.8*(c->ts-T);rv[2]=-0.8;ra[2]=0;}
        for(int i=0;i<3;i++)adsw[i]=ra[i]+(i<2?500:600)*(rp[i]-D.pa[sw][i])+(i<2?40:45)*(rv[i]-D.va[sw][i]);
    double cy=cos(c->yawf),sy=sin(c->yawf),Rd[3][3]={{cy,-sy,0},{sy,cy,0},{0,0,1}};
    double eo[3]={0,0,0};for(int k=0;k<3;k++){double a[3],b[3],x[3];for(int i=0;i<3;i++){a[i]=D.Rf[sw][i][k];b[i]=Rd[i][k];}cross(a,b,x);for(int i=0;i<3;i++)eo[i]+=0.5*x[i];}
    for(int i=0;i<3;i++)alsw[i]=500*eo[i]-40*D.wa[sw][i];
    zref=ZP+(weak<0?0:st==weak?0.055:0.025)-clip(0.5*(sfw-0.60),0,0.06);
    {double l[3]={0,st?-0.105:0.105,-0.06},o[3];mv(D.Rb,l,o);double dx=s[0]+o[0]+0.03*s[3]-D.pa[st][0],dyy=s[1]+o[1]+0.03*s[4]-D.pa[st][1];double q=0.775*0.775-dx*dx-dyy*dyy;double zm=D.pa[st][2]-o[2]+sqrt(q>0.09?q:0.09);note[14]=zm;if(zm<zref)zref=zm;}
    note[10]=sfw;note[11]=sl;note[12]=near;note[13]=c->foff[sw];
    note[15]=D.pa[sw][2]-0.06;c->elp=el;{double q0=e[0]-c->es[0],q1=e[1]-c->es[1];c->es[0]+=0.03*q0;c->es[1]+=0.03*q1;if(c->ts<0.03){c->es[0]=e[0];c->es[1]=e[1];}else if(tsec>10&&tsec<16.5&&c->tshove<0&&c->nstep>14&&hypot(q0,q1)>0.045&&c->ts<0.23)c->tshove=tsec;note[24]=c->tshove;note[23]=hypot(q0,q1);}note[16]=D.wa[st][2];
  }
  /* ---- whole-body solve ---- */
  int nc=c->mode==0?2:1,n=NV+12*nc;double Jt[NX];
  memset(H,0,sizeof H);memset(gv,0,sizeof gv);
  static double C[MAXC][NX],d[MAXC];memset(C,0,sizeof C);int m=0;
  double A[NV][NX];memset(A,0,sizeof A);  /* M a - J'f (f in 100 N) */
  const double FS=100;double cr[8][3];
  for(int i=0;i<NV;i++)for(int j=0;j<NV;j++)A[i][j]=D.M[i][j];
  for(int k=0;k<nc;k++){int L=c->mode==0?k:st;for(int q=0;q<4;q++){double*P=cr[4*k+q];sole(&D,L,q<2?CF:CB,q&1?CW:-CW,P);
    double rel[3];for(int i=0;i<3;i++)rel[i]=P[i]-D.pa[L][i];
    for(int j=0;j<NV;j++){double jr[3]={D.Jr[L][0][j],D.Jr[L][1][j],D.Jr[L][2][j]},x[3];cross(jr,rel,x);
      for(int i=0;i<3;i++)A[j][NV+12*k+3*q+i]=-(D.Jp[L][i][j]+x[i])*FS;}}}
  for(int i=0;i<6;i++){double sc=i<3?1/D.mt:1/8.0;for(int j=0;j<n;j++)Jt[j]=A[i][j]*sc;row(n,Jt,-D.h[i]*sc,1000);}
#define ZR memset(Jt,0,sizeof Jt)
  for(int k=0;k<nc;k++){int L=c->mode==0?k:st;for(int i=0;i<3;i++){
    ZR;memcpy(Jt,D.Jp[L][i],NV*8);row(n,Jt,-D.ap[L][i]-20*D.va[L][i],300);
    ZR;memcpy(Jt,D.Jr[L][i],NV*8);row(n,Jt,-D.ar[L][i]-20*D.wa[L][i],100);}}
  double vw=clip(6.8*(zref-s[2]),-0.8,0.30),azd=22*(vw-s[5]);if(c->mode==0)azd=clip(azd,-4,4);azd=clip(azd,-8,12);
  ZR;memcpy(Jt,D.Jcz,NV*8);row(n,Jt,azd-D.acz,c->mode==1&&st==weak?20:100);
  for(int i=0;i<2;i++){ZR;for(int q=0;q<4*nc;q++)Jt[NV+3*q+2]=(cr[q][i]-cop[i])*FS/(D.mt*cz);row(n,Jt,0,30);}
  {double cy=cos(s[8]),sy=sin(s[8]);double soft=c->slow>0?0.7:1;
   double ar=-160*soft*s[6]-24*s[9],ap=-160*soft*s[7]-24*s[10],ay=100*wrap(c->psi-s[8])+18*(c->r-v[5]);
   ZR;Jt[3]=1;row(n,Jt,cy*ar-sy*ap,20);ZR;Jt[4]=1;row(n,Jt,sy*ar+cy*ap,20);ZR;Jt[5]=1;row(n,Jt,ay,3);}
  if(c->mode==1){double wz=5+10*clip((tau-0.4)/0.4,0,1);
    for(int i=0;i<3;i++){ZR;memcpy(Jt,D.Jp[sw][i],NV*8);row(n,Jt,adsw[i]-D.ap[sw][i],i==2?wz:1);
      ZR;memcpy(Jt,D.Jr[sw][i],NV*8);row(n,Jt,alsw[i]-D.ar[sw][i],i==2?0.2:0.5);}}
  for(int i=0;i<n;i++)H[i][i]+=i<NV?1e-4:1e-2;
  double lim[12];
  for(int j=0;j<12;j++){lim[j]=TL[j%6]*0.995;if(j%6==3)lim[j]*=kuse[j/6];
    double sc=1/lim[j];for(int k=0;k<n;k++){C[m][k]=A[6+j][k]*sc;C[m+1][k]=-C[m][k];}d[m]=-1-D.h[6+j]*sc;d[m+1]=-1+D.h[6+j]*sc;m+=2;}
  int mforce=m;
  for(int q=0;q<4*nc;q++){int L=c->mode==0?q/4:st;double*Rr0=D.Rf[L][0],yy=atan2(D.Rf[L][1][0],Rr0[0]),cy=cos(yy),sy=sin(yy);int b=NV+3*q;
    C[m][b+2]=1;d[m++]=0;
    for(int k=0;k<4;k++){double a=k<2?1:-1;double ux=k&1?-sy:cy,uy=k&1?cy:sy;C[m][b]=a*ux;C[m][b+1]=a*uy;C[m][b+2]=MU;d[m++]=0;}}
  int mknee=m;
  for(int L=0;L<2;L++){int j=12+6*L+3;C[m][6+6*L+3]=0.02;d[m++]=0.02*clip(1500*(0.08-s[j])-50*s[j+12],-1e4,400);}
  double x[NX];int act[NX+2],na;
  int it=qp(n,H,gv,m,C,d,x,act,&na);
  int bits=0;for(int i=0;i<na;i++){if(act[i]<mforce)bits|=1<<(act[i]/2);else if(act[i]>=mknee)bits|=1<<(12+act[i]-mknee);}
  for(int j=0;j<12;j++){double t=D.h[6+j];for(int k=0;k<n;k++)t+=A[6+j][k]*x[k];double L=TL[j%6];double nom=t/L;
    if(j%6==3)nom/=kuse[j/6];out[j]=clip(nom,-1,1);if(!isfinite(out[j]))out[j]=0;c->tcmd[j]=out[j]*L;}
  /* log */
  note[0]=c->mode?st:2;note[1]=c->ts;note[2]=ef;note[3]=el;note[4]=c->V;note[5]=c->r;note[6]=err;note[7]=bits;note[8]=it;note[9]=c->prog;
  note[17]=c->kf[0];note[18]=c->kf[1];note[19]=c->mtr;note[25]=zref;note[26]=c->off[0];note[27]=c->off[1];note[28]=c->T;note[29]=c->nstep;
}
/* test hook */
void dyntest(const double*s,double*o){Dyn D;dyn(s,31,&D);int k=0;for(int i=0;i<NV;i++)for(int j=0;j<NV;j++)o[k++]=D.M[i][j];for(int i=0;i<NV;i++)o[k++]=D.h[i];
 for(int i=0;i<3;i++)o[k++]=D.com[i];for(int i=0;i<3;i++)o[k++]=D.vcom[i];o[k++]=D.acz;for(int L=0;L<2;L++)for(int i=0;i<3;i++){o[k++]=D.pa[L][i];o[k++]=D.va[L][i];o[k++]=D.ap[L][i];}
 for(int i=0;i<NV;i++)o[k++]=D.Jp[1][0][i];}
