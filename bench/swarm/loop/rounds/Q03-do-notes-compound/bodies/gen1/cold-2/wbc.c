// whole-body controller: rigid body dynamics + penalty QP
#include <math.h>
#include <string.h>
typedef double D;
#define NV 18
#define NX 30
#define NB 7
// params: 0 mt,1 mth,2 msh,3 mft,4 ctx,5 ctz,6 Itx,7 Ity,8 Itz,9 hipz,10 arm,11 damp,12 cty
static D M[NV][NV],h[NV],Jf[2][6][NV],Jfb[2][6],Rf[2][9],pf[2][3],vf[2][6],com[3],vcom[3],mtot,Lc[3],IW[3];
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const D*R,const D*a,D*c){D t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*a[0]+R[3*i+1]*a[1]+R[3*i+2]*a[2];memcpy(c,t,24);}
static void rot(D*R,int ax,D a){D c=cos(a),s=sin(a);int i=(ax+1)%3,j=(ax+2)%3;for(int r=0;r<3;r++){D u=R[3*r+i],v=R[3*r+j];R[3*r+i]=u*c+v*s;R[3*r+j]=-u*s+v*c;}}
static const int AX[6]={2,0,1,1,1,0};
static void addbody(D m,const D*I,const D*R,const D*c,const D*w,const D*al,const D*ac,int leg,int nj,D ax[6][3],D o[6][3]){
  D J[6][NV];memset(J,0,sizeof J);
  for(int k=0;k<3;k++){J[k][k]=1;J[3+k][3+k]=1;}
  J[0][4]=c[2];J[0][5]=-c[1];J[1][3]=-c[2];J[1][5]=c[0];J[2][3]=c[1];J[2][4]=-c[0];
  for(int j=0;j<nj;j++){D r[3]={c[0]-o[j][0],c[1]-o[j][1],c[2]-o[j][2]},t[3];cr(ax[j],r,t);for(int k=0;k<3;k++){J[k][6+6*leg+j]=t[k];J[3+k][6+6*leg+j]=ax[j][k];}}
  D W[3][3];for(int a=0;a<3;a++)for(int b=0;b<3;b++){W[a][b]=0;for(int k=0;k<3;k++)W[a][b]+=R[3*a+k]*I[k]*R[3*b+k];}
  D Iw[3],Ia[3],g[3];for(int a=0;a<3;a++){Iw[a]=Ia[a]=0;for(int b=0;b<3;b++){Iw[a]+=W[a][b]*w[b];Ia[a]+=W[a][b]*al[b];}}
  memcpy(IW,Iw,24);cr(w,Iw,g);
  D F[6]={m*ac[0],m*ac[1],m*(ac[2]+9.81),Ia[0]+g[0],Ia[1]+g[1],Ia[2]+g[2]};
  int id[12],n=0;for(int k=0;k<6;k++)id[n++]=k;for(int j=0;j<nj;j++)id[n++]=6+6*leg+j;
  for(int p=0;p<n;p++){int a=id[p];D WJ[3];for(int r=0;r<3;r++)WJ[r]=W[r][0]*J[3][a]+W[r][1]*J[4][a]+W[r][2]*J[5][a];
    for(int q=0;q<n;q++){int b=id[q];M[a][b]+=m*(J[0][a]*J[0][b]+J[1][a]*J[1][b]+J[2][a]*J[2][b])+WJ[0]*J[3][b]+WJ[1]*J[4][b]+WJ[2]*J[5][b];}
    for(int k=0;k<6;k++)h[a]+=J[k][a]*F[k];}
}
// R base rot (row major), wb world ang vel, v base vel. positions relative to base origin
// out: per foot pos3 R9 vel6 (18) x2, com3, vcom3, mtot
void dyn(const D*R0,const D*w0,const D*v0,const D*q,const D*dq,const D*P,D*out){
  memset(M,0,sizeof M);memset(h,0,sizeof h);memset(Jf,0,sizeof Jf);
  D z3[3]={0,0,0},c[3]={P[4],P[12],P[5]},t[3],u[3],ac[3];
  mtot=P[0]+2*(P[1]+P[2]+P[3]);for(int k=0;k<3;k++)com[k]=vcom[k]=Lc[k]=0;
  mv(R0,c,c);cr(w0,c,t);cr(w0,t,ac);
  {D I[3]={P[6],P[7],P[8]};addbody(P[0],I,R0,c,w0,z3,ac,0,0,0,0);cr(w0,c,t);}
  for(int k=0;k<3;k++){com[k]+=P[0]*c[k];vcom[k]+=P[0]*(v0[k]+t[k]);}
  {D vv[3]={v0[0]+t[0],v0[1]+t[1],v0[2]+t[2]},e[3];cr(c,vv,e);for(int k=0;k<3;k++)Lc[k]+=P[0]*e[k]+IW[k];}
  for(int l=0;l<2;l++){
    D R[9],w[3],al[3]={0,0,0},p[3]={0,l?-0.105:0.105,P[9]},v[3],a[3],ax[6][3],o[6][3];
    memcpy(R,R0,72);memcpy(w,w0,24);mv(R0,p,p);cr(w,p,t);for(int k=0;k<3;k++)v[k]=v0[k]+t[k];cr(w,t,a);
    for(int j=0;j<6;j++){
      if(j==3||j==4){D d[3]={0,0,-0.4};mv(R,d,d);cr(w,d,t);cr(w,t,u);D s[3];cr(al,d,s);
        for(int k=0;k<3;k++){p[k]+=d[k];v[k]+=t[k];a[k]+=u[k]+s[k];}}
      for(int k=0;k<3;k++){ax[j][k]=R[3*k+AX[j]];o[j][k]=p[k];}
      D qd=dq[6*l+j];cr(w,ax[j],t);for(int k=0;k<3;k++){al[k]+=t[k]*qd;w[k]+=ax[j][k]*qd;}
      rot(R,AX[j],q[6*l+j]);
      if(j==2||j==3||j==5){
        D m=j==2?P[1]:j==3?P[2]:P[3];D I[3],d[3];
        if(j==5){d[0]=0.035;d[1]=0;d[2]=-0.03;I[0]=m*.0015;I[1]=m*.005;I[2]=m*.006;}
        else{d[0]=d[1]=0;d[2]=-0.2;I[0]=I[1]=m*.015;I[2]=m*.002;}
        D cc[3],aa[3],s[3];mv(R,d,d);cr(w,d,t);cr(w,t,u);cr(al,d,s);
        for(int k=0;k<3;k++){cc[k]=p[k]+d[k];aa[k]=a[k]+u[k]+s[k];com[k]+=m*cc[k];vcom[k]+=m*(v[k]+t[k]);}
        addbody(m,I,R,cc,w,al,aa,l,j+1,ax,o);
        D vv[3]={v[0]+t[0],v[1]+t[1],v[2]+t[2]},e[3];cr(cc,vv,e);for(int k=0;k<3;k++)Lc[k]+=m*e[k]+IW[k];
      }
    }
    for(int k=0;k<3;k++){pf[l][k]=p[k];vf[l][k]=v[k];vf[l][3+k]=w[k];Jfb[l][k]=a[k];Jfb[l][3+k]=al[k];}
    memcpy(Rf[l],R,72);
    D(*J)[NV]=Jf[l];for(int k=0;k<3;k++){J[k][k]=1;J[3+k][3+k]=1;}
    J[0][4]=p[2];J[0][5]=-p[1];J[1][3]=-p[2];J[1][5]=p[0];J[2][3]=p[1];J[2][4]=-p[0];
    for(int j=0;j<6;j++){D r[3]={p[0]-o[j][0],p[1]-o[j][1],p[2]-o[j][2]};cr(ax[j],r,t);for(int k=0;k<3;k++){J[k][6+6*l+j]=t[k];J[3+k][6+6*l+j]=ax[j][k];}}
  }
  for(int j=0;j<12;j++){M[6+j][6+j]+=P[10];h[6+j]+=P[11]*dq[j];}
  for(int k=0;k<3;k++){com[k]/=mtot;vcom[k]/=mtot;}
  {D e[3];cr(com,vcom,e);for(int k=0;k<3;k++)Lc[k]-=mtot*e[k];}
  for(int l=0;l<2;l++){memcpy(out,pf[l],24);memcpy(out+3,Rf[l],72);memcpy(out+12,vf[l],48);out+=18;}
  memcpy(out,com,24);memcpy(out+3,vcom,24);out[6]=mtot;memcpy(out+7,Lc,24);
}
static D H[NX][NX],g[NX];
static void row(D(*A)[NX],D*b,const D*a,D r,D w){for(int i=0;i<NX;i++)if(a[i]!=0){D x=w*a[i];b[i]+=x*r;for(int j=0;j<=i;j++)A[i][j]+=x*a[j];}}
static void chol(D(*A)[NX],D*b){
  for(int i=0;i<NX;i++){for(int j=0;j<=i;j++){D s=A[i][j];for(int k=0;k<j;k++)s-=A[i][k]*A[j][k];if(i==j)A[i][i]=sqrt(s>1e-12?s:1e-12);else A[i][j]=s/A[j][j];}}
  for(int i=0;i<NX;i++){D s=b[i];for(int k=0;k<i;k++)s-=A[i][k]*b[k];b[i]=s/A[i][i];}
  for(int i=NX-1;i>=0;i--){D s=b[i];for(int k=i+1;k<NX;k++)s-=A[k][i]*b[k];b[i]=s/A[i][i];}
}
// T: 0-5 base acc des (lin3, ang3 world), 6-11 weights; per foot l at 12+18l: acc des6, wlin, wang, on, copx, copy, wcop, mu, fzmax, wfreg
// lim: taumax12, qmin12, qmax12 ; ext: known external base wrench 6; out: tau12, x30, iterations
int solve(const D*T,const D*lim,const D*q,const D*dq,const D*ext,D*out){
  static D C[96][NX],lo[96],wt[96];int nc=0;
  memset(H,0,sizeof H);memset(g,0,sizeof g);D a[NX];
  for(int i=0;i<NX;i++)H[i][i]=i<6?1e-6:i<18?1e-4:1e-7;
  for(int k=0;k<6;k++){memset(a,0,sizeof a);a[k]=1;row(H,g,a,T[k],T[6+k]);}
  static D S[NV][NX];// S x + h = tau
  for(int i=1;i<NX;i++)for(int j=0;j<i;j++){}
  for(int i=0;i<NV;i++){for(int j=0;j<NV;j++)S[i][j]=M[i][j];for(int j=NV;j<NX;j++)S[i][j]=0;}
  for(int l=0;l<2;l++){const D*t=T+12+18*l;int o=18+6*l;
    for(int k=0;k<6;k++){memset(a,0,sizeof a);memcpy(a,Jf[l][k],sizeof(D)*NV);row(H,g,a,t[k]-Jfb[l][k],k<2?t[6]:k==2?t[15]:k==4?t[16]:t[7]);}
    D*R=Rf[l];
    for(int i=0;i<NV;i++)for(int k=0;k<3;k++)for(int r=0;r<3;r++){S[i][o+k]-=Jf[l][r][i]*R[3*r+k];S[i][o+3+k]-=Jf[l][3+r][i]*R[3*r+k];}
    if(t[8]<.5){for(int k=0;k<6;k++)H[o+k][o+k]+=1e3;continue;}
    H[o][o]+=t[14];H[o+1][o+1]+=t[14];H[o+5][o+5]+=1e-4;
    memset(a,0,sizeof a);a[o+4]=-1;a[o]=-.06;a[o+2]=-t[9];row(H,g,a,0,t[11]);
    memset(a,0,sizeof a);a[o+3]=1;a[o+1]=-.06;a[o+2]=-t[10];row(H,g,a,0,t[11]);
#define CN(L,Wt) {lo[nc]=(L);wt[nc]=(Wt);nc++;}
#define NEW memset(C[nc],0,sizeof C[nc])
    NEW;C[nc][o+2]=1;CN(120,10);
    NEW;C[nc][o+2]=-1;CN(-t[13],1);
    for(int k=0;k<2;k++)for(int s=-1;s<2;s+=2){NEW;C[nc][o+k]=s;C[nc][o+2]=t[12];CN(0,10);}
    for(int s=-1;s<2;s+=2){NEW;C[nc][o+5]=s;C[nc][o+1]=-s*t[9];C[nc][o]=s*t[10];C[nc][o+2]=.07*t[12]/.6;CN(0,3);}
    // cop x in [-.07,.14], y +-.047
    NEW;C[nc][o+4]=-1;C[nc][o]=-.06;C[nc][o+2]=.05;CN(0,300);
    NEW;C[nc][o+4]=1;C[nc][o]=.06;C[nc][o+2]=.10;CN(0,300);
    NEW;C[nc][o+3]=1;C[nc][o+1]=-.06;C[nc][o+2]=.035;CN(0,300);
    NEW;C[nc][o+3]=-1;C[nc][o+1]=.06;C[nc][o+2]=.035;CN(0,300);
  }
  for(int i=0;i<6;i++)row(H,g,S[i],ext[i]-h[i],i<3?1e3:1e4);
  for(int j=0;j<12;j++){D tm=lim[j];
    memcpy(C[nc],S[6+j],sizeof C[nc]);CN(-tm-h[6+j],1);
    for(int k=0;k<NX;k++)C[nc][k]=-S[6+j][k];CN(-tm+h[6+j],1);
    NEW;C[nc][6+j]=1;CN(400*(lim[12+j]-q[j])-40*dq[j],1);
    NEW;C[nc][6+j]=-1;CN(-400*(lim[24+j]-q[j])+40*dq[j],1);
  }
  static D x[NX];int act[96],it;D sl[96],sd[96],d[NX];
  for(int k=0;k<NX;k++)if(!(fabs(x[k])<1e5))x[k]=0;
  for(int c=0;c<nc;c++){D s=0;for(int k=0;k<NX;k++)s+=C[c][k]*x[k];sl[c]=s-lo[c];act[c]=sl[c]<0;}
  for(it=0;it<25;it++){
    static D A[NX][NX];memcpy(A,H,sizeof A);memcpy(d,g,sizeof d);
    for(int c=0;c<nc;c++)if(act[c])row(A,d,C[c],lo[c],wt[c]);
    chol(A,d);for(int k=0;k<NX;k++)d[k]-=x[k];
    for(int c=0;c<nc;c++){D s=0;for(int k=0;k<NX;k++)s+=C[c][k]*d[k];sd[c]=s;}
    int ch=0;for(int c=0;c<nc;c++)if(((sl[c]+sd[c])<-1e-7)!=act[c]&&fabs(sl[c]+sd[c])>1e-7)ch++;
    D al=1;
    if(ch){ // exact line search: derivative phi'(t)=p+t*r+sum wt*(sl+t sd)-*sd
      D p=0,r=0;for(int i=0;i<NX;i++){D u=0,v=0;for(int k=0;k<NX;k++){D hh=k<=i?H[i][k]:H[k][i];u+=hh*x[k];v+=hh*d[k];}p+=d[i]*(u-g[i]);r+=d[i]*v;}
      D a=0,b=1;for(int m=0;m<30;m++){D t=m?(a+b)/2:1,f=p+t*r;for(int c=0;c<nc;c++){D z=sl[c]+t*sd[c];if(z<0)f+=wt[c]*z*sd[c];}
        if(f>0)b=t;else{a=t;if(!m)break;}}
      al=a>0?a:b;}
    for(int k=0;k<NX;k++)x[k]+=al*d[k];
    for(int c=0;c<nc;c++){sl[c]+=al*sd[c];act[c]=sl[c]<0;}
    if(!ch)break;
  }
  for(int j=0;j<12;j++){D s=h[6+j];for(int k=0;k<NX;k++)s+=S[6+j][k]*x[k];out[j]=s;}
  memcpy(out+12,x,sizeof x);for(int l=0;l<2;l++)for(int k=0;k<6;k++){D z=Jfb[l][k];for(int i=0;i<NV;i++)z+=Jf[l][k][i]*x[i];out[42+6*l+k]=z;}for(int c=0;c<96;c++)out[54+c]=c<nc?act[c]:0;return it;
}
