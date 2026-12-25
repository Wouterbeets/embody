#include <math.h>
#include <string.h>
#define N 30
typedef double V[3]; typedef double M3[3][3];
static void cr(const double*a,const double*b,double*c){double x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(M3 A,const double*b,double*c){double t[3];for(int i=0;i<3;i++)t[i]=A[i][0]*b[0]+A[i][1]*b[1]+A[i][2]*b[2];memcpy(c,t,24);}
static void mm(M3 A,M3 B,M3 C){M3 T;for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,T,72);}
static void rot(int ax,double a,M3 R){double c=cos(a),s=sin(a);memset(R,0,72);int i=(ax+1)%3,j=(ax+2)%3;R[ax][ax]=1;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static const int AX[6]={2,0,1,1,1,0};
/* par: 0 mT,1..3 comT,4..6 IT, 7 hipdz */
static double M[18][18],h[18],Jf[2][6][18],af[2][6],Fp[2][3],FR[2][9],JfD;
static double QD[18],Q0[12];
typedef struct{V w,al,o,ao,vo;M3 R;int leg,n;}Fr;
static V ax[2][6],org[2][6];static V P0;
static void addbody(Fr*f,double m,const double*cl,const double*Il,double*C,double*VC,double*mt){
 V r,c,ac,t,t2,vc;mv(f->R,cl,r);for(int i=0;i<3;i++)c[i]=f->o[i]+r[i];
 cr(f->al,r,ac);cr(f->w,r,t);for(int i=0;i<3;i++)vc[i]=f->vo[i]+t[i];cr(f->w,t,t2);
 for(int i=0;i<3;i++)ac[i]+=f->ao[i]+t2[i];ac[2]+=9.81;
 M3 I,D,RT;memset(D,0,72);for(int i=0;i<3;i++){D[i][i]=Il[i];for(int j=0;j<3;j++)RT[i][j]=f->R[j][i];}
 mm(f->R,D,I);mm(I,RT,I);
 double Jv[3][18]={{0}},Jw[3][18]={{0}};V d;for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;d[i]=c[i]-P0[i];}
 Jv[0][4]=d[2];Jv[0][5]=-d[1];Jv[1][3]=-d[2];Jv[1][5]=d[0];Jv[2][3]=d[1];Jv[2][4]=-d[0];
 for(int k=0;k<f->n;k++){V e,g;for(int i=0;i<3;i++)e[i]=c[i]-org[f->leg][k][i];cr(ax[f->leg][k],e,g);
  for(int i=0;i<3;i++){Jv[i][6+6*f->leg+k]=g[i];Jw[i][6+6*f->leg+k]=ax[f->leg][k][i];}}
 V Ia,Iw,g;mv(I,f->al,Ia);mv(I,f->w,Iw);cr(f->w,Iw,g);
 double IJ[3][18];for(int i=0;i<3;i++)for(int j=0;j<18;j++)IJ[i][j]=I[i][0]*Jw[0][j]+I[i][1]*Jw[1][j]+I[i][2]*Jw[2][j];
 for(int a=0;a<18;a++){for(int i=0;i<3;i++)h[a]+=m*Jv[i][a]*ac[i]+Jw[i][a]*(Ia[i]+g[i]);
  for(int b=0;b<18;b++)for(int i=0;i<3;i++)M[a][b]+=m*Jv[i][a]*Jv[i][b]+Jw[i][a]*IJ[i][b];}
 for(int i=0;i<3;i++){C[i]+=m*c[i];VC[i]+=m*vc[i];}*mt+=m;}
