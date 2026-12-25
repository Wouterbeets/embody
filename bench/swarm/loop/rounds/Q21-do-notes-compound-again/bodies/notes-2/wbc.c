#include <math.h>
#include <string.h>
typedef double D;
#define NB 7
static D Jv[NB][3][18],Jw[NB][3][18],av[NB][3],aw[NB][3],Iw[NB][3][3],m[NB],pc[NB][3],Rb[NB][3][3];
static D Fv[2][3][18],Fw[2][3][18],fav[2][3],faw[2][3],fp[2][3],Rf[2][3][3];
static const D arm=0.08,damp=1.8;
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mm(D A[3][3],D B[3][3],D C[3][3]){D T[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++){T[i][j]=0;for(int k=0;k<3;k++)T[i][j]+=A[i][k]*B[k][j];}memcpy(C,T,sizeof T);}
static void rot(int ax,D q,D R[3][3]){D c=cos(q),s=sin(q);memset(R,0,72);int a=(ax+1)%3,b=(ax+2)%3;R[ax][ax]=1;R[a][a]=c;R[b][b]=c;R[a][b]=-s;R[b][a]=s;}
static void mv(D R[3][3],const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[i][0]*v[0]+R[i][1]*v[1]+R[i][2]*v[2];memcpy(o,t,24);}
/* point p (rel pelvis) on chain of nj joints */
static void jac(const D*p,int leg,int nj,D ax[6][3],D o[6][3],D Jl[3][18],D Ja[3][18]){
 memset(Jl,0,sizeof(D)*54);memset(Ja,0,sizeof(D)*54);
 for(int i=0;i<3;i++){Jl[i][i]=1;Ja[i][3+i]=1;D e[3]={0,0,0},c[3];e[i]=1;cr(e,p,c);for(int k=0;k<3;k++)Jl[k][3+i]=c[k];}
 for(int j=0;j<nj;j++){D r[3]={p[0]-o[j][0],p[1]-o[j][1],p[2]-o[j][2]},c[3];cr(ax[j],r,c);for(int k=0;k<3;k++){Jl[k][6+6*leg+j]=c[k];Ja[k][6+6*leg+j]=ax[j][k];}}}
static void inert(int b,const D*I){for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[b][i][j]=0;for(int k=0;k<3;k++)Iw[b][i][j]+=Rb[b][i][k]*I[k]*Rb[b][j][k];}}
/* acceleration bias of point r from o with w, alpha */
static void pb(const D*a0,const D*w,const D*al,const D*r,D*o){D c[3],d[3];cr(al,r,c);cr(w,r,d);cr(w,d,d);for(int k=0;k<3;k++)o[k]=a0[k]+c[k]+d[k];}
/* par: mt, cx, cz, Ix,Iy,Iz ; out: per foot pos3 vel3 R9 w3 =18 each(36), com3, vcom3, Lcom3, M */
void kin(const D*rpy,const D*gy,const D*v,const D*q,const D*dq,const D*par,D*out){
 D R[3][3],T[3][3],w[3];rot(2,rpy[2],R);rot(1,rpy[1],T);mm(R,T,R);rot(0,rpy[0],T);mm(R,T,R);mv(R,gy,w);
 D z3[3]={0,0,0};D gv[18];for(int i=0;i<3;i++){gv[i]=v[i];gv[3+i]=w[i];}for(int i=0;i<12;i++)gv[6+i]=dq[i];
 D c0[3]={par[1],0,par[2]},p[3],dax[6][3],dor[6][3];mv(R,c0,p);memcpy(pc[0],p,24);memcpy(Rb[0],R,72);m[0]=par[0];
 jac(p,0,0,dax,dor,Jv[0],Jw[0]);pb(z3,w,z3,p,av[0]);memset(aw[0],0,24);inert(0,par+3);
 static const int AX[6]={2,0,1,1,1,0};
 for(int L=0;L<2;L++){
  D ax[6][3],o[6][3],Q[3][3],h[3]={0,L?-0.105:0.105,-0.06},pp[3],W[3],al[3]={0,0,0},ap[3];
  memcpy(Q,R,72);mv(R,h,pp);memcpy(W,w,24);pb(z3,w,z3,pp,ap);
  for(int j=0;j<6;j++){
   for(int k=0;k<3;k++){ax[j][k]=Q[k][AX[j]];o[j][k]=pp[k];}
   D c[3];cr(W,ax[j],c);for(int k=0;k<3;k++)al[k]+=c[k]*dq[6*L+j];
   for(int k=0;k<3;k++)W[k]+=ax[j][k]*dq[6*L+j];
   rot(AX[j],q[6*L+j],T);mm(Q,T,Q);
   int b=-1;D lc[3]={0,0,0},ln[3]={0,0,0},I[3];
   if(j==2){b=1+3*L;m[b]=4.5;lc[2]=-0.2;ln[2]=-0.4;I[0]=I[1]=0.065;I[2]=0.012;}
   if(j==3){b=2+3*L;m[b]=3;lc[2]=-0.2;ln[2]=-0.4;I[0]=I[1]=0.042;I[2]=0.006;}
   if(j==5){b=3+3*L;m[b]=1.2;lc[0]=0.035;lc[2]=-0.035;ln[2]=-0.06;I[0]=0.002;I[1]=0.006;I[2]=0.0065;}
   if(b>0){D r[3];mv(Q,lc,r);D pt[3]={pp[0]+r[0],pp[1]+r[1],pp[2]+r[2]};memcpy(pc[b],pt,24);memcpy(Rb[b],Q,72);
    jac(pt,L,j+1,ax,o,Jv[b],Jw[b]);pb(ap,W,al,r,av[b]);memcpy(aw[b],al,24);inert(b,I);
    mv(Q,ln,r);D an[3];pb(ap,W,al,r,an);for(int k=0;k<3;k++){pp[k]+=r[k];ap[k]=an[k];}}
  }
  memcpy(fp[L],pp,24);memcpy(Rf[L],Q,72);jac(pp,L,6,ax,o,Fv[L],Fw[L]);memcpy(fav[L],ap,24);memcpy(faw[L],al,24);
  D*u=out+18*L;for(int k=0;k<3;k++){u[k]=pp[k];u[3+k]=u[15+k]=0;for(int i=0;i<18;i++){u[3+k]+=Fv[L][k][i]*gv[i];u[15+k]+=Fw[L][k][i]*gv[i];}}
  memcpy(u+6,Q,72);
 }
 D*c=out+36,*vc=out+39,*Lc=out+42,M=0,bv[NB][3],bw[NB][3];for(int k=0;k<9;k++)c[k]=0;
 for(int b=0;b<NB;b++){M+=m[b];for(int k=0;k<3;k++){bv[b][k]=bw[b][k]=0;for(int i=0;i<18;i++){bv[b][k]+=Jv[b][k][i]*gv[i];bw[b][k]+=Jw[b][k][i]*gv[i];}c[k]+=m[b]*pc[b][k];vc[k]+=m[b]*bv[b][k];}}
 for(int k=0;k<3;k++){c[k]/=M;vc[k]/=M;}
 for(int b=0;b<NB;b++){D r[3],d[3],x[3];for(int k=0;k<3;k++){r[k]=pc[b][k]-c[k];d[k]=m[b]*(bv[b][k]-vc[k]);}cr(r,d,x);for(int k=0;k<3;k++){Lc[k]+=x[k];for(int i=0;i<3;i++)Lc[k]+=Iw[b][k][i]*bw[b][i];}}
 out[45]=M;
}
static int gs(D A[24][25]){for(int c=0;c<24;c++){int p=c;for(int r=c+1;r<24;r++)if(fabs(A[r][c])>fabs(A[p][c]))p=r;if(fabs(A[p][c])<1e-9)return 1;
 if(p!=c)for(int k=c;k<25;k++){D t=A[p][k];A[p][k]=A[c][k];A[c][k]=t;}
 for(int r=0;r<24;r++)if(r!=c){D f=A[r][c]/A[c][c];if(f!=0)for(int k=c;k<25;k++)A[r][k]-=f*A[c][k];}}
 for(int r=0;r<24;r++)A[r][24]/=A[r][r];return 0;}
