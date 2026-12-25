#include <math.h>
#include <string.h>
/* model-based inverse dynamics + weighted least squares */
#define NV 18
typedef double V3[3];
static double MT=31.0,HT=0.2,IT[3]={1.5,1.3,0.45};
static double P0[3],R0[9],W0[3],V0[3];
static double ax[12][3],po[12][3];         /* joint axes, origins */
static double jw[12][3];                   /* ang vel after joint */
static double Rf[2][9],Rb[7][9];
static double pc[7][3],wc[7][3],acb[7][3],alb[7][3]; /* body com, ang vel, bias acc */
static double fp[2][3],fv[2][3],fw[2][3],fab[2][3],fal[2][3];
static double vb[7][3],com[3],vcom[3],M[NV][NV],h[NV],MTOT;
static const double mb[7]={0,4.5,3.0,1.2,4.5,3.0,1.2};
static const double Ib[7][3]={{0,0,0},{.065,.065,.01},{.042,.042,.005},{.002,.006,.006},{.065,.065,.01},{.042,.042,.005},{.002,.006,.006}};
static void cr(const double*a,const double*b,double*c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const double*R,const double*a,double*c){double t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*a[0]+R[3*i+1]*a[1]+R[3*i+2]*a[2];memcpy(c,t,24);}
static void mm(const double*A,const double*B,double*C){double t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,t,72);}
static void rot(int k,double a,double*R){double c=cos(a),s=sin(a);double X[9]={1,0,0,0,c,-s,0,s,c},Y[9]={c,0,s,0,1,0,-s,0,c},Z[9]={c,-s,0,s,c,0,0,0,1};memcpy(R,k==0?X:k==1?Y:Z,72);}
static const int kx[6]={2,0,1,1,1,0};
/* point acc bias etc: from (p,v,a) with w,al move by r */
static void mvpt(const double*r,const double*w,const double*al,double*p,double*v,double*a){double t[3],u[3];
 cr(w,r,t);for(int i=0;i<3;i++){v[i]+=t[i];}cr(w,t,u);cr(al,r,t);for(int i=0;i<3;i++){a[i]+=t[i]+u[i];p[i]+=r[i];}}
static double J[7][6][NV],Jf[2][6][NV];
static void jac(const double*p,int leg,int n,double G[6][NV]){memset(G,0,sizeof(double)*6*NV);
 for(int i=0;i<3;i++){G[i][i]=1;G[3+i][3+i]=1;}
 double r[3]={p[0]-P0[0],p[1]-P0[1],p[2]-P0[2]};
 G[0][4]=r[2];G[0][5]=-r[1];G[1][3]=-r[2];G[1][5]=r[0];G[2][3]=r[1];G[2][4]=-r[0];
 for(int k=0;k<n;k++){int j=6*leg+k;double d[3]={p[0]-po[j][0],p[1]-po[j][1],p[2]-po[j][2]},c[3];cr(ax[j],d,c);for(int i=0;i<3;i++){G[i][6+j]=c[i];G[3+i][6+j]=ax[j][i];}}}