/* s: x y z vx vy vz r p y wx wy wz q12 dq12 ; out: com3 vcom3 | foot L pos3 vel3 R9 w3 | foot R ... | mass | Rbase9 wworld3*/
void kin(const double*s,const double*par,double*out){
 M3 Rx,Ry,Rz,R;rot(0,s[6],Rx);rot(1,s[7],Ry);rot(2,s[8],Rz);mm(Rz,Ry,R);mm(R,Rx,R);
 memset(M,0,sizeof M);memset(h,0,sizeof h);double C[3]={0},VC[3]={0},mt=0;
 Fr b;memset(&b,0,sizeof b);memcpy(b.R,R,72);mv(R,s+9,b.w);memcpy(b.o,s,24);memcpy(b.vo,s+3,24);memcpy(P0,s,24);b.leg=0;b.n=0;
 memcpy(Q0,s+12,96);memcpy(QD,s+3,24);memcpy(QD+3,b.w,24);memcpy(QD+6,s+24,96);
 addbody(&b,par[0],par+1,par+4,C,VC,&mt);
 static const double It[3]={.07,.07,.012},Is[3]={.045,.045,.005},If[3]={.002,.006,.007};
 static const double ct[3]={0,0,-.2},cs[3]={0,0,-.2},cf[3]={.035,0,-.035};
 for(int l=0;l<2;l++){Fr f=b;f.leg=l;V off={0,l?-.105:.105,-par[7]};
  for(int k=0;k<6;k++){V r,t,t2;mv(f.R,off,r);cr(f.w,r,t);cr(f.w,t,t2);V aa;cr(f.al,r,aa);
   for(int i=0;i<3;i++){f.o[i]+=r[i];f.vo[i]+=t[i];f.ao[i]+=aa[i]+t2[i];}
   V a;for(int i=0;i<3;i++)a[i]=f.R[i][AX[k]];memcpy(ax[l][k],a,24);memcpy(org[l][k],f.o,24);
   double qd=s[24+6*l+k];V wa;cr(f.w,a,wa);for(int i=0;i<3;i++){f.al[i]+=wa[i]*qd;f.w[i]+=a[i]*qd;}
   M3 Q;rot(AX[k],s[12+6*l+k],Q);mm(f.R,Q,f.R);f.n=k+1;
   off[0]=off[1]=0;off[2]=(k==2||k==3)?-.4:0;
   if(k==2)addbody(&f,4.5,ct,It,C,VC,&mt);if(k==3)addbody(&f,3,cs,Is,C,VC,&mt);if(k==5)addbody(&f,1.2,cf,If,C,VC,&mt);}
  memset(Jf[l],0,sizeof Jf[l]);V d;for(int i=0;i<3;i++){Jf[l][i][i]=1;Jf[l][3+i][3+i]=1;d[i]=f.o[i]-P0[i];}
  Jf[l][0][4]=d[2];Jf[l][0][5]=-d[1];Jf[l][1][3]=-d[2];Jf[l][1][5]=d[0];Jf[l][2][3]=d[1];Jf[l][2][4]=-d[0];
  for(int k=0;k<6;k++){V e,g;for(int i=0;i<3;i++)e[i]=f.o[i]-org[l][k][i];cr(ax[l][k],e,g);for(int i=0;i<3;i++){Jf[l][i][6+6*l+k]=g[i];Jf[l][3+i][6+6*l+k]=ax[l][k][i];}}
  for(int i=0;i<3;i++){af[l][i]=f.ao[i];af[l][3+i]=f.al[i];Fp[l][i]=f.o[i];}
  double*o=out+6+18*l;memcpy(o,f.o,24);memcpy(o+3,f.vo,24);memcpy(o+6,f.R,72);memcpy(o+15,f.w,24);}
 for(int j=6;j<18;j++)M[j][j]+=.08;
 for(int i=0;i<3;i++){out[i]=C[i]/mt;out[3+i]=VC[i]/mt;}out[42]=mt;memcpy(out+43,R,72);memcpy(out+52,b.w,24);}
static double A[N][N],B[N];
static void row(const double*r,double t,double w){w*=w;for(int i=0;i<N;i++)if(r[i]!=0){double q=w*r[i];B[i]+=q*t;for(int j=0;j<=i;j++)A[i][j]+=q*r[j];}}
static int chol(double*x){double L[N][N];for(int i=0;i<N;i++)for(int j=0;j<=i;j++){double s=A[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=1e-14)return 1;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}
 for(int i=0;i<N;i++){double s=B[i];for(int k=0;k<i;k++)s-=L[i][k]*x[k];x[i]=s/L[i][i];}
 for(int i=N-1;i>=0;i--){double s=x[i];for(int k=i+1;k<N;k++)s-=L[k][i]*x[k];x[i]=s/L[i][i];}return 0;}
/* task: 0..2 base ang acc, 3 base z acc, 4 stance L flag,5 stance R flag, 6..8 cop L,9..11 cop R, 12..17 foot L acc,18..23 foot R acc,24 mu,
 25 wrp,26 wyaw,27 wz,28 wswing lin,29 wswing ang, 30 extfx,31 extfy,32 extfz (at base), 33..35 ext moment, 36 Fzmax; out: tau12, F12, qdd18*/
