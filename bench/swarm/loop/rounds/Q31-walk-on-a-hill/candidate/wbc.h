/* Rigid-body model and torque solver of Q03's walker (its wbc.c). Changed here: memory is per thread, so that many bodies can run side by
   side; the solver's own weights come in with the request; and foresee() was added. */
#include <math.h>
#include <string.h>
#define PER static _Thread_local
#define NV 18
#define MX 42
typedef double V3[3];
PER double R[13][9],O[13][3],C[13][3],W[13][3],VO[13][3],AL[13][3],AO[13][3],AX[13][3];
PER double qd18[NV],M[NV][NV],h[NV],Iw[13][9];
PER double mass[13],com_l[13][3],inr[13][3],mtot;
static const double arm=0.08,damp=1.8;
static const double lim[12]={90,140,180,180,110,80,90,140,180,180,110,80};
static int par(int i){return (i==1||i==7)?0:i-1;}
static const int axt[7]={0,2,0,1,1,1,0};
static void cr(const double*a,const double*b,double*c){c[0]=a[1]*b[2]-a[2]*b[1];c[1]=a[2]*b[0]-a[0]*b[2];c[2]=a[0]*b[1]-a[1]*b[0];}
static void mv(const double*m,const double*v,double*o){for(int i=0;i<3;i++)o[i]=m[3*i]*v[0]+m[3*i+1]*v[1]+m[3*i+2]*v[2];}
static void mm(const double*a,const double*b,double*o){for(int i=0;i<3;i++)for(int j=0;j<3;j++)o[3*i+j]=a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];}
static void rot(int ax,double t,double*r){double c=cos(t),s=sin(t);memset(r,0,72);
 if(ax==0){r[0]=1;r[4]=c;r[5]=-s;r[7]=s;r[8]=c;}else if(ax==1){r[4]=1;r[0]=c;r[2]=s;r[6]=-s;r[8]=c;}else{r[8]=1;r[0]=c;r[1]=-s;r[3]=s;r[4]=c;}}
/* params: mtrunk, trunk com x,z, Ixx,Iyy,Izz, hipdrop */
PER double hipdrop=0.06;
static int anc(int b,int dof){/*dof 6..17 -> joint body*/int j=dof-5;if(b==0)return 0;if(b<=6)return j<=b;return j>=7&&j<=b;}
static void jac(int b,const double*p,double J[3][NV],double Jw[3][NV]){
 memset(J,0,sizeof(double)*3*NV);memset(Jw,0,sizeof(double)*3*NV);
 double r[3]={p[0]-O[0][0],p[1]-O[0][1],p[2]-O[0][2]};
 for(int i=0;i<3;i++){J[i][i]=1;Jw[i][3+i]=1;}
 J[0][4]=r[2];J[0][5]=-r[1];J[1][3]=-r[2];J[1][5]=r[0];J[2][3]=r[1];J[2][4]=-r[0];
 for(int d=6;d<18;d++)if(anc(b,d)){int k=d-5;double rr[3]={p[0]-O[k][0],p[1]-O[k][1],p[2]-O[k][2]},c[3];cr(AX[k],rr,c);
  for(int i=0;i<3;i++){J[i][d]=c[i];Jw[i][d]=AX[k][i];}}}
static void ptva(int b,const double*p,double*v,double*a){double r[3]={p[0]-O[b][0],p[1]-O[b][1],p[2]-O[b][2]},t[3],u[3],w[3];
 cr(W[b],r,t);for(int i=0;i<3;i++)v[i]=VO[b][i]+t[i];cr(W[b],t,u);cr(AL[b],r,w);for(int i=0;i<3;i++)a[i]=AO[b][i]+u[i]+w[i];}
