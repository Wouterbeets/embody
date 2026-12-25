// whole-body inverse dynamics with contact-force inequality (NNLS)
#include <math.h>
#include <string.h>
#define N 18
#define NL 32
typedef double V[3]; typedef double M3[3][3];
static void cr(const V a,const V b,V o){V t={a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};memcpy(o,t,sizeof(V));}
static void mv(M3 A,const V b,V o){V t;for(int i=0;i<3;i++)t[i]=A[i][0]*b[0]+A[i][1]*b[1]+A[i][2]*b[2];memcpy(o,t,sizeof(V));}
static void mm(M3 A,M3 B,M3 C){M3 T;for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,T,sizeof(M3));}
static void rot(int ax,double a,M3 R){double c=cos(a),s=sin(a);memset(R,0,sizeof(M3));int i=(ax+1)%3,j=(ax+2)%3;R[ax][ax]=1;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static double MM[N][N],H[N];
static double FJ[2][6][N],Fa[2][6]; static V Fp[2]; static M3 FR[2];
static double CJ[3][N],Ca[3],Mt; static V C0,Cv;
static double prevl[NL],pdx,pdy,wcop;static V Lo;
static double D=1.8,ARM=0.08;
// par: 0 torso mass,1 torso com x,2 com z,3 Ixx,4 Iyy,5 Izz
// s: pos3 vel3 rpy3 wbody3 q12 dq12   out: per foot: p3 v3 w3 R9 (18)*2, com3 comv3, mass
void kin(const double*s,const double*par,double*out){
 M3 R,T;rot(2,s[8],R);rot(1,s[7],T);mm(R,T,R);rot(0,s[6],T);mm(R,T,R);
 V w,wb={s[9],s[10],s[11]};mv(R,wb,w);
 memset(MM,0,sizeof MM);memset(H,0,sizeof H);memset(CJ,0,sizeof CJ);memset(Ca,0,sizeof Ca);Mt=0;memset(C0,0,sizeof C0);memset(Lo,0,sizeof Lo);
 double qd[N];for(int i=0;i<3;i++){qd[i]=s[3+i];qd[3+i]=w[i];}for(int i=0;i<12;i++)qd[6+i]=s[24+i];
 static const int ax[6]={2,0,1,1,1,0};
 for(int b=0;b<13;b++){ // b=0 torso; then leg bodies: only thigh,shin,foot have mass
  static M3 Rk;static V ok,wk,ak,vk;static V axs[6],org[6];
  int leg=(b-1)/6,j=(b-1)%6;V r;
  double m=0;V com={0,0,0},I={0,0,0};
  if(b==0){m=par[0];com[0]=par[1];com[2]=par[2];I[0]=par[3];I[1]=par[4];I[2]=par[5];}
  else if(j==2){m=4.5;com[2]=-.2;I[0]=I[1]=.065;I[2]=.012;}
  else if(j==3){m=3;com[2]=-.2;I[0]=I[1]=.043;I[2]=.006;}
  else if(j==5){m=1.2;com[0]=.035;com[2]=-.035;I[0]=.002;I[1]=.006;I[2]=.007;}
  static V al; 
  if(b==0||j==0){memcpy(Rk,R,sizeof R);memcpy(ok,s,sizeof(V));memcpy(wk,w,sizeof w);memset(al,0,sizeof al);memset(ak,0,sizeof ak);memcpy(vk,s+3,sizeof(V));}
  if(b>0){
   V off={0,0,0};if(j==0){off[1]=leg?-.105:.105;off[2]=-.06;}else if(j==3||j==4)off[2]=-.4;
   mv(Rk,off,r);V t1,t2;
   cr(wk,r,t1);cr(wk,t1,t2);for(int i=0;i<3;i++)vk[i]+=t1[i];cr(al,r,t1);
   for(int i=0;i<3;i++){ok[i]+=r[i];ak[i]+=t1[i]+t2[i];}
   for(int i=0;i<3;i++){axs[j][i]=Rk[i][ax[j]];org[j][i]=ok[i];}
   double d=s[24+leg*6+j];V ad={axs[j][0]*d,axs[j][1]*d,axs[j][2]*d};
   cr(wk,ad,t1);for(int i=0;i<3;i++){al[i]+=t1[i];wk[i]+=ad[i];}
   rot(ax[j],s[12+leg*6+j],T);mm(Rk,T,Rk);
  }
  if(m==0)continue;
  // jac at point
  for(int pass=0;pass<2;pass++){
   if(pass==1&&!(b>0&&j==5))break;
   V pt={.035,0,-.06};mv(Rk,pass?pt:com,r);
   double Jv[3][N]={{0}},Jw[3][N]={{0}};V p;for(int i=0;i<3;i++)p[i]=ok[i]+r[i];
   V rb;for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;rb[i]=p[i]-s[i];}
   Jv[0][4]=rb[2];Jv[0][5]=-rb[1];Jv[1][3]=-rb[2];Jv[1][5]=rb[0];Jv[2][3]=rb[1];Jv[2][4]=-rb[0];
   if(b>0)for(int k=0;k<=j;k++){V rr,c;for(int i=0;i<3;i++)rr[i]=p[i]-org[k][i];cr(axs[k],rr,c);for(int i=0;i<3;i++){Jv[i][6+leg*6+k]=c[i];Jw[i][6+leg*6+k]=axs[k][i];}}
   V t1,t2,a;cr(wk,r,t1);cr(wk,t1,t2);cr(al,r,t1);for(int i=0;i<3;i++)a[i]=ak[i]+t1[i]+t2[i];
   if(pass==0){
    Mt+=m;for(int i=0;i<3;i++){C0[i]+=m*p[i];Ca[i]+=m*a[i];for(int k=0;k<N;k++)CJ[i][k]+=m*Jv[i][k];}
    double Iw[3][3];for(int i=0;i<3;i++)for(int k=0;k<3;k++)Iw[i][k]=Rk[i][0]*I[0]*Rk[k][0]+Rk[i][1]*I[1]*Rk[k][1]+Rk[i][2]*I[2]*Rk[k][2];
    V f={m*a[0],m*a[1],m*(a[2]+9.81)},L,ng;mv(Iw,wk,L);cr(wk,L,t1);mv(Iw,al,ng);for(int i=0;i<3;i++)ng[i]+=t1[i];
    {V vc,Lp;for(int i=0;i<3;i++)vc[i]=m*(vk[i]);V tw;cr(wk,r,tw);for(int i=0;i<3;i++)vc[i]+=m*tw[i];cr(p,vc,Lp);for(int i=0;i<3;i++)Lo[i]+=Lp[i]+L[i];}
    double IJ[3][N];for(int i=0;i<3;i++)for(int k=0;k<N;k++)IJ[i][k]=Iw[i][0]*Jw[0][k]+Iw[i][1]*Jw[1][k]+Iw[i][2]*Jw[2][k];
    for(int x=0;x<N;x++){for(int i=0;i<3;i++)H[x]+=Jv[i][x]*f[i]+Jw[i][x]*ng[i];
     for(int y=0;y<N;y++)for(int i=0;i<3;i++)MM[x][y]+=m*Jv[i][x]*Jv[i][y]+Jw[i][x]*IJ[i][y];}
   }else{
    memcpy(Fp[leg],p,sizeof p);memcpy(FR[leg],Rk,sizeof Rk);
    for(int i=0;i<3;i++){memcpy(FJ[leg][i],Jv[i],sizeof Jv[i]);memcpy(FJ[leg][3+i],Jw[i],sizeof Jw[i]);Fa[leg][i]=a[i];Fa[leg][3+i]=al[i];}
    double*o=out+18*leg;cr(wk,r,t1);for(int i=0;i<3;i++){o[i]=p[i];o[3+i]=vk[i]+t1[i];o[6+i]=wk[i];for(int k=0;k<3;k++)o[9+3*i+k]=Rk[i][k];}
   }}
 }
 for(int i=0;i<12;i++){MM[6+i][6+i]+=ARM;H[6+i]+=D*s[24+i];}
 for(int i=0;i<3;i++){C0[i]/=Mt;Ca[i]/=Mt;Cv[i]=0;for(int k=0;k<N;k++){CJ[i][k]/=Mt;Cv[i]+=CJ[i][k]*qd[k];}out[36+i]=C0[i];out[39+i]=Cv[i];}
 out[42]=Mt;{V t;cr(C0,Cv,t);for(int i=0;i<3;i++)out[43+i]=Lo[i]-Mt*t[i];}
}
static int chol(int n,double*A,int ld){for(int i=0;i<n;i++)for(int j=0;j<=i;j++){double s=A[i*ld+j];for(int k=0;k<j;k++)s-=A[i*ld+k]*A[j*ld+k];if(i==j){if(s<=1e-14)s=1e-14;A[i*ld+i]=sqrt(s);}else A[i*ld+j]=s/A[j*ld+j];}return 0;}
static void csol(int n,double*L,int ld,double*b){for(int i=0;i<n;i++){double s=b[i];for(int k=0;k<i;k++)s-=L[i*ld+k]*b[k];b[i]=s/L[i*ld+i];}for(int i=n-1;i>=0;i--){double s=b[i];for(int k=i+1;k<n;k++)s-=L[k*ld+i]*b[k];b[i]=s/L[i*ld+i];}}
static double A[N][N],g[N];
static void row(const double*J,double b,double w){for(int i=0;i<N;i++){if(J[i]==0)continue;g[i]+=w*J[i]*b;for(int k=0;k<N;k++)A[i][k]+=w*J[i]*J[k];}}
// t: base ang acc3+w3 (0..5), base z acc,w (6,7), com xy acc2,w2 (8..11), foot0 acc6 w6 (12..23), foot1 (24..35), con0,con1 (36,37), mu(38), foot shrink(39), posture acc12 (40..51) w12 (52..63)
static double wl[12],tl[12];
static void solve1(const double*s,const double*t,double*tau,double*qdd,double*frc){
 memset(A,0,sizeof A);memset(g,0,sizeof g);double e[N];
 for(int i=0;i<3;i++){memset(e,0,sizeof e);e[3+i]=1;row(e,t[i],t[3+i]);}
 memset(e,0,sizeof e);e[2]=1;row(e,t[6],t[7]);
 for(int i=0;i<2;i++)row(CJ[i],t[8+i]-Ca[i],t[10+i]);
 for(int f=0;f<2;f++)for(int i=0;i<6;i++)row(FJ[f][i],t[12+12*f+i]-Fa[f][i],t[18+12*f+i]);
 for(int i=0;i<12;i++){A[6+i][6+i]+=t[52+i];g[6+i]+=t[52+i]*t[40+i];}
 for(int i=0;i<6;i++)A[i][i]+=1e-4;
 // contact rays G (N x nl)
 int nl=0;static double G[NL][N];static double ray[NL][3],cpx[NL],cpy[NL];int rf[NL];int id[NL];static const double cx[4]={.115,.115,-.115,-.115},cy[4]={.055,-.055,.055,-.055};
 for(int f=0;f<2;f++)if(t[36+f]>0)for(int c=0;c<4;c++){V l={cx[c]*t[39],cy[c]*t[39],0},r;mv(FR[f],l,r);
  for(int k=0;k<4;k++){double a=FR[f][0][0],b=FR[f][1][0],n=hypot(a,b)+1e-9;a/=n;b/=n;double mu=t[38]*.7071;double u=(k&1)?mu:-mu,v=(k&2)?mu:-mu;
   V F={a*u-b*v,b*u+a*v,1},T;cr(r,F,T);for(int i=0;i<N;i++){G[nl][i]=0;for(int q=0;q<3;q++)G[nl][i]+=FJ[f][q][i]*F[q]+FJ[f][3+q][i]*T[q];}
   memcpy(ray[nl],F,sizeof F);cpx[nl]=Fp[f][0]+r[0]-pdx;cpy[nl]=Fp[f][1]+r[1]-pdy;rf[nl]=f;id[nl]=f*16+c*4+k;nl++;}}
 // base rows: MM_b qdd + H_b - G_b l = 0, weight wb
 double wb[N],hh[N];for(int i=0;i<N;i++){wb[i]=i<3?4.:i<6?40.:wl[i-6];hh[i]=H[i]-(i<6?0:tl[i-6]);}
 double Bm[NL][N],hl[NL];
 for(int b=0;b<N;b++)if(wb[b]>0)row(MM[b],-hh[b],wb[b]);
 for(int l=0;l<nl;l++){for(int i=0;i<N;i++){double z=0;for(int b=0;b<N;b++)z+=wb[b]*MM[b][i]*G[l][b];Bm[l][i]=z;}}
 chol(N,&A[0][0],N);double x0[N];memcpy(x0,g,sizeof g);csol(N,&A[0][0],N,x0);
 static double Y[NL][N],Q[NL][NL];
 for(int l=0;l<nl;l++){memcpy(Y[l],Bm[l],sizeof Y[l]);csol(N,&A[0][0],N,Y[l]);}
 for(int l=0;l<nl;l++){double z=0;for(int b=0;b<N;b++)z+=wb[b]*G[l][b]*hh[b];for(int i=0;i<N;i++)z+=Bm[l][i]*x0[i];hl[l]=z;
  for(int k=0;k<nl;k++){double q=0;for(int b=0;b<N;b++)q+=wb[b]*G[l][b]*G[k][b];for(int i=0;i<N;i++)q-=Bm[l][i]*Y[k][i];Q[l][k]=q+wcop*(cpx[l]*cpx[k]+cpy[l]*cpy[k])+(l==k?2e-5:0);}}
 // NNLS active set
 double x[NL]={0};int P[NL]={0};for(int l=0;l<nl;l++)if(prevl[id[l]]>1e-6)P[l]=1;
 double L[NL*NL],z[NL];int ix[NL];int warm=1;
 for(int it=0;it<120;it++){
  int n=0;for(int l=0;l<nl;l++)if(P[l])ix[n++]=l;
  for(int i=0;i<n;i++){z[i]=hl[ix[i]];for(int k=0;k<=i;k++)L[i*NL+k]=Q[ix[i]][ix[k]];}
  chol(n,L,NL);csol(n,L,NL,z);
  int neg=0;for(int i=0;i<n;i++)if(z[i]<=0)neg=1;
  if(neg&&warm){for(int i=0;i<n;i++)if(z[i]<=0)P[ix[i]]=0;continue;}
  if(neg){double al=1;for(int i=0;i<n;i++)if(z[i]<=0){double a=x[ix[i]]/(x[ix[i]]-z[i]+1e-300);if(a<al)al=a;}
   for(int i=0;i<n;i++){int l=ix[i];x[l]+=al*(z[i]-x[l]);if(x[l]<=1e-9){x[l]=0;P[l]=0;}}continue;}
  warm=0;memset(x,0,sizeof x);for(int i=0;i<n;i++)x[ix[i]]=z[i];
  int bi=-1;double bg=1e-5;for(int l=0;l<nl;l++)if(!P[l]){double gr=hl[l];for(int k=0;k<nl;k++)gr-=Q[l][k]*x[k];if(gr>bg){bg=gr;bi=l;}}
  if(bi<0)break;P[bi]=1;
 }
 memset(prevl,0,sizeof prevl);for(int i=0;i<N;i++){qdd[i]=x0[i];for(int l=0;l<nl;l++)qdd[i]+=Y[l][i]*x[l];}
 for(int i=0;i<6;i++)frc[i]=0;for(int l=0;l<nl;l++){prevl[id[l]]=x[l];for(int i=0;i<3;i++)frc[3*rf[l]+i]+=x[l]*ray[l][i];}
 for(int i=0;i<12;i++){double u=H[6+i];for(int k=0;k<N;k++)u+=MM[6+i][k]*qdd[k];for(int l=0;l<nl;l++)u-=G[l][6+i]*x[l];tau[i]=u;}
}

void solve(const double*s,const double*t,const double*lim,const double*cop,double*tau,double*qdd,double*frc){
 for(int i=0;i<12;i++)wl[i]=0;pdx=cop[0];pdy=cop[1];wcop=cop[2];
 for(int it=0;it<4;it++){solve1(s,t,tau,qdd,frc);int c=0;
  for(int i=0;i<12;i++)if(wl[i]==0&&fabs(tau[i])>lim[i]*1.02){wl[i]=1.;tl[i]=tau[i]>0?lim[i]:-lim[i];c=1;}
  if(!c)break;}
}
