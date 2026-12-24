#include "../body_src/dyn.c"
#include <stdlib.h>
#include <stdio.h>
/* multiple-shooting DDP (gaps closed by forward pass). diag running cost Q about goal, R u^2, full terminal Qf, soft track limit. */
typedef struct{int T,m;const double*Q,*Qf,*goal;double R,xl,qx,ul;}P_;
static double cost(P_*p,const double*X,const double*U){double c=0;int m=p->m;for(int t=0;t<p->T;t++){const double*x=X+t*m;for(int i=0;i<m;i++){double e=x[i]-p->goal[i];c+=p->Q[i]*e*e;}double o=fabs(x[0])-p->xl;if(o>0)c+=p->qx*o*o;c+=p->R*U[t]*U[t];}
 const double*x=X+p->T*m;for(int i=0;i<m;i++)for(int j=0;j<m;j++)c+=(x[i]-p->goal[i])*p->Qf[i*m+j]*(x[j]-p->goal[j]);return isfinite(c)?c:1e300;}
int fddp(int T,double*X,double*U,const double*Q,double R,const double*Qf,const double*goal,double xl,double qx,double ul,int iters,double tol,double*Jout,double*gapout){
 int m=2*(N+1);P_ p={T,m,Q,Qf,goal,R,xl,qx,ul};size_t mm=m*m;
 double*A=malloc(8*mm*T),*B=malloc(8*m*T),*G=calloc(m*T,8),*k=malloc(8*T),*K=malloc(8*m*T),*Xn=malloc(8*m*(T+1)),*Un=malloc(8*T);
 double mu=1e-3,J=cost(&p,X,U),gap=0,rho=0;int it,stall=0;
 #define GAPS() {gap=0;for(int t=0;t<T;t++){double o[MX];dyn_step(X+t*m,U[t],o);for(int i=0;i<m;i++){G[t*m+i]=o[i]-X[(t+1)*m+i];gap+=fabs(G[t*m+i]);}}}
 GAPS();int re=1;
 for(it=0;it<iters;it++){
  if(re)dyn_linall(T,X,U,A,B);re=0;
  double Vx[MX],V[MX][MX];for(int i=0;i<m;i++){Vx[i]=0;for(int j=0;j<m;j++){V[i][j]=2*Qf[i*m+j];Vx[i]+=V[i][j]*(X[T*m+j]-goal[j]);}}
  int ok=1;
  for(int t=T-1;t>=0;t--){double*At=A+t*mm,*Bt=B+t*m,*x=X+t*m,v[MX],VA[MX][MX],VB[MX];
   for(int i=0;i<m;i++){v[i]=Vx[i];for(int j=0;j<m;j++)v[i]+=V[i][j]*G[t*m+j];}
   for(int i=0;i<m;i++){VB[i]=0;for(int j=0;j<m;j++)VB[i]+=V[i][j]*Bt[j];for(int j=0;j<m;j++)VA[i][j]=0;for(int l=0;l<m;l++)for(int j=0;j<m;j++)VA[i][j]+=V[i][l]*At[l*m+j];}
   double Qu=2*R*U[t],Quu=2*R,Qux[MX],Kt[MX],kt;for(int i=0;i<m;i++){Qu+=Bt[i]*v[i];Quu+=Bt[i]*VB[i];}
   for(int j=0;j<m;j++){Qux[j]=0;for(int i=0;i<m;i++)Qux[j]+=Bt[i]*VA[i][j];}
   double q=Quu+mu;if(!(q>0)||!isfinite(q)){ok=0;break;}
   kt=-Qu/q;for(int j=0;j<m;j++)Kt[j]=-Qux[j]/q;
   if(kt<-ul-U[t]){kt=-ul-U[t];memset(Kt,0,sizeof Kt);}else if(kt>ul-U[t]){kt=ul-U[t];memset(Kt,0,sizeof Kt);}
   k[t]=kt;memcpy(K+t*m,Kt,8*m);
   double nx[MX],nV[MX][MX],ov=fabs(x[0])-xl;
   for(int i=0;i<m;i++){nx[i]=2*Q[i]*(x[i]-goal[i]);for(int l=0;l<m;l++)nx[i]+=At[l*m+i]*v[l];nx[i]+=Kt[i]*Quu*kt+Kt[i]*Qu+Qux[i]*kt;}
   if(ov>0)nx[0]+=2*qx*ov*(x[0]>0?1:-1);
   for(int i=0;i<m;i++){for(int j=0;j<m;j++)nV[i][j]=0;for(int l=0;l<m;l++){double c=At[l*m+i];for(int j=0;j<m;j++)nV[i][j]+=c*VA[l][j];}for(int j=0;j<m;j++)nV[i][j]+=Quu*Kt[i]*Kt[j]+Kt[i]*Qux[j]+Qux[i]*Kt[j];nV[i][i]+=2*Q[i];}
   if(ov>0)nV[0][0]+=2*qx;
   for(int i=0;i<m;i++){Vx[i]=nx[i];for(int j=0;j<m;j++)V[i][j]=.5*(nV[i][j]+nV[j][i]);}
  }
  int acc=0;double Jn=0,al=1;
  if(ok){
   if(gap>1e-9)rho=100;
   for(int ls=0;ls<10;ls++,al*=.5){memcpy(Xn,X,8*m);
    for(int t=0;t<T;t++){double u=U[t]+al*k[t];for(int i=0;i<m;i++)u+=K[t*m+i]*(Xn[t*m+i]-X[t*m+i]);if(!(u<ul))u=ul;if(u<-ul)u=-ul;Un[t]=u;dyn_step(Xn+t*m,u,Xn+(t+1)*m);
     if(gap>1e-9)for(int i=0;i<m;i++)Xn[(t+1)*m+i]-=(1-al)*G[t*m+i];}
    Jn=cost(&p,Xn,Un);double g2=(1-al)*gap;
    if(Jn+rho*g2<J+rho*gap-1e-12){acc=1;break;}}
  }
  if(acc){double d=(J+rho*gap-Jn-rho*(1-al)*gap)/(fabs(J)+1e-9);memcpy(X,Xn,8*m*(T+1));memcpy(U,Un,8*T);J=Jn;GAPS();re=1;if(al>.4)mu=fmax(mu/5,1e-9);else if(al<.05)mu*=3;
   stall=d<tol?stall+1:0;if(stall>=4&&gap<1e-6)break;}
  else{mu=fmax(mu*6,1e-6);if(mu>1e7)break;}
 }
 *Jout=J;*gapout=gap;free(A);free(B);free(G);free(k);free(K);free(Xn);free(Un);return it;}