/* des: swing lin acc3, ang acc3, base ang acc3, az, cop world xy, mz ratio cap. out: tau12, f6, qdd18 */
int solve(int st,const D*des,const D*dq,D*out){
 D M[18][18],h[18],G[24][25],S[24][25];memset(M,0,sizeof M);memset(h,0,sizeof h);
 for(int b=0;b<NB;b++){D IJ[3][18],Ia[3];
  for(int k=0;k<3;k++){Ia[k]=0;for(int j=0;j<3;j++)Ia[k]+=Iw[b][k][j]*aw[b][j];for(int i=0;i<18;i++){IJ[k][i]=0;for(int j=0;j<3;j++)IJ[k][i]+=Iw[b][k][j]*Jw[b][j][i];}}
  for(int i=0;i<18;i++){for(int j=0;j<18;j++)for(int k=0;k<3;k++)M[i][j]+=m[b]*Jv[b][k][i]*Jv[b][k][j]+Jw[b][k][i]*IJ[k][j];
   for(int k=0;k<3;k++)h[i]+=m[b]*Jv[b][k][i]*(av[b][k]+(k==2?9.81:0))+Jw[b][k][i]*Ia[k];}}
 memset(G,0,sizeof G);int sw=1-st;
 for(int i=0;i<6;i++){for(int j=0;j<18;j++)G[i][j]=M[i][j];for(int k=0;k<3;k++){G[i][18+k]=-Fv[st][k][i];G[i][21+k]=-Fw[st][k][i];}G[i][24]=-h[i];}
 for(int k=0;k<3;k++){for(int j=0;j<18;j++){G[6+k][j]=Fv[st][k][j];G[9+k][j]=Fw[st][k][j];G[12+k][j]=Fv[sw][k][j];G[15+k][j]=Fw[sw][k][j];}
  G[6+k][24]=-fav[st][k];G[9+k][24]=-faw[st][k];G[12+k][24]=des[k]-fav[sw][k];G[15+k][24]=des[3+k]-faw[sw][k];
  G[18+k][3+k]=1;G[18+k][24]=des[6+k];}
 G[21][2]=1;G[21][24]=des[9];
 G[22][21]=1;G[22][20]=-des[11];G[23][22]=1;G[23][20]=des[10];
 memcpy(S,G,sizeof G);if(gs(S))return 1;
 D fz=S[20][24],mz=S[23][24],cap=des[12]*(fz>50?fz:50);
 if(fabs(mz)>cap){memset(G[20],0,sizeof G[20]);G[20][23]=1;G[20][24]=mz>0?cap:-cap;memcpy(S,G,sizeof G);if(gs(S))return 1;}
 for(int j=0;j<12;j++){D t=h[6+j]+arm*S[6+j][24]+damp*dq[j];for(int i=0;i<18;i++)t+=M[6+j][i]*S[i][24];
  for(int k=0;k<3;k++)t-=Fv[st][k][6+j]*S[18+k][24]+Fw[st][k][6+j]*S[21+k][24];out[j]=t;}
 for(int k=0;k<6;k++)out[12+k]=S[18+k][24];for(int k=0;k<18;k++)out[18+k]=S[k][24];return 0;}
