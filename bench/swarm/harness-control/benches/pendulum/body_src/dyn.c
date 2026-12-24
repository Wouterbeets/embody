/* Cart + N-link chain, absolute angles. params: N, dt, substeps, maxF, d0, dj, Mtot, a[N], b[N*N], len[N] */
#include <math.h>
#include <string.h>
#define MN 10
#define MX (2*(MN+1))
static int N; static double dt, F, d0, dj, Mt, a[MN], b[MN][MN], len[MN], g=9.81; static int sub;
void dyn_init(int n,double dt_,int sub_,double F_,double d0_,double dj_,double Mt_,const double*a_,const double*b_,const double*l_){
 N=n;dt=dt_;sub=sub_;F=F_;d0=d0_;dj=dj_;Mt=Mt_;
 for(int i=0;i<n;i++){a[i]=a_[i];len[i]=l_[i];for(int j=0;j<n;j++)b[i][j]=b_[i*n+j];}
}
/* state: x, th_1..N (absolute), v, w_1..N (absolute rates) */
static void deriv(const double*s,double u,double*o){
 int n=N+1;const double*th=s+1,*w=s+n+1;double v=s[n];
 double A[MN+1][MN+2],sn[MN],cs[MN];
 for(int i=0;i<N;i++){sn[i]=sin(th[i]);cs[i]=cos(th[i]);}
 A[0][0]=Mt;A[0][n]=F*u-d0*v;
 for(int i=0;i<N;i++){
  A[0][i+1]=A[i+1][0]=a[i]*cs[i];A[0][n]+=a[i]*sn[i]*w[i]*w[i];
  double q=w[i]-(i?w[i-1]:0),r=a[i]*g*sn[i]-dj*q;
  if(i+1<N)r+=dj*(w[i+1]-w[i]);
  for(int j=0;j<N;j++){A[i+1][j+1]=b[i][j]*(cs[i]*cs[j]+sn[i]*sn[j]);r-=b[i][j]*(sn[i]*cs[j]-cs[i]*sn[j])*w[j]*w[j];}
  A[i+1][n]=r;
 }
 for(int k=0;k<n;k++)for(int i=k+1;i<n;i++){double f=A[i][k]/A[k][k];for(int j=k;j<=n;j++)A[i][j]-=f*A[k][j];}
 for(int i=n-1;i>=0;i--){double r=A[i][n];for(int j=i+1;j<n;j++)r-=A[i][j]*o[n+j];o[n+i]=r/A[i][i];}
 for(int i=0;i<n;i++)o[i]=s[n+i];
}
void dyn_step(const double*s0,double u,double*out){
 int m=2*(N+1);double s[MX],t[MX],k1[MX],k2[MX],k3[MX],k4[MX];memcpy(s,s0,m*8);
 if(u>1)u=1;if(u<-1)u=-1;
 for(int q=0;q<sub;q++){
  deriv(s,u,k1);for(int i=0;i<m;i++)t[i]=s[i]+.5*dt*k1[i];
  deriv(t,u,k2);for(int i=0;i<m;i++)t[i]=s[i]+.5*dt*k2[i];
  deriv(t,u,k3);for(int i=0;i<m;i++)t[i]=s[i]+dt*k3[i];
  deriv(t,u,k4);for(int i=0;i<m;i++)s[i]+=dt/6*(k1[i]+2*k2[i]+2*k3[i]+k4[i]);
 }
 memcpy(out,s,m*8);
}
void dyn_lin(const double*s,double u,double*A,double*B){
 int m=2*(N+1);double p[MX],o1[MX],o2[MX],e=1e-5;
 for(int j=0;j<m;j++){memcpy(p,s,m*8);p[j]+=e;dyn_step(p,u,o1);p[j]-=2*e;dyn_step(p,u,o2);for(int i=0;i<m;i++)A[i*m+j]=(o1[i]-o2[i])/(2*e);}
 double uu=u>1-e?1-e:(u<e-1?e-1:u);
 dyn_step(s,uu+e,o1);dyn_step(s,uu-e,o2);for(int i=0;i<m;i++)B[i]=(o1[i]-o2[i])/(2*e);
}
void dyn_linall(int T,const double*X,const double*U,double*A,double*B){int m=2*(N+1);for(int t=0;t<T;t++)dyn_lin(X+t*m,U[t],A+t*m*m,B+t*m);}
/* closed-loop rollout u = U + alpha*k + K(x-X), clipped at ulim */
void dyn_roll(int T,const double*x0,const double*X,const double*U,const double*k,const double*K,double alpha,double ulim,double*Xo,double*Uo){
 int m=2*(N+1);memcpy(Xo,x0,m*8);
 for(int t=0;t<T;t++){double u=U[t]+alpha*k[t];for(int i=0;i<m;i++)u+=K[t*m+i]*(Xo[t*m+i]-X[t*m+i]);
  if(!(u<ulim))u=ulim;if(u<-ulim)u=-ulim;Uo[t]=u;dyn_step(Xo+t*m,u,Xo+(t+1)*m);}
}
double tipz(const double*s){double z=0;for(int i=0;i<N;i++)z+=len[i]*cos(s[1+i]);return z;}
