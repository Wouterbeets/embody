#include <math.h>
#include <string.h>
#include <stdio.h>
typedef double D;
#define NV 18
#define MX 42
#define MC 120
#define F2(i,n) for(int i=0;i<(n);i++)
static D dot3(const D*a,const D*b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static D clip(D x,D a,D b){return x<a?a:x>b?b:x;}
static D wrap(D a){while(a>M_PI)a-=2*M_PI;while(a<-M_PI)a+=2*M_PI;return a;}
static void mm(const D*A,const D*B,D*C){D T[9];F2(i,3)F2(j,3)T[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,T,sizeof T);}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);if(ax==0){R[0]=1;R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}else if(ax==1){R[4]=1;R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[8]=1;R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
static void mv(const D*R,const D*v,D*o){D t[3];F2(i,3)t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];memcpy(o,t,24);}

/* ---- Goldfarb-Idnani: min .5x'Hx - g'x  s.t. C x >= d ---- */
static int ACT[MX+1];
static int gi(int n,int m,D H[MX][MX],const D*g,D C[MC][MX],const D*d,D*x,int*nact){
  static D L[MX][MX],J[MX][MX],R[MX][MX];
  F2(i,n){for(int j=0;j<=i;j++){D s=H[i][j];F2(k,j)s-=L[i][k]*L[j][k];if(i==j){if(s<=0)return -2;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}}
  /* J = L^-T */
  static D Li[MX][MX];
  F2(j,n){F2(i,n){if(i<j){Li[i][j]=0;continue;}D s=(i==j);for(int k=j;k<i;k++)s-=L[i][k]*Li[k][j];Li[i][j]=s/L[i][i];}}
  F2(i,n)F2(j,n)J[i][j]=Li[j][i];
  D y[MX];F2(i,n){y[i]=0;F2(k,i+1)y[i]+=Li[i][k]*g[k];}
  F2(i,n){x[i]=0;for(int k=i;k<n;k++)x[i]+=Li[k][i]*y[k];}
  int A[MX+1],q=0;D u[MX+2];char in[MC]={0};
  F2(it,150){
    int p=-1;D worst=-1e-7;
    F2(i,m)if(!in[i]){D s=-d[i];F2(k,n)s+=C[i][k]*x[k];if(s<worst){worst=s;p=i;}}
    if(p<0){*nact=q;F2(i,q)ACT[i]=A[i];return it;}
    D up=0;D sp=worst;
    for(int guard=0;guard<100;guard++){
      D dv[MX],z[MX],r[MX];
      F2(j,n){dv[j]=0;F2(k,n)dv[j]+=J[k][j]*C[p][k];}
      F2(i,n){z[i]=0;for(int j=q;j<n;j++)z[i]+=J[i][j]*dv[j];}
      for(int i=q-1;i>=0;i--){D s=dv[i];for(int k=i+1;k<q;k++)s-=R[i][k]*r[k];r[i]=s/R[i][i];}
      D t1=1e300;int l=-1;F2(j,q)if(r[j]>1e-12&&u[j]/r[j]<t1){t1=u[j]/r[j];l=j;}
      D zn=0;F2(k,n)zn+=z[k]*C[p][k];
      D zz=0,cc=0;for(int j=0;j<n;j++){cc+=dv[j]*dv[j];if(j>=q)zz+=dv[j]*dv[j];}
      D t2=zz>1e-11*cc?-sp/zn:1e300;
      D t=t1<t2?t1:t2;
      if(t>=1e299){*nact=q;return -1;}
      if(t2<1e299){F2(k,n)x[k]+=t*z[k];sp+=t*zn;}
      F2(j,q)u[j]-=t*r[j];
      up+=t;
      if(t==t2){ /* add */
        for(int j=n-1;j>q;j--){D a=dv[j-1],b=dv[j],h=hypot(a,b);if(h==0)continue;D c=a/h,s=b/h;dv[j-1]=h;dv[j]=0;
          F2(k,n){D v=J[k][j-1],w=J[k][j];J[k][j-1]=c*v+s*w;J[k][j]=-s*v+c*w;}}
        F2(i,q+1)R[i][q]=dv[i];
        A[q]=p;u[q]=up;in[p]=1;q++;break;
      }
      /* drop l */
      in[A[l]]=0;
      for(int j=l;j<q-1;j++){A[j]=A[j+1];u[j]=u[j+1];F2(i,j+2)R[i][j]=R[i][j+1];}
      q--;
      for(int j=l;j<q;j++){D a=R[j][j],b=R[j+1][j],h=hypot(a,b);if(h==0)continue;D c=a/h,s=b/h;
        for(int k=j;k<q;k++){D v=R[j][k],w=R[j+1][k];R[j][k]=c*v+s*w;R[j+1][k]=-s*v+c*w;}
        F2(k,n){D v=J[k][j],w=J[k][j+1];J[k][j]=c*v+s*w;J[k][j+1]=-s*v+c*w;}}
    }
  }
  *nact=q;return -3;
}

/* ---- model ---- */
static const D LIM[6]={90,140,180,180,110,80};
static const D QLO[6]={-25,-28,-75,-5,-45,-25},QHI[6]={25,28,55,115,45,25};
typedef struct{D m;D I[3];D R[9];D c[3];D Jv[3][NV],Jw[3][NV];D w[3],ab[3],alb[3],v[3];}Body;
static Body B[7];
static D Mm[NV][NV],hh[NV];
static D Af[2][3],Rf[2][9],Jfv[2][3][NV],Jfw[2][3][NV],Bfv[2][3],Bfw[2][3],Vf[2][3],Wf[2][3];
static D legd1[2][3],legd2[2][3];
static D P[64]; /* params */
static D com[3],vcom[3],mtot,trunk_m=31;
static void jac(const D*pt,const D*pel,int nj,int leg,D ax[6][3],D o[6][3],D Jv[3][NV],D Jw[3][NV]){
  memset(Jv,0,sizeof(D)*3*NV);memset(Jw,0,sizeof(D)*3*NV);
  F2(i,3){Jv[i][i]=1;Jw[i][3+i]=1;}
  D r[3]={pt[0]-pel[0],pt[1]-pel[1],pt[2]-pel[2]};
  Jv[0][4]=r[2];Jv[0][5]=-r[1];Jv[1][3]=-r[2];Jv[1][5]=r[0];Jv[2][3]=r[1];Jv[2][4]=-r[0];
  F2(k,nj){D d[3]={pt[0]-o[k][0],pt[1]-o[k][1],pt[2]-o[k][2]},c[3];cross(ax[k],d,c);F2(i,3){Jv[i][6+6*leg+k]=c[i];Jw[i][6+6*leg+k]=ax[k][i];}}
}
static void pacc(const D*w,const D*al,const D*a,const D*r,D*out){D t[3],u[3];cross(w,r,t);cross(w,t,t);cross(al,r,u);F2(i,3)out[i]=a[i]+t[i]+u[i];}
static void model(const D*pel,const D*R0,const D*v0,const D*w0,const D*q,const D*dq){
  D z3[3]={0,0,0};
  Body*b=&B[0];b->m=trunk_m;b->I[0]=1.1;b->I[1]=1.0;b->I[2]=.35;memcpy(b->R,R0,72);
  D l[3]={0,0,.20},r[3];mv(R0,l,r);F2(i,3)b->c[i]=pel[i]+r[i];
  jac(b->c,pel,0,0,0,0,b->Jv,b->Jw);memcpy(b->w,w0,24);memset(b->alb,0,24);pacc(w0,z3,z3,r,b->ab);
  F2(g,2){
    D ax[6][3],o[6][3],R[9],w[3],al[3]={0,0,0},a[3]={0,0,0},pos[3];
    memcpy(R,R0,72);memcpy(w,w0,24);
    D hip[3]={0,g?-.105:.105,-.06};mv(R0,hip,r);F2(i,3)pos[i]=pel[i]+r[i];pacc(w,al,a,r,a);
    static const int axs[6]={2,0,1,1,1,0};
    F2(k,6){
      F2(i,3){o[k][i]=pos[i];ax[k][i]=R[3*i+axs[k]];}
      D s[3],t[3];F2(i,3)s[i]=ax[k][i]*dq[6*g+k];
      cross(w,s,t);F2(i,3){al[i]+=t[i];w[i]+=s[i];}
      D T[9];rot(axs[k],q[6*g+k],T);mm(R,T,R);
      int bi=k==2?1+3*g:k==3?2+3*g:k==5?3+3*g:-1;
      if(bi>0){
        b=&B[bi];D lc[3]={0,0,-.2};b->m=k==2?4.5:3;D iu=k==2?.065:.042;b->I[0]=b->I[1]=iu;b->I[2]=.006;
        if(k==5){b->m=1.2;lc[0]=.035;lc[2]=-.035;b->I[0]=.0017;b->I[1]=.0056;b->I[2]=.0065;}
        memcpy(b->R,R,72);mv(R,lc,r);F2(i,3)b->c[i]=pos[i]+r[i];
        pacc(w,al,a,r,b->ab);memcpy(b->alb,al,24);memcpy(b->w,w,24);
        jac(b->c,pel,k+1,g,ax,o,b->Jv,b->Jw);
      }
      if(k==2||k==3){D lk[3]={0,0,-.4};mv(R,lk,r);memcpy(k==2?legd1[g]:legd2[g],r,24);pacc(w,al,a,r,a);F2(i,3)pos[i]+=r[i];}
    }
    memcpy(Af[g],pos,24);memcpy(Rf[g],R,72);memcpy(Bfv[g],a,24);memcpy(Bfw[g],al,24);
    jac(pos,pel,6,g,ax,o,Jfv[g],Jfw[g]);
  }
  D qd[NV];F2(i,3){qd[i]=v0[i];qd[3+i]=w0[i];}F2(i,12)qd[6+i]=dq[i];
  memset(Mm,0,sizeof Mm);memset(hh,0,sizeof hh);mtot=0;F2(i,3)com[i]=vcom[i]=0;
  F2(n,7){b=&B[n];mtot+=b->m;
    D Iw[9];F2(i,3)F2(j,3){Iw[3*i+j]=0;F2(k,3)Iw[3*i+j]+=b->R[3*i+k]*b->I[k]*b->R[3*j+k];}
    D IJ[3][NV];F2(i,3)F2(j,NV)IJ[i][j]=Iw[3*i]*b->Jw[0][j]+Iw[3*i+1]*b->Jw[1][j]+Iw[3*i+2]*b->Jw[2][j];
    F2(i,NV)F2(j,NV)F2(k,3)Mm[i][j]+=b->m*b->Jv[k][i]*b->Jv[k][j]+b->Jw[k][i]*IJ[k][j];
    D f[3],t[3],u[3];F2(i,3)f[i]=b->m*b->ab[i];f[2]+=b->m*9.81;
    mv(Iw,b->w,t);cross(b->w,t,t);mv(Iw,b->alb,u);
    F2(i,NV)F2(k,3)hh[i]+=b->Jv[k][i]*f[k]+b->Jw[k][i]*(t[k]+u[k]);
    F2(i,3){b->v[i]=0;F2(j,NV)b->v[i]+=b->Jv[i][j]*qd[j];com[i]+=b->m*b->c[i];vcom[i]+=b->m*b->v[i];}
  }
  F2(i,3){com[i]/=mtot;vcom[i]/=mtot;}
  F2(i,12){Mm[6+i][6+i]+=.08;hh[6+i]+=1.8*dq[i];}
  F2(g,2)F2(i,3){Vf[g][i]=Wf[g][i]=0;F2(j,NV){Vf[g][i]+=Jfv[g][i][j]*qd[j];Wf[g][i]+=Jfw[g][i][j]*qd[j];}}
}
static void angmom(const D*p,D*L){L[0]=L[1]=L[2]=0;F2(n,7){Body*b=&B[n];D r[3],t[3],u[3];F2(i,3){r[i]=b->c[i]-p[i];u[i]=b->m*b->v[i];}cross(r,u,t);F2(i,3)L[i]+=t[i];
  D wl[3];F2(i,3)wl[i]=(b->R[i]*b->w[0]+b->R[3+i]*b->w[1]+b->R[6+i]*b->w[2])*b->I[i];mv(b->R,wl,t);F2(i,3)L[i]+=t[i];}}

/* ---- QP assembly ---- */
static D H[MX][MX],G[MX],Cn[MC][MX],dn[MC];static int nx,nc;
static void row(const D*a,D b,D w){D w2=w*w;F2(i,nx)if(a[i]!=0){D t=w2*a[i];G[i]+=t*b;for(int j=0;j<=i;j++)H[i][j]+=t*a[j];}}

/* ---- controller state ---- */
static struct{int mode;/*0 shift,1 walk,2 down*/ D t,T,psi,psin,r,V,Vfrom;int st;D p0[3],tgt[2];int tgt_ok;D offl[2];D off;D zref;D kn[2];D prog;D gl[2];D gd;int havegoal;
  D vz[16],ae[16];int hn;D dist;D bow;D z0off;int steps;D ex,ey;D shovet;D exmax,yawst;D Te,lastT,lastex,lastey;D x0;D since;D weak;int psi_ok;D pushT;D acc;D nsat;D psw0;D vzc;} S;
static D FS=100;static D DB[12];
enum{P_V,P_T,P_W,P_H,P_ZH,P_ACC,P_TOE,P_HEEL,P_KC,P_MU,P_MZ,P_WSW,P_WYAW,P_OFFMAX,P_VW,P_SHV,P_RMAX,P_ALAT,P_KZ,P_BOW,P_PACE,P_LEARN,P_WCOP,P_KP,P_KD,P_ZEND,P_LMAX,P_KEEP,P_WFP,P_PB,P_WLAT,P_LATS,P_YK,P_AZL,P_PRE,P_PIN,P_EYT,P_YST,P_DSL,P_BND,P_YA};
void setp(const D*p,int n){F2(i,n)P[i]=p[i];}
void init(void){memset(&S,0,sizeof S);S.kn[0]=S.kn[1]=1;S.zref=.905;S.Te=.9*P[P_T];S.shovet=-1;S.pushT=-1;trunk_m=31;}
static void restart(void){S.mode=0;S.t=0;S.V=0;S.r=0;S.zref=.9;S.hn=0;S.psi_ok=0;S.tgt_ok=0;S.steps=0;S.dist=0;S.off=.0;S.offl[0]=S.offl[1]=0;}
static void xi0(D V,D r,D T,D w,int st,D W,D*o){D E=exp(w*T);D a=E-cos(r*T),b=-sin(r*T),d=a*a+b*b;o[0]=V*T*a/d;o[1]=-V*T*b/d+(st?1:-1)*W/(E+1);}
/* st: standing leg 0 left,1 right. other leg direction: left stands -> right(-) */

int step(const D*s,D*cmd,D*nt){
  /* s: t x y z vx vy vz r p y wx wy wz q12 dq12 cl cr gx gy ok */
  D dt=.002,now=s[0]*dt;const D*q=s+13,*dq=s+25;D cl[2]={s[37],s[38]};D goal[2]={s[39],s[40]};
  if(s[41]<.5){restart();S.mode=2;F2(i,12)cmd[i]=0;return 0;}
  if(S.mode==2||!S.psi_ok){restart();S.psi=s[9];S.psi_ok=1;}
  D R[9],A[9];rot(2,s[9],R);rot(1,s[8],A);mm(R,A,R);rot(0,s[7],A);mm(R,A,R);
  D w0[3];mv(R,s+10,w0);
  model(s+1,R,s+4,w0,q,dq);
  /* route */
  D dx=goal[0]-s[1],dy=goal[1]-s[2],gd=hypot(dx,dy);
  if(!S.havegoal){S.havegoal=1;S.gl[0]=goal[0];S.gl[1]=goal[1];S.gd=gd;}
  if(hypot(goal[0]-S.gl[0],goal[1]-S.gl[1])>.3){S.gl[0]=goal[0];S.gl[1]=goal[1];S.gd=gd;}
  S.prog+=S.gd-gd;S.gd=gd;
  D be=wrap(atan2(dy,dx)-S.psi);
  int wl=S.kn[0]<.72?0:S.kn[1]<.72?1:-1;if(wl==0&&S.kn[1]<S.kn[0])wl=1;
  D Vg=wl>=0?P[P_VW]:P[P_V];
  D need=(P[P_PACE]-S.prog)/fmax(40-now,.5)/.9;if(now>10)Vg=fmin(Vg,fmax(need,1.0));
  if(S.shovet>0){D ph=fmod(now-S.shovet,8.0);if(now-S.shovet>1&&(ph>7.0||ph<.9))Vg=fmin(Vg,P[P_SHV]);}
  D vf=clip(1.15-.6*fabs(be),.45,1);Vg*=vf*(1-.2*clip(fabs(S.r)/.6,0,1));
  D rm=fmin(P[P_RMAX],P[P_ALAT]/fmax(S.V*.9,.3));
  if(fabs(be)>.6){D den=2*gd*fabs(sin(be))-1.5;if(fabs(be)>1.57)den=2*gd-1.5;if(den>0){D Rr=(gd*gd-.5625)/den;Vg=fmin(Vg,fmax(.45,fmax(Rr,0)*P[P_RMAX]));}}
  if(S.dist>0){S.dist-=dt;Vg*=P[P_DSL];rm*=.6;}
  D rd=clip(2.5*be,-rm,rm);if(S.mode==0)rd=0;S.r+=clip(rd-S.r,-2*dt,2*dt);
  S.psi+=S.r*dt;D ye=wrap(s[9]-S.psi);if(fabs(ye)>.6)S.psi+=ye-(ye>0?.6:-.6);S.psi=wrap(S.psi);

  /* capture point */
  int st=S.st,sw=1-st;D h=com[2];D w=sqrt(9.81/clip(h,.6,1.0));
  D xi[2],cop[2],pv[2],e[2]={0,0};D toe=wl==st?.055:P[P_TOE];D heel=wl>=0?.07:P[P_HEEL];
  D W=P[P_W]-2*P[P_PIN];
  int dbl=S.mode==0;
  if(dbl){
    if(S.t==0){S.st=st=0;sw=1;}
    D mid[3]={(Af[0][0]+Af[1][0])/2,(Af[0][1]+Af[1][1])/2,0},L[3];angmom(mid,L);
    xi[0]=com[0]+L[1]/(mtot*h)/w;xi[1]=com[1]-L[0]/(mtot*h)/w;
    D c=cos(S.psi),sn=sin(S.psi);
    D k=clip((S.t-.15)/.35,0,1);
    D f=.03,l=-.075; /* near left foot */
    D fx=k*f+(1-k)*.02;
    D bx=k*Af[0][0]+(1-k)*mid[0],by=k*Af[0][1]+(1-k)*mid[1];
    D tx=bx+c*fx-sn*l*k,ty=by+sn*fx+c*l*k;
    cop[0]=xi[0]+1.5*(xi[0]-tx);cop[1]=xi[1]+1.5*(xi[1]-ty);
    pv[0]=mid[0];pv[1]=mid[1];
    /* clamp cop inside feet: in frame */
    D ux=cop[0]-mid[0],uy=cop[1]-mid[1];D a=c*ux+sn*uy,b=-sn*ux+c*uy;a=clip(a,-.05,.12);D hw=fabs(-sn*(Af[0][0]-mid[0])+c*(Af[0][1]-mid[1]))+.03;b=clip(b,-hw,hw);
    cop[0]=mid[0]+c*a-sn*b;cop[1]=mid[1]+sn*a+c*b;
    S.zref+=clip(P[P_H]-S.zref,-.25*dt,.25*dt);
    D ey=-sn*(xi[0]-tx)+c*(xi[1]-ty);
    if((S.t>.55&&fabs(ey)<.02)||S.t>1.1){S.mode=1;S.t=0;S.T=P[P_T];S.psin=S.psi;memcpy(S.p0,Af[sw],24);S.tgt_ok=0;S.V=.3;S.bow=0;dbl=0;S.psw0=atan2(Rf[sw][3],Rf[sw][0]);}
  }
  D tz=0;
  if(!dbl){
    /* leg change */
    D sph=S.t/S.T;
    D td=S.tgt_ok?hypot(Af[sw][0]-S.tgt[0],Af[sw][1]-S.tgt[1]):9;
    if((cl[sw]>.5&&(sph>.93||(sph>.6&&td<.22)))||S.t>S.T+.15){
      S.lastT=S.t;if(S.steps>1&&S.t<S.T+.03)S.Te+=.2*(clip(S.t/S.T*P[P_T],.8*P[P_T],P[P_T])-S.Te);S.lastex=S.ex;S.lastey=S.ey;
      S.st=sw;st=S.st;sw=1-st;S.t=0;S.T=P[P_T]*(wl==st?.93:1);S.psin=S.psi;memcpy(S.p0,Af[sw],24);S.tgt_ok=0;S.bow=0;S.steps++;
      S.psw0=atan2(Rf[sw][3],Rf[sw][0]);S.yawst=atan2(Rf[st][3],Rf[st][0]);S.hn=0;
      { D hi=fmax(S.kn[0],S.kn[1]),lo=fmin(S.kn[0],S.kn[1]);if(hi<.96&&hi-lo<.12&&S.steps>4)trunk_m=fmin(trunk_m+(1-hi)*18,43);else if(hi>1.03)trunk_m=fmax(trunk_m-.5,31);}
      toe=wl==st?.055:P[P_TOE];
    }
    /* speed */
    if(Vg>S.V)S.V=fmin(Vg,S.V+P[P_ACC]*dt);else S.V=fmax(Vg,S.V-2*dt);
    D c=cos(S.psin),sn=sin(S.psin);
    D fy=atan2(Rf[st][3],Rf[st][0]),fc=cos(fy),fs=sin(fy);
    D pin=(st?1:-1)*P[P_PIN];pv[0]=Af[st][0]+.03*fc-pin*fs;pv[1]=Af[st][1]+.03*fs+pin*fc;
    D pp[3]={pv[0],pv[1],0},L[3];angmom(pp,L);
    xi[0]=com[0]+L[1]/(mtot*h)/w;xi[1]=com[1]-L[0]/(mtot*h)/w;
    D x0[2];D wt=(wl==st?.93:1),wt2=(wl==sw?.93:1);xi0(S.V,S.r,S.Te*wt,w,st,W,x0);
    D g=exp(w*S.t);
    D ux=xi[0]-pv[0],uy=xi[1]-pv[1];D X[2]={c*ux+sn*uy,-sn*ux+c*uy};
    F2(i,2)e[i]=X[i]-x0[i]*g;
    if(S.t<dt/2){ /* learn */
      if(wl<0){if(S.steps>2)S.off=clip(S.off+P[P_LEARN]*clip(e[0],-.1,.1),-.03,P[P_OFFMAX]);S.offl[0]=S.offl[1]=clip(S.off,-.03,.03);}
      else{if(S.steps>2)S.offl[st]=clip(S.offl[st]+P[P_LEARN]*clip(e[0],-.1,.1),-.12,.06);S.off=S.offl[sw];}
    }
    if(S.steps>1){D ec=e[0]<-P[P_BND]?e[0]+P[P_BND]:e[0]>.05?e[0]-.05:0;
      if(ec!=0){D sh=S.Te/(exp(w*S.Te)-1)*g;S.V=clip(S.V+clip(ec/sh,-.6,.6)*10*dt,.3,P[P_V]+.4);}}
    if(S.steps>3&&(fabs(e[1])>P[P_EYT]||fabs(wrap(fy-S.yawst))>P[P_YST]))S.dist=fmax(S.dist,.8);
    S.ex=e[0];S.ey=e[1];
    if(S.steps>4&&hypot(e[0],e[1])>P[P_KEEP]){S.dist=1.0;
      if(now>9.5&&S.shovet<0&&hypot(e[0],e[1])>.13)S.shovet=now;}
    /* cop (heading frame), limits */
    D cx=clip(2*e[0],-heel,toe),cy=clip(2*e[1],-.035,.035);
    {D a=c*cx-sn*cy,b=sn*cx+c*cy;D fa=clip(fc*a+fs*b,-heel,toe),fb=clip(-fs*a+fc*b,-.035,.035);cop[0]=pv[0]+fc*fa-fs*fb;cop[1]=pv[1]+fs*fa+fc*fb;}
    /* predict */
    D ln=0,la=0,q2[2],rem;
    F2(pass,2){
      rem=fmax(S.T*S.Te/P[P_T]-S.t,0);D ee[2]={e[0],e[1]};D ds=rem/12;
      F2(k,12){ee[0]+=ds*w*(ee[0]-clip(2*ee[0],-heel,toe));ee[1]+=ds*w*(ee[1]-clip(2*ee[1],-.035,.035));}
      D gT=exp(w*(S.t+rem));D XT[2]={x0[0]*gT+ee[0],x0[1]*gT+ee[1]};
      D n0[2];xi0(S.V,S.r,S.Te*wt2,w,sw,W,n0);
      D th=wrap(S.psi+S.r*rem-S.psin),ct=cos(th),sT=sin(th);
      n0[0]-=S.off;D pn=(sw?1:-1)*P[P_PIN];
      q2[0]=XT[0]-(ct*n0[0]-sT*n0[1])-.03*ct+pn*sT;q2[1]=XT[1]-(sT*n0[0]+ct*n0[1])-.03*sT-pn*ct; /* ankle rel pivot */
      ln=q2[0]+.03;la=q2[1]*(st?1:-1)+P[P_PIN];
      D need1=fmax(fmax(ln,-ln)/.66,la/.32);D Tw=P[P_T]*(wl==st?.93:1);
      D Td=need1>1?fmax(.8*Tw,Tw/need1):Tw;
      if(pass==0)S.T+=clip(Td-S.T,-.002,.002); if(S.T<S.t+.002&&sph<1)S.T=S.t+.002;
    }
    q2[0]=clip(q2[0],-.75,P[P_LMAX]);la=clip(la,.13,.48);q2[1]=(la-P[P_PIN])*(st?1:-1);
    D tw[2]={pv[0]+c*q2[0]-sn*q2[1],pv[1]+sn*q2[0]+c*q2[1]};
    if(!S.tgt_ok){S.tgt[0]=tw[0];S.tgt[1]=tw[1];S.tgt_ok=1;}
    else F2(i,2)S.tgt[i]+=(tw[i]-S.tgt[i])/8;
    tz=P[P_H]+(wl>=0?.03:0)-clip((ln-.64)*.6,0,.045);
    S.zref+=clip(tz-S.zref,-.35*dt,.3*dt);
  }
  /* ---- QP ---- */
  int nf=dbl?8:4;nx=18+3*nf;memset(H,0,sizeof H);memset(G,0,sizeof G);nc=0;
  int feet[2]={dbl?0:st,1};int nfe=dbl?2:1;
  static D Jt[NV][24];memset(Jt,0,sizeof Jt);D cr[8][3];
  F2(k,nf){int f=feet[k/4];D lc[3]={(k&1)?.15:-.08,(k&2)?.055:-.055,-.06},rr[3];mv(Rf[f],lc,rr);
    F2(i,3)cr[k][i]=Af[f][i]+rr[i];
    /* Jc = Jfv - [rr]x Jfw */
    F2(j,NV){D wj[3]={Jfw[f][0][j],Jfw[f][1][j],Jfw[f][2][j]},t[3];cross(wj,rr,t);F2(i,3)Jt[j][3*k+i]=(Jfv[f][i][j]+t[i])*FS;}}
  D a[MX];
#define Z memset(a,0,sizeof a)
  F2(i,6){Z;F2(j,NV)a[j]=Mm[i][j]/mtot;F2(k,3*nf)a[18+k]=-Jt[i][k]/mtot;row(a,-hh[i]/mtot,1000);}
  F2(fi,nfe){int f=feet[fi];F2(i,3){Z;F2(j,NV)a[j]=Jfv[f][i][j];row(a,-Bfv[f][i]-20*Vf[f][i],300);
    Z;F2(j,NV)a[j]=Jfw[f][i][j];D ff=0;if(i<2){D er=i==0?-Rf[f][5]:Rf[f][2];ff=-100*er*0; /* flat keep off */ }
    row(a,-Bfw[f][i]-20*Wf[f][i]+ff,100);}}
  /* com z */
  D ez=S.zref-s[3];D vzd=clip(P[P_KZ]*ez,-.4,.3);D azd=clip(22*(vzd-vcom[2]),P[P_AZL],9);
  {Z;D b=0;F2(n,7){F2(j,NV)a[j]+=B[n].m*B[n].Jv[2][j]/mtot;b+=B[n].m*B[n].ab[2]/mtot;}row(a,azd-b,100);}
  /* cop */
  {Z;F2(k,nf){D rx=cr[k][0]-cop[0],ry=cr[k][1]-cop[1],rz=cr[k][2];a[18+3*k]=rz*FS;a[18+3*k+2]=-rx*FS;}F2(i,nx)a[i]/=mtot*h;row(a,0,P[P_WCOP]);
   Z;F2(k,nf){D ry=cr[k][1]-cop[1],rz=cr[k][2];a[18+3*k+1]=-rz*FS;a[18+3*k+2]=ry*FS;}F2(i,nx)a[i]/=mtot*h;row(a,0,P[P_WCOP]);}
  /* trunk */
  D yr=0,yrd=0,yrdd=0;
  if(!dbl){D Tn=.89*S.T,sy=S.t/Tn,A=P[P_YA]*clip((S.V-.4)/1.5,0,1.15)*(st?1:-1);if(sy>1)yr=A;else{yr=-A*cos(M_PI*sy);yrd=A*M_PI/Tn*sin(M_PI*sy);yrdd=A*M_PI*M_PI/(Tn*Tn)*cos(M_PI*sy);}}
  {D cp=cos(S.psi+yr),sp=sin(S.psi+yr);D Rd[9]={cp,-sp,0,sp,cp,0,0,0,1},er[3]={0,0,0};
   F2(k,3){D u[3]={R[k],R[3+k],R[6+k]},v[3]={Rd[k],Rd[3+k],Rd[6+k]},t[3];cross(u,v,t);F2(i,3)er[i]+=.5*t[i];}
   D ks=S.dist>0?.6:1;
   F2(i,3){Z;a[3+i]=1;D b=i<2?ks*160*er[i]-24*sqrt(ks)*w0[i]:yrdd+P[P_YK]*er[i]-1.8*sqrt(P[P_YK])*(w0[2]-S.r-yrd);row(a,b,i<2?20:P[P_WYAW]);}}
  /* swing */
  D sph=0;
  if(!dbl){
    D T=S.T;sph=clip(S.t/T,0,1);D rem=fmax(T-S.t,0);
    D c=cos(S.psin),sn=sin(S.psin);D out[2]={-sn*(st?1:-1),c*(st?1:-1)};
    /* bow */
    D u0=out[0]*(S.p0[0]-Af[st][0])+out[1]*(S.p0[1]-Af[st][1]),u1=out[0]*(S.tgt[0]-Af[st][0])+out[1]*(S.tgt[1]-Af[st][1]);
    D bw=clip(P[P_BOW]-.5*(u0+u1),0,.14);if(S.t<dt/2)S.bow=bw;else S.bow+=(bw-S.bow)/10;
    D cs=cos(M_PI*sph),ss=sin(M_PI*sph),pt=M_PI/T;int on=sph<1;
    D f=.5*(1-cs),fd=on?.5*pt*ss:0,fdd=on?.5*pt*pt*cs:0;
    D b2=ss*ss,bd=on?pt*2*ss*cs:0,bdd=on?2*pt*pt*(cs*cs-ss*ss):0;
    D as[3];
    /* forward: constant acceleration then deceleration; lateral: starts late */
    D g1=sph<.5?2*sph*sph:1-2*(1-sph)*(1-sph),g1d=on?(sph<.5?4*sph:4*(1-sph))/T:0,g1dd=on?(sph<.5?4:-4)/(T*T):0;
    D sl=clip((sph-P[P_LATS])/(1-P[P_LATS]),0,1),Tl=T*(1-P[P_LATS]);
    D g2=.5*(1-cos(M_PI*sl)),g2d=(sl>0&&sl<1)?.5*M_PI/Tl*sin(M_PI*sl):0,g2dd=(sl>0&&sl<1)?.5*M_PI*M_PI/(Tl*Tl)*cos(M_PI*sl):0;
    D dw0=S.tgt[0]-S.p0[0],dw1=S.tgt[1]-S.p0[1],df=c*dw0+sn*dw1,dl=-sn*dw0+c*dw1;
    F2(i,2){D uf=i?sn:c,ul=i?c:-sn;D pd=S.p0[i]+uf*df*g1+ul*dl*g2+out[i]*S.bow*b2,vd=uf*df*g1d+ul*dl*g2d+out[i]*S.bow*bd,ad=uf*df*g1dd+ul*dl*g2dd+out[i]*S.bow*bdd;
      DB[10+i]=pd-Af[sw][i];
      as[i]=ad+P[P_KP]*(pd-Af[sw][i])+P[P_KD]*(vd-Vf[sw][i]);}
    D zs=S.p0[2],ze=.06+P[P_ZEND];D zd=zs+(ze-zs)*f+P[P_ZH]*b2,vd=(ze-zs)*fd+P[P_ZH]*bd,ad=(ze-zs)*fdd+P[P_ZH]*bdd;
    if(!on){zd=ze-.8*(S.t-T);vd=-.8;ad=0;}
    as[2]=clip(ad+600*(zd-Af[sw][2])+45*(vd-Vf[sw][2]),-150,150);
    F2(i,2)as[i]=clip(as[i],-150,150);
    {D ex_=DB[10],ey_=DB[11];DB[0]=c*ex_+sn*ey_;DB[1]=-sn*ex_+c*ey_;DB[2]=zd-Af[sw][2];DB[3]=c*as[0]+sn*as[1];DB[7]=c*(Af[sw][0]-Af[st][0])+sn*(Af[sw][1]-Af[st][1]);DB[8]=-sn*(Af[sw][0]-Af[st][0])+c*(Af[sw][1]-Af[st][1]);DB[9]=asin(-Rf[sw][6]);}
    {Z;F2(j,NV)a[j]=Jfv[sw][2][j];row(a,as[2]-Bfv[sw][2],sph<.5?5:15);
     D bx=as[0]-Bfv[sw][0],by=as[1]-Bfv[sw][1];
     Z;F2(j,NV)a[j]=c*Jfv[sw][0][j]+sn*Jfv[sw][1][j];row(a,c*bx+sn*by,P[P_WSW]);
     Z;F2(j,NV)a[j]=-sn*Jfv[sw][0][j]+c*Jfv[sw][1][j];row(a,-sn*bx+c*by,P[P_WLAT]);}
    D yt=S.psi+S.r*rem+(st?P[P_PRE]:-P[P_PRE]);yt=S.psw0+wrap(yt-S.psw0)*clip(f*1.1,0,1);
    D cp=cos(yt),sp=sin(yt);D Rd[9]={cp,-sp,0,sp,cp,0,0,0,1},er[3]={0,0,0};
    F2(k,3){D u[3]={Rf[sw][k],Rf[sw][3+k],Rf[sw][6+k]},v[3]={Rd[k],Rd[3+k],Rd[6+k]},t[3];cross(u,v,t);F2(i,3)er[i]+=.5*t[i];}
    F2(i,3){Z;F2(j,NV)a[j]=Jfw[sw][i][j];row(a,clip(500*er[i]-40*Wf[sw][i],-400,400)-Bfw[sw][i],i==2?.15:(sph<.45?P[P_PB]:P[P_WFP]));}
  }
  F2(i,NV)H[i][i]+=4e-4;for(int i=18;i<nx;i++)H[i][i]+=1e-2;
  F2(i,nx)for(int j=i+1;j<nx;j++)H[i][j]=H[j][i];
  /* constraints */
  memset(Cn,0,sizeof Cn);
  F2(k,nf){D mu=P[P_MU];F2(o,8){Cn[nc][18+3*k]=cos(o*M_PI/4);Cn[nc][18+3*k+1]=sin(o*M_PI/4);Cn[nc][18+3*k+2]=mu;dn[nc++]=0;}}
  if(P[P_MZ]>0)F2(fi,nfe)F2(sg,2){D m[3];int f=feet[fi];D lc[3]={.03,0,-.06};mv(Rf[f],lc,m);F2(i,3)m[i]+=Af[f][i];
    F2(kk,4){int k=4*fi+kk;D rx=cr[k][0]-m[0],ry=cr[k][1]-m[1];D S1=sg?1:-1;Cn[nc][18+3*k]=-ry*S1*10;Cn[nc][18+3*k+1]=rx*S1*10;Cn[nc][18+3*k+2]=P[P_MZ]*10;}dn[nc++]=0;}
  D lim[12];
  F2(i,12){lim[i]=LIM[i%6];if(i%6==3)lim[i]*=clip(S.kn[i/6],.36,1);
    F2(sg,2){D S1=(sg?1:-1)/lim[i];F2(j,NV)Cn[nc][j]=S1*Mm[6+i][j];F2(k,3*nf)Cn[nc][18+k]=-S1*Jt[6+i][k];dn[nc++]=-.995-S1*hh[6+i];}}
  int nc1=nc;int jl[30];
  F2(i,12){int kn=i%6==3;D mg=kn?.03:.005,k1=kn?60:200,k2=kn?900:7500;D lo=QLO[i%6]*M_PI/180+mg,hi=QHI[i%6]*M_PI/180-mg;if(kn)lo=.08;
    int n0=nc;
    if(q[i]<lo+.5){Cn[nc][6+i]=.02;dn[nc++]=.02*clip(-k1*dq[i]-k2*(q[i]-lo),-1e4,200);}
    if(q[i]>hi-.5){Cn[nc][6+i]=-.02;dn[nc++]=.02*clip(k1*dq[i]+k2*(q[i]-hi),-1e4,200);}
    for(;n0<nc;n0++)jl[n0-nc1]=i;}
  D x[MX];int na=0;int rc=gi(nx,nc,H,G,Cn,dn,x,&na);int fail=0;
  if(rc<0){fail=1;rc=gi(nx,nc1,H,G,Cn,dn,x,&na);if(rc<0)fail=2;}
  int jm=0,nfr=0;if(!fail)F2(i,na){if(ACT[i]>=nc1)jm|=1<<jl[ACT[i]-nc1];else if(ACT[i]<8*nf)nfr++;}
  D tau[12];int sat=0;
  F2(i,12){D t=hh[6+i];F2(j,NV)t+=Mm[6+i][j]*x[j];F2(k,3*nf)t-=Jt[6+i][k]*x[18+k];tau[i]=t;
    if(fabs(t)>.98*lim[i])sat|=1<<i;
    D kk=i%6==3?clip(S.kn[i/6],.36,1.1):1;D cc=t/LIM[i%6]/kk;if(!(cc==cc))cc=0;cmd[i]=clip(cc,-1,1);}
  if(sat>>(6*st+2)&1)S.nsat++;
  /* knee strength */
  D aexp=0;F2(n,7){D b=B[n].ab[2];F2(j,NV)b+=B[n].Jv[2][j]*x[j];aexp+=B[n].m*b/mtot;}
  if(!dbl&&fail<2){
    if(S.hn>=14&&S.t>.05&&q[6*st+3]>.4&&!(cl[sw]>.5&&sph>.6)){
      D me=0;F2(k,14)me+=S.ae[(S.hn-1-k)%16]/14;
      D am=(vcom[2]-S.vz[(S.hn-14)%16])/(14*dt);
      D*d1=legd1[st],*d2=legd2[st];D c=cos(S.psi),sn=sin(S.psi);D x1=c*d1[0]+sn*d1[1],x2=c*d2[0]+sn*d2[1];
      D lev=fabs(d1[2]*x2-x1*d2[2])/fabs(d1[2]+d2[2]);
      D tk=fabs(tau[6*st+3]);
      if(tk>35){D ra=clip(1-mtot*(me-am)*lev/tk,.3,1.6);D tr=clip(S.kn[st]*ra,.36,1.1);S.kn[st]+=.03*(tr-S.kn[st]);}
    }
    S.vz[S.hn%16]=vcom[2];S.ae[S.hn%16]=aexp;S.hn++;
  }else S.hn=0;
  S.t+=dt;
  if(!dbl){D c=cos(S.psin),sn=sin(S.psin),ac[2];F2(i,2){ac[i]=Bfv[sw][i];F2(j,NV)ac[i]+=Jfv[sw][i][j]*x[j];}DB[4]=c*ac[0]+sn*ac[1];
    D mz=0,fz=0;F2(k,4){D rx=cr[k][0]-cop[0],ry=cr[k][1]-cop[1];mz+=(rx*x[18+3*k+1]-ry*x[18+3*k])*FS;fz+=x[18+3*k+2]*FS;}DB[5]=mz/fmax(fz,1);DB[6]=fz;}
  if(nt){D v[]={S.mode,st,S.t,S.T,e[0],e[1],S.V,S.r,S.off,S.zref,S.lastT,S.lastex,S.lastey,S.kn[0],S.kn[1],trunk_m,sat,rc,na,fail,wrap(atan2(Rf[st][3],Rf[st][0])-S.yawst),S.prog,be,S.steps,Af[sw][2],q[6*st+3],vcom[2],wrap(s[9]-S.psi),S.tgt[0]-Af[st][0],S.tgt[1]-Af[st][1],Vf[st][0],Vf[st][1],DB[0],DB[1],DB[2],DB[3],DB[4],DB[5],DB[6],DB[7],DB[8],DB[9],cl[0],cl[1],jm,nfr};memcpy(nt,v,sizeof v);}
  return 0;
}