/* out: com3, comv3, H about origin(world) 3, mtot, then per foot: sole3, vel3, R9, w3 (18 each) */
static void wbc_update(const double*s,const double*pr,double*out){
 mass[0]=pr[0];com_l[0][0]=pr[1];com_l[0][1]=0;com_l[0][2]=pr[2];inr[0][0]=pr[3];inr[0][1]=pr[4];inr[0][2]=pr[5];hipdrop=pr[6];
 for(int l=0;l<2;l++){int b=1+6*l;for(int k=0;k<6;k++){mass[b+k]=0;for(int i=0;i<3;i++)com_l[b+k][i]=inr[b+k][i]=0;}
  mass[b+2]=4.5;com_l[b+2][2]=-0.2;inr[b+2][0]=inr[b+2][1]=0.065;inr[b+2][2]=0.009;
  mass[b+3]=3;com_l[b+3][2]=-0.2;inr[b+3][0]=inr[b+3][1]=0.042;inr[b+3][2]=0.004;
  mass[b+5]=1.2;com_l[b+5][0]=0.035;com_l[b+5][2]=-0.035;inr[b+5][0]=0.0015;inr[b+5][1]=0.0055;inr[b+5][2]=0.0065;}
 double a[9],b[9],c[9],t[9];rot(2,s[8],a);rot(1,s[7],b);rot(0,s[6],c);mm(a,b,t);mm(t,c,R[0]);
 for(int i=0;i<3;i++){O[0][i]=s[i];VO[0][i]=s[3+i];AL[0][i]=AO[0][i]=0;qd18[i]=s[3+i];}
 mv(R[0],s+9,W[0]);for(int i=0;i<3;i++)qd18[3+i]=W[0][i];
 for(int i=0;i<12;i++)qd18[6+i]=s[24+i];
 for(int k=1;k<13;k++){int p=par(k),l=k>6,j=(k-1)%6+1;double off[3]={0,0,0};
  if(j==1){off[1]=l?-0.105:0.105;off[2]=-hipdrop;}else if(j==4||j==5)off[2]=-0.4;
  double r[3],x[3],y[3],z[3];mv(R[p],off,r);cr(W[p],r,x);cr(W[p],x,y);cr(AL[p],r,z);
  for(int i=0;i<3;i++){O[k][i]=O[p][i]+r[i];VO[k][i]=VO[p][i]+x[i];AO[k][i]=AO[p][i]+y[i]+z[i];}
  for(int i=0;i<3;i++)AX[k][i]=R[p][3*i+axt[j]];
  rot(axt[j],s[12+k-1],a);mm(R[p],a,R[k]);double qd=s[24+k-1],aq[3]={AX[k][0]*qd,AX[k][1]*qd,AX[k][2]*qd};cr(W[p],aq,x);
  for(int i=0;i<3;i++){W[k][i]=W[p][i]+aq[i];AL[k][i]=AL[p][i]+x[i];}}
 memset(M,0,sizeof M);memset(h,0,sizeof h);mtot=0;double cm[3]={0},cv[3]={0},H[3]={0};
 for(int k=0;k<13;k++){if(mass[k]==0)continue;double r[3];mv(R[k],com_l[k],r);for(int i=0;i<3;i++)C[k][i]=O[k][i]+r[i];
  for(int i=0;i<3;i++)for(int j=0;j<3;j++)Iw[k][3*i+j]=R[k][3*i]*inr[k][0]*R[k][3*j]+R[k][3*i+1]*inr[k][1]*R[k][3*j+1]+R[k][3*i+2]*inr[k][2]*R[k][3*j+2];
  double v[3],ac[3],J[3][NV],Jw[3][NV],IJ[3][NV];ptva(k,C[k],v,ac);jac(k,C[k],J,Jw);double m=mass[k];mtot+=m;
  double Lw[3],g[3],n[3],x[3];mv(Iw[k],W[k],Lw);cr(W[k],Lw,g);mv(Iw[k],AL[k],n);cr(C[k],v,x);
  for(int i=0;i<3;i++){cm[i]+=m*C[k][i];cv[i]+=m*v[i];H[i]+=m*x[i]+Lw[i];n[i]+=g[i];}
  for(int i=0;i<3;i++)for(int d=0;d<NV;d++)IJ[i][d]=Iw[k][3*i]*Jw[0][d]+Iw[k][3*i+1]*Jw[1][d]+Iw[k][3*i+2]*Jw[2][d];
  double f[3]={m*ac[0],m*ac[1],m*(ac[2]+9.81)};
  for(int d=0;d<NV;d++){for(int e=0;e<NV;e++)M[d][e]+=m*(J[0][d]*J[0][e]+J[1][d]*J[1][e]+J[2][d]*J[2][e])+Jw[0][d]*IJ[0][e]+Jw[1][d]*IJ[1][e]+Jw[2][d]*IJ[2][e];
   h[d]+=J[0][d]*f[0]+J[1][d]*f[1]+J[2][d]*f[2]+Jw[0][d]*n[0]+Jw[1][d]*n[1]+Jw[2][d]*n[2];}}
 for(int d=6;d<18;d++){M[d][d]+=arm;h[d]+=damp*qd18[d];}
 for(int i=0;i<3;i++){out[i]=cm[i]/mtot;out[3+i]=cv[i]/mtot;out[6+i]=H[i];}out[9]=mtot;
 for(int l=0;l<2;l++){int f=6+6*l;double*o=out+10+18*l,off[3]={0,0,-0.06},r[3],ac[3];mv(R[f],off,r);for(int i=0;i<3;i++)o[i]=O[f][i]+r[i];ptva(f,o,o+3,ac);
  for(int i=0;i<9;i++)o[6+i]=R[f][i];for(int i=0;i<3;i++)o[15+i]=W[f][i];}
}
PER double P[MX][MX],g_[MX];PER int n;
static void addrow(const double*a,double b,double w){int id[MX],c=0;for(int i=0;i<n;i++)if(a[i]!=0)id[c++]=i;
 for(int i=0;i<c;i++){double x=w*a[id[i]];g_[id[i]]+=x*b;for(int j=0;j<=i;j++)P[id[i]][id[j]]+=x*a[id[j]];}}