/* s: pos3 vel3 rpy3 wbody3 q12 dq12 ; par: dm, HT, comx  ; out: fp0 fv0 fp1 fv1 com vcom, foot rpy x2 */
void kin(const double*s,const double*par,double*out){
 double Rx[9],Ry[9],Rz[9];MT=31+par[0];HT=par[1];
 memcpy(P0,s,24);memcpy(V0,s+3,24);rot(0,s[6],Rx);rot(1,s[7],Ry);rot(2,s[8],Rz);mm(Rz,Ry,R0);mm(R0,Rx,R0);mv(R0,s+9,W0);
 const double*q=s+12,*dq=s+24;double z3[3]={0,0,0};
 {double r[3]={par[2],0,HT},v[3],a[3]={0,0,0};mv(R0,r,r);memcpy(pc[0],P0,24);memcpy(v,V0,24);mvpt(r,W0,z3,pc[0],v,a);memcpy(acb[0],a,24);memcpy(alb[0],z3,24);memcpy(wc[0],W0,24);memcpy(Rb[0],R0,72);
  for(int i=0;i<3;i++)vcom[i]=MT*(vb[0][i]=v[i]);for(int i=0;i<3;i++)com[i]=MT*pc[0][i];}
 MTOT=MT;
 for(int L=0;L<2;L++){double R[9],p[3],v[3],a[3]={0,0,0},w[3],al[3]={0,0,0};memcpy(R,R0,72);memcpy(p,P0,24);memcpy(v,V0,24);memcpy(w,W0,24);
  double r[3]={0,L?-.105:.105,-.061};mv(R0,r,r);mvpt(r,w,al,p,v,a);
  for(int k=0;k<6;k++){int j=6*L+k;double A[9],e[3]={0,0,0};e[kx[k]]=1;mv(R,e,ax[j]);memcpy(po[j],p,24);
   double t[3],u[3];for(int i=0;i<3;i++)t[i]=ax[j][i]*dq[j];cr(w,t,u);for(int i=0;i<3;i++){al[i]+=u[i];w[i]+=t[i];}
   rot(kx[k],q[j],A);mm(R,A,R);
   int b=k==2?1:k==3?2:k==5?3:0;
   if(b){int B=3*L+b;double c[3]={b==3?.035:0,0,b==3?-.03:-.19};mv(R,c,c);double vv[3],aa[3];memcpy(pc[B],p,24);memcpy(vv,v,24);memcpy(aa,a,24);mvpt(c,w,al,pc[B],vv,aa);
    memcpy(acb[B],aa,24);memcpy(alb[B],al,24);memcpy(wc[B],w,24);memcpy(Rb[B],R,72);for(int i=0;i<3;i++){com[i]+=mb[B]*pc[B][i];vcom[i]+=mb[B]*(vb[B][i]=vv[i]);}MTOT+=mb[B];}
   if(k==2||k==3){double c[3]={0,0,-.4};mv(R,c,c);mvpt(c,w,al,p,v,a);}
  }
  double c[3]={0.0,0,-.06};mv(R,c,c);mvpt(c,w,al,p,v,a);
  memcpy(fp[L],p,24);memcpy(fv[L],v,24);memcpy(fw[L],w,24);memcpy(fab[L],a,24);memcpy(fal[L],al,24);memcpy(Rf[L],R,72);
  memcpy(out+6*L,p,24);memcpy(out+6*L+3,v,24);
  double*o=out+18+3*L;o[0]=atan2(R[7],R[8]);o[1]=-asin(fmax(-1,fmin(1,R[6])));o[2]=atan2(R[3],R[0]);memcpy(out+24+3*L,w,24);
 }
 for(int i=0;i<3;i++){com[i]/=MTOT;vcom[i]/=MTOT;out[12+i]=com[i];out[15+i]=vcom[i];out[30+i]=0;}
 for(int b=0;b<7;b++){double m=b?mb[b]:MT;const double*I0=b?Ib[b]:IT;double r[3],v[3],t[3];for(int i=0;i<3;i++){r[i]=pc[b][i]-com[i];v[i]=m*(vb[b][i]-vcom[i]);}cr(r,v,t);
  for(int i=0;i<3;i++){double l=0;for(int j=0;j<3;j++)l+=Rb[b][3*j+i]*wc[b][j];t[0]+=Rb[b][i]*I0[i]*l;t[1]+=Rb[b][3+i]*I0[i]*l;t[2]+=Rb[b][6+i]*I0[i]*l;}
  for(int i=0;i<3;i++)out[30+i]+=t[i];}
 out[33]=MTOT;
}
#define NX 30
static double A[NX][NX],B[NX];
static void row(const double*g,double b,double w){double w2=w*w;for(int i=0;i<NX;i++)if(g[i]!=0){double t=w2*g[i];for(int j=0;j<=i;j++)A[i][j]+=t*g[j];B[i]+=t*b;}}
static int chol(double S[NX][NX],double*x){for(int i=0;i<NX;i++){for(int j=0;j<=i;j++){double t=S[i][j];for(int k=0;k<j;k++)t-=S[i][k]*S[j][k];if(i==j){if(t<=0)return 1;S[i][i]=sqrt(t);}else S[i][j]=t/S[j][j];}}
 for(int i=0;i<NX;i++){double t=x[i];for(int k=0;k<i;k++)t-=S[i][k]*x[k];x[i]=t/S[i][i];}
 for(int i=NX-1;i>=0;i--){double t=x[i];for(int k=i+1;k<NX;k++)t-=S[k][i]*x[k];x[i]=t/S[i][i];}return 0;}
/* c: [0-2] torso ang acc, [3] w ; [4] z acc,[5] w ; [6-7] horizontal acc,[8] w ;
   per foot L at 9+14L: stance flag, linacc3, angacc3, wlin, wang, copx, copy, wcop, wfz, fzmax
   37.. : joint: knee qdd targets L,R (nan-less) with weights: 37,38,39,40 ; mu 41
   out: tau12, F12 , */
