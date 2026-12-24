/* Swing-up tracker + balancer + down-settler + model predictor. State order: x, th_abs[N], v, w_abs[N]. */
#include "dyn.c"
#include <stdio.h>
#include <stdlib.h>
static int T; static double *X,*U,*K,Kf[MX],Kd[MX],W[MX]; static int phase=-2; static int lost=0;
int load(const char*f){FILE*p=fopen(f,"rb");double h[9];if(!p)return -1;
 if(fread(h,8,9,p)!=9)return -2;int n=h[0];T=h[1];double A[MN],B[MN*MN],L[MN];
 if(fread(A,8,n,p)!=(size_t)n||fread(B,8,n*n,p)!=(size_t)(n*n)||fread(L,8,n,p)!=(size_t)n)return -3;
 dyn_init(n,h[2],(int)h[3],h[4],h[5],h[6],h[7],A,B,L);int m=2*n+2;
 X=malloc(8*m*T);U=malloc(8*T);K=malloc(8*m*T);
 size_t g=fread(X,8,m*T,p)+fread(U,8,T,p)+fread(K,8,m*T,p)+fread(Kf,8,m,p)+fread(Kd,8,m,p);fclose(p);return g==(size_t)(2*m*T+T+2*m)?0:-4;}
static double wr(double a){return remainder(a,2*M_PI);}
static double err(const double*s,const double*r,double*e){double d=0;int m=2*N+2;
 for(int i=0;i<m;i++){e[i]=s[i]-(r?r[i]:0);if(i>=1&&i<=N)e[i]=wr(e[i]);
  double w=i==0?1:i<=N?4:i==N+1?.1:.05;d+=w*e[i]*e[i];}return d;}
static double sat(double u){return u>1?1:u<-1?-1:u;}
/* phase: 0..T-1 track, T = balance, -1 = settle hanging */
static double pol(int*ph,int*ls,const double*s){int m=2*N+2;double e[MX],u;
 if(*ph==-1){double r[MX]={0};for(int i=1;i<=N;i++)r[i]=M_PI;double d=err(s,r,e);
  if(d<2e-3*N)*ph=0;else{u=0;for(int i=0;i<m;i++)u-=Kd[i]*e[i];return sat(u);}}
 int p=*ph;double d=err(s,p<T?X+p*m:0,e);*ls=d>2.0*N?*ls+1:0;
 if(*ls>25){*ph=-1;*ls=0;return pol(ph,ls,s);}
 u=p<T?U[p]:0;const double*k=p<T?K+p*m:Kf;for(int i=0;i<m;i++)u-=k[i]*e[i];if(p<T)(*ph)++;return sat(u);}
/* first call after a (re)start: resume at the nearest reference point, clock t preferred */
int locate(int t,const double*s){double e[MX];int m=2*N+2,b=t<T?t:T;double d=err(s,b<T?X+b*m:0,e);
 if(d>.05*N){for(int p=0;p<=T;p++){double q=err(s,p<T?X+p*m:0,e);if(q<d-1e-3){d=q;b=p;}}if(d>2.0*N)b=-1;}
 phase=b;lost=0;return b;}
static int last=0;
double act(int t,const double*s){if(phase==-2)locate(t,s);
 else if(phase>=0&&t>last+1){phase+=t-last-1;if(phase>T)phase=T;} /* ticks skipped while a bet was open */
 last=t;return pol(&phase,&lost,s);}
int get_phase(void){return phase;}
/* predict h ticks after s. first action u0; mode 0: policy continues each tick, 1: zero for the rest, 2: hold u0. gain sgn */
void predict(const double*s,double u0,int h,int mode,double*o){int ph=phase,ls=lost,m=2*N+2;double q[MX];memcpy(q,s,m*8);
 for(int i=0;i<h;i++){double u=i==0?u0:mode==0?pol(&ph,&ls,q):mode==1?0:u0;dyn_step(q,u,o);memcpy(q,o,m*8);}}