static int chol(double A[MX][MX],double*b){PER double L[MX][MX];
 for(int i=0;i<n;i++)for(int j=0;j<=i;j++){double s=A[i][j];for(int k=0;k<j;k++)s-=L[i][k]*L[j][k];if(i==j){if(s<=1e-14)return 0;L[i][i]=sqrt(s);}else L[i][j]=s/L[j][j];}
 for(int i=0;i<n;i++){double s=b[i];for(int k=0;k<i;k++)s-=L[i][k]*b[k];b[i]=s/L[i][i];}
 for(int i=n-1;i>=0;i--){double s=b[i];for(int k=i+1;k<n;k++)s-=L[k][i]*b[k];b[i]=s/L[i][i];}return 1;}
#define FS 50.0
/* ref: 36 price of joint acceleration, 37 of contact force; 0 contactL,1 contactR, 2-4 trunk ang acc world, 5 pelvis z acc, 6,7 cop xy, 8 mu, 9 swing foot(-1,0,1),
 10-12 swing lin acc,13-15 swing ang acc, 16-17 knee tau gain L,R, 18.. weights: 18 wori 19 wz 20 wswing 21 wcop 22 wsworient
 23 fz scale limit for foot L,24 R (max total N), 25 wfoot stance, 26 stance damping, 27 cop toe x,28 heel,29 half y, 30 yaw weight
 out: tau12, qdd18, fz L,R , iters */