int solve(const double*s,const double*c,double*out){
 const double*dq=s+24;
 memset(M,0,sizeof M);memset(h,0,sizeof h);
 for(int b=0;b<7;b++){int L=b>3,k=b==0?0:(b-1)%3;int n=b==0?0:k==0?3:k==1?4:6;jac(pc[b],L,n,J[b]);double m=b?mb[b]:MT;const double*I0=b?Ib[b]:IT;
  double I[9],T[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){I[3*i+j]=0;for(int u=0;u<3;u++)I[3*i+j]+=Rb[b][3*i+u]*I0[u]*Rb[b][3*j+u];}(void)T;
  double Iw[3],g[3],f[3];mv(I,wc[b],Iw);cr(wc[b],Iw,g);mv(I,alb[b],Iw);for(int i=0;i<3;i++){g[i]+=Iw[i];f[i]=m*(acb[b][i]+(i==2?9.81:0));}
  int id[12],N=6;for(int i=0;i<6;i++)id[i]=i;for(int i=0;i<n;i++)id[N++]=6+6*L+i;
  for(int x=0;x<N;x++){int i=id[x];double IJ[3];for(int u=0;u<3;u++)IJ[u]=I[3*u]*J[b][3][i]+I[3*u+1]*J[b][4][i]+I[3*u+2]*J[b][5][i];
   for(int y=0;y<N;y++){int j=id[y];double t=0;for(int u=0;u<3;u++)t+=m*J[b][u][i]*J[b][u][j]+IJ[u]*J[b][3+u][j];M[i][j]+=t;}
   for(int u=0;u<3;u++)h[i]+=J[b][u][i]*f[u]+J[b][3+u][i]*g[u];}}
 for(int j=0;j<12;j++){M[6+j][6+j]+=.08;h[6+j]+=1.8*dq[j];}
 for(int L=0;L<2;L++)jac(fp[L],L,6,Jf[L]);
 memset(A,0,sizeof A);memset(B,0,sizeof B);double g[NX];
 double E[2][6][6];/* wrench basis in foot yaw frame */
 for(int L=0;L<2;L++){double y=atan2(Rf[L][3],Rf[L][0]),C=cos(y),S=sin(y);memset(E[L],0,sizeof E[L]);for(int o=0;o<6;o+=3){E[L][o][o]=C;E[L][o+1][o]=S;E[L][o][o+1]=-S;E[L][o+1][o+1]=C;E[L][o+2][o+2]=1;}}
 static double JE[2][6][NV];for(int L=0;L<2;L++)for(int u=0;u<6;u++)for(int i=0;i<NV;i++){double t=0;for(int k=0;k<6;k++)t+=E[L][k][u]*Jf[L][k][i];JE[L][u][i]=t;}
 for(int i=0;i<6;i++){memset(g,0,sizeof g);for(int j=0;j<NV;j++)g[j]=M[i][j];for(int L=0;L<2;L++)if(c[9+14*L]>0)for(int u=0;u<6;u++)g[18+6*L+u]=-JE[L][u][i];row(g,-h[i],30);}
 for(int i=0;i<3;i++){memset(g,0,sizeof g);g[3+i]=1;row(g,c[i],i==2?c[3]:c[3]);}
 for(int i=0;i<3;i++){memset(g,0,sizeof g);double bi=0;for(int b=0;b<7;b++){double m=(b?mb[b]:MT)/MTOT;for(int j=0;j<NV;j++)g[j]+=m*J[b][i][j];bi+=m*acb[b][i];}
  if(i==2)row(g,c[4]-bi,c[5]);else row(g,c[6+i]-bi,c[8]);}
 for(int L=0;L<2;L++){const double*d=c+9+14*L;for(int i=0;i<6;i++){memset(g,0,sizeof g);memcpy(g,Jf[L][i],sizeof(double)*NV);row(g,d[1+i]-(i<3?fab[L][i]:fal[L][i-3]),i<3?d[7]:d[8]);}
  double*q=g;for(int u=0;u<6;u++){memset(g,0,sizeof g);q[18+6*L+u]=1;double w;if(d[0]<=0){row(g,0,1);continue;}
   w=u==2?d[12]:u<2?.002:u==5?.03:d[11];
   if(u==3)q[18+6*L+2]=-d[10];if(u==4)q[18+6*L+2]=d[9];row(g,0,w);}
  memset(g,0,sizeof g);g[6+6*L+3]=1;if(c[39+L]>0)row(g,c[37+L],c[39+L]);}
 for(int i=0;i<NV;i++){memset(g,0,sizeof g);g[i]=1;row(g,0,.02);}
 static double S[NX][NX];double x[NX];
 double mu=c[41];int bad=0;
 static double A0[NX][NX],B0[NX];memcpy(A0,A,sizeof A);memcpy(B0,B,sizeof B);
 static const double K[12][7]={{-1,0,1,0,0,0,0},{1,0,1,0,0,0,0},{0,-1,1,0,0,0,0},{0,1,1,0,0,0,0},{0,0,.065,0,1,0,0},{0,0,.0,0,-1,0,0},{0,0,.014,1,0,0,0},{0,0,.014,-1,0,0,0},{0,0,1,0,0,0,-120},{0,0,.065,0,0,1,0},{0,0,.065,0,0,-1,0},{0,0,-1,0,0,0,1100}};
 static const double KW[12]={2,2,2,2,10,10,10,10,2,10,10,2};
 #define CON(L,k,X) ({const double*F_=(X)+18+6*L;double t_=K[k][6];for(int u=0;u<6;u++)t_+=(k<4&&u==2?mu:K[k][u])*F_[u];t_;})
 double fc=1e300;int have=0;
 static double GT[12][NX];
 for(int j=0;j<12;j++){memset(GT[j],0,sizeof GT[j]);for(int i=0;i<NV;i++)GT[j][i]=M[6+j][i];for(int L=0;L<2;L++)if(c[9+14*L]>0)for(int u=0;u<6;u++)GT[j][18+6*L+u]=-JE[L][u][6+j];}
 #define TQ(j,X) ({double t_=h[6+j];for(int u=0;u<NX;u++)t_+=GT[j][u]*(X)[u];t_;})
 const double WT=.3;
 for(int it=0;it<20;it++){
  memcpy(A,A0,sizeof A);memcpy(B,B0,sizeof B);
  if(have)for(int L=0;L<2;L++)if(c[9+14*L]>0)for(int k=0;k<12;k++)if(CON(L,k,x)<0){memset(g,0,sizeof g);for(int u=0;u<6;u++)g[18+6*L+u]=(k<4&&u==2?mu:K[k][u]);row(g,-K[k][6],KW[k]);}
  if(have)for(int j=0;j<12;j++){double t=TQ(j,x),l=c[42+j];if(t>l)row(GT[j],l-h[6+j],WT);else if(t<-l)row(GT[j],-l-h[6+j],WT);}
  double n[NX],y[NX];memcpy(S,A,sizeof S);memcpy(n,B,sizeof n);if(chol(S,n)){bad=!have;break;}
  if(!have){memcpy(x,n,sizeof x);}
  double al=1;int ok=0;
  for(int ls=0;ls<8;ls++,al*=.5){for(int i=0;i<NX;i++)y[i]=have?x[i]+al*(n[i]-x[i]):n[i];
   double f=0;for(int i=0;i<NX;i++){double t=0;for(int j=0;j<i;j++)t+=A0[i][j]*y[j];f+=y[i]*(t+.5*A0[i][i]*y[i]-B0[i]);}
   for(int L=0;L<2;L++)if(c[9+14*L]>0)for(int k=0;k<12;k++){double t=CON(L,k,y);if(t<0)f+=.5*KW[k]*KW[k]*t*t;}
   for(int j=0;j<12;j++){double t=fabs(TQ(j,y))-c[42+j];if(t>0)f+=.5*WT*WT*t*t;}
   if(!have||f<fc-1e-9*fabs(fc)){fc=f;ok=1;memcpy(x,y,sizeof x);break;}}
  have=1;if(!ok)break;}
 if(bad){memset(out,0,27*8);return 1;}
 for(int j=0;j<12;j++){double t=h[6+j];for(int i=0;i<NV;i++)t+=M[6+j][i]*x[i];for(int L=0;L<2;L++)if(c[9+14*L]>0)for(int u=0;u<6;u++)t-=JE[L][u][6+j]*x[18+6*L+u];out[j]=t;}
 memcpy(out+12,x+18,12*8);out[24]=x[2];out[25]=GT[3][20];out[26]=GT[9][26];return 0;}