int solve(const double*k,double*out){double x[N];double lim[2][3];int cl[2]={0,0},cz[2]={0,0},cn[2]={0,0};double ln[2];
 static const double LO[6]={-.41,-.45,-1.25,.12,-.76,-.41},HI[6]={.41,.45,.90,1.95,.76,.41};int cj[12]={0};double jl[12];
 double G[2][6][18];
 for(int l=0;l<2;l++){V d;for(int i=0;i<3;i++)d[i]=k[6+3*l+i]-Fp[l][i];
  for(int j=0;j<18;j++){V w={Jf[l][3][j],Jf[l][4][j],Jf[l][5][j]},c;cr(w,d,c);for(int i=0;i<3;i++){G[l][i][j]=Jf[l][i][j]+c[i];G[l][3+i][j]=w[i];}}}
 for(int it=0;it<6;it++){memset(A,0,sizeof A);memset(B,0,sizeof B);double r[N];
  #define Z memset(r,0,sizeof r)
  for(int a=0;a<6;a++){Z;for(int j=0;j<18;j++)r[j]=M[a][j];for(int l=0;l<2;l++)for(int i=0;i<6;i++)r[18+6*l+i]=-G[l][i][a];row(r,-h[a]+k[30+a],3.);}
  for(int i=0;i<3;i++){Z;r[3+i]=1;row(r,k[i],i<2?k[25]:k[26]);}
  Z;r[2]=1;row(r,k[3],k[27]);
  for(int l=0;l<2;l++){int st=k[4+l]>.5;for(int i=0;i<6;i++){Z;for(int j=0;j<18;j++)r[j]=Jf[l][i][j];row(r,k[12+6*l+i]-af[l][i],st?20.:(i<3?k[28]:k[29]));
    Z;r[18+6*l+i]=1;if(!st)row(r,0,10.);else row(r,0,i<3?1e-3:(i<5?2.:.05));}
   if(st&&cl[l])for(int i=0;i<2;i++){Z;r[18+6*l+i]=1;row(r,lim[l][i],2.);}
   if(st&&cn[l]){Z;r[18+6*l+2]=1;row(r,ln[l],3.);}
   if(st&&cz[l]){Z;r[18+6*l+5]=1;row(r,lim[l][2],3.);}}
  for(int j=0;j<18;j++){Z;r[j]=1;row(r,0,j<6?1e-3:2e-2);}
  for(int j=0;j<12;j++)if(cj[j]){Z;r[6+j]=1;row(r,jl[j]>150?150:jl[j]<-150?-150:jl[j],k[4+j/6]>.5?.3:.6);}
  if(chol(x))return 1;
  int again=0;for(int j=0;j<12;j++)if(!cj[j]&&!(k[4+j/6]>.5&&j%6!=3)){int sj=k[4+j/6]>.5;double a=1200*((sj?.03:LO[j%6])-Q0[j])-35*QD[6+j],b=1200*(HI[j%6]-Q0[j])-35*QD[6+j];if(x[6+j]<a-1){cj[j]=1;jl[j]=a;again=1;}else if(x[6+j]>b+1){cj[j]=1;jl[j]=b;again=1;}}
  for(int l=0;l<2;l++)if(k[4+l]>.5){double*F=x+18+6*l;double fz=F[2];if(fz<220)fz=220;if(fz>1400)fz=1400;if(fz!=F[2]&&!cn[l]){cn[l]=1;ln[l]=fz;again=1;}double ft=hypot(F[0],F[1]);if(ft>k[24]*fz*1.03){lim[l][0]=F[0]*k[24]*fz/ft;lim[l][1]=F[1]*k[24]*fz/ft;cl[l]=1;again=1;}
   double mz=k[36]*fz;if(cz[l])lim[l][2]=lim[l][2]>0?mz:-mz;else if(fabs(F[5])>mz){lim[l][2]=F[5]>0?mz:-mz;cz[l]=1;again=1;}}
  if(!again)break;}
 for(int a=6;a<18;a++){double t=h[a]+1.8*QD[a];for(int j=0;j<18;j++)t+=M[a][j]*x[j];for(int l=0;l<2;l++)for(int i=0;i<6;i++)t-=G[l][i][a]*x[18+6*l+i];out[a-6]=t;}
 memcpy(out+12,x+18,96);memcpy(out+24,x,144);return 0;}