PER unsigned char wa[100];PER int wkey=-1;
static void wbc_forget(void){memset(wa,0,sizeof wa);wkey=-1;}
static int wbc_solve(const double*rf,double*out){
 int foot[2]={0,0},nf=0;for(int l=0;l<2;l++)if(rf[l]>0.5)foot[nf++]=l;n=18+12*nf;
 memset(P,0,sizeof P);memset(g_,0,sizeof g_);
 PER double B[60][MX];PER double bb[60];double a[MX];double J[3][NV],Jw[3][NV],v[3],ac[3];
 for(int i=0;i<18;i++)P[i][i]+=i<6?1e-6:rf[36];for(int i=18;i<n;i++)P[i][i]+=rf[37];
 PER double D[18][MX];memset(D,0,sizeof D);
 for(int d=0;d<18;d++)for(int e=0;e<18;e++)D[d][e]=M[d][e];
 double mom[2][MX];memset(mom,0,sizeof mom);double cz[2][4][3];
 for(int k=0;k<nf;k++){int l=foot[k],f=6+6*l;
  for(int c=0;c<4;c++){double lo[3]={c&1?rf[27]:rf[28],c&2?rf[29]:-rf[29],-0.06},r[3],p[3];mv(R[f],lo,r);for(int i=0;i<3;i++)p[i]=O[f][i]+r[i];
   jac(f,p,J,Jw);int o=18+12*k+3*c;for(int d=0;d<18;d++)for(int i=0;i<3;i++)D[d][o+i]=-FS*J[i][d];
   double rx=p[0]-rf[6],ry=p[1]-rf[7],rz=p[2];
   mom[0][o+2]=ry*FS;mom[0][o+1]=-rz*FS;mom[1][o]=rz*FS;mom[1][o+2]=-rx*FS;for(int i=0;i<3;i++)cz[k][c][i]=p[i];}
  double lo[3]={0,0,-0.06},r[3],p[3];mv(R[f],lo,r);for(int i=0;i<3;i++)p[i]=O[f][i]+r[i];jac(f,p,J,Jw);ptva(f,p,v,ac);
  for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,J[i],sizeof(double)*18);addrow(a,-ac[i]-rf[26]*v[i],rf[25]);
   memset(a,0,sizeof a);memcpy(a,Jw[i],sizeof(double)*18);addrow(a,-AL[f][i]-rf[26]*W[f][i],rf[25]*0.1);}}
 for(int i=0;i<6;i++)addrow(D[i],-h[i],1e3);
 for(int i=0;i<3;i++){memset(a,0,sizeof a);a[3+i]=1;addrow(a,rf[2+i],i==2?rf[30]:rf[18]);}
 memset(a,0,sizeof a);for(int i=0;i<18;i++)a[i]=M[2][i]/mtot;addrow(a,rf[5]-h[2]/mtot+9.81,rf[19]);
 if(nf)for(int i=0;i<2;i++){for(int j=0;j<n;j++)mom[i][j]*=0.1;addrow(mom[i],0,rf[21]);}
 /* rf 40: 1 + a second foot in the air, or 0; 41-46 its accelerations */
 for(int two=0;two<2;two++){int sw=two?(int)rf[40]-1:(int)rf[9];const double*ac_=two?rf+41:rf+10;if(sw<0)continue;int f=6+6*sw;double lo[3]={0,0,-0.06},r[3],p[3];mv(R[f],lo,r);for(int i=0;i<3;i++)p[i]=O[f][i]+r[i];jac(f,p,J,Jw);ptva(f,p,v,ac);
  for(int i=0;i<3;i++){memset(a,0,sizeof a);memcpy(a,J[i],sizeof(double)*18);addrow(a,ac_[i]-ac[i],i==2?rf[32]:rf[20]);
   memset(a,0,sizeof a);memcpy(a,Jw[i],sizeof(double)*18);addrow(a,ac_[3+i]-AL[f][i],rf[22]);}}
 /* inequality rows B x <= bb */
 int m=0;memset(B,0,sizeof B);
 for(int j=0;j<12;j++){double L=lim[j]*0.99;if(j==3)L/=rf[16];if(j==9)L/=rf[17];
  for(int s=0;s<2;s++){double sg=s?-1:1;for(int i=0;i<n;i++)B[m][i]=sg*D[6+j][i]*0.05;bb[m]=(L-sg*h[6+j])*0.05;m++;}}
 for(int l=0;l<2;l++){int d=9+6*l;B[m][d]=-1;bb[m]=-(rf[31+2*l]);m++;}
 int mt=m;
 PER double S[MX][MX],gs[MX];double x[MX]={0},xn[MX];PER unsigned char act[100];PER double F[40][MX];int nfr=0;memset(F,0,sizeof F);
 int key=n*10+foot[0];
 /* rf 38, 39: rise of the ground per metre along x and y. up: two directions along the ground and its normal */
 double up[3][3]={{1,0,rf[38]},{0,1,rf[39]},{0,0,0}},len=sqrt(1+rf[38]*rf[38]);up[0][0]/=len;up[0][2]/=len;up[2][0]=-rf[38];up[2][1]=-rf[39];up[2][2]=1;len=sqrt(1+rf[38]*rf[38]+rf[39]*rf[39]);for(int i=0;i<3;i++)up[2][i]/=len;cr(up[2],up[0],up[1]);
 for(int k=0;k<nf;k++)for(int c=0;c<4;c++){int o=18+12*k+3*c;for(int i=0;i<3;i++)F[nfr][o+i]=-up[2][i];nfr++;for(int s=0;s<4;s++){for(int i=0;i<3;i++)F[nfr][o+i]=((s&1)?-1:1)*up[s>>1][i]-rf[8]*up[2][i];nfr++;}}
 memcpy(S,P,sizeof P);memcpy(gs,g_,sizeof gs);if(key!=wkey)memset(wa,0,sizeof wa);wkey=key;memcpy(act,wa,sizeof act);int it;double fbest=1e300;
 for(it=0;it<16;it++){memcpy(P,S,sizeof P);memcpy(g_,gs,sizeof gs);
  for(int i=0;i<mt;i++)if(act[i])addrow(B[i],bb[i],i<24?300:3);
  for(int i=0;i<nfr;i++)if(act[60+i])addrow(F[i],0,1e3);
  memcpy(xn,g_,sizeof xn);if(!chol(P,xn))return -1;
  double al=1,xt[MX],f=0;unsigned char na[100];
  for(int ls=0;ls<6;ls++){f=0;for(int i=0;i<n;i++)xt[i]=x[i]+al*(xn[i]-x[i]);
   for(int i=0;i<n;i++){double r=0.5*S[i][i]*xt[i]-gs[i];for(int j=0;j<i;j++)r+=S[i][j]*xt[j];f+=r*xt[i];}
   for(int i=0;i<mt;i++){double s=-bb[i];for(int j=0;j<n;j++)s+=B[i][j]*xt[j];na[i]=s>0;if(s>0)f+=0.5*(i<24?300:3)*s*s;}
   for(int i=0;i<nfr;i++){double s=0;for(int j=18;j<n;j++)s+=F[i][j]*xt[j];na[60+i]=s>0;if(s>0)f+=0.5e3*s*s;}
   if(it==0||f<fbest)break;al*=0.5;}
  int ch=0;for(int i=0;i<mt;i++)ch+=na[i]!=act[i];for(int i=0;i<nfr;i++)ch+=na[60+i]!=act[60+i];
  double df=fbest-f;fbest=f;memcpy(x,xt,sizeof x);memcpy(act,na,sizeof act);if((!ch&&al==1)||(it>2&&df<1e-7*fabs(f)))break;}
 memcpy(wa,act,sizeof wa);
 for(int j=0;j<12;j++){double t=h[6+j];for(int i=0;i<n;i++)t+=D[6+j][i]*x[i];out[j]=t;}
 for(int i=0;i<18;i++)out[12+i]=x[i];out[30]=out[31]=0;double px=0,py=0,fz=1e-6;
 for(int k=0;k<nf;k++)for(int c=0;c<4;c++){double z=x[18+12*k+3*c+2]*FS;out[30+foot[k]]+=z;px+=z*cz[k][c][0];py+=z*cz[k][c][1];fz+=z;}
 out[32]=it;out[33]=px/fz;out[34]=py/fz;return it;}
