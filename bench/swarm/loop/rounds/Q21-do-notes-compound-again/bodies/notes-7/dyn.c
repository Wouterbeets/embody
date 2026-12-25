#include <math.h>
#include <string.h>
typedef double D;
static void mm(const D*a,const D*b,D*c){for(int i=0;i<3;i++)for(int j=0;j<3;j++)c[3*i+j]=a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];}
static void mv(const D*a,const D*b,D*c){for(int i=0;i<3;i++)c[i]=a[3*i]*b[0]+a[3*i+1]*b[1]+a[3*i+2]*b[2];}
static void cr(const D*a,const D*b,D*c){c[0]=a[1]*b[2]-a[2]*b[1];c[1]=a[2]*b[0]-a[0]*b[2];c[2]=a[0]*b[1]-a[1]*b[0];}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);
 if(ax==0){R[0]=1;R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}
 else if(ax==1){R[4]=1;R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}
 else {R[8]=1;R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
#define N 18
static D g_M[N*N],g_h[N],g_com[3],g_L[3],g_P[3],g_m;
/* add a body: com c, rot R, vel, om, bias acc a, al, set of joints */
static void add(D m,const D*Ib,const D*R,const D*c,const D*v,const D*w,const D*a,const D*al,const D*pb,int nj,const int*ji,D ax[][3],D an[][3]){
 D Jv[3][N],Jw[3][N];memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);
 D r[3]={c[0]-pb[0],c[1]-pb[1],c[2]-pb[2]};
 for(int k=0;k<3;k++){Jv[k][k]=1;Jw[k][3+k]=1;D e[3]={0,0,0},x[3];e[k]=1;cr(e,r,x);for(int i=0;i<3;i++)Jv[i][3+k]=x[i];}
 for(int j=0;j<nj;j++){D d[3]={c[0]-an[j][0],c[1]-an[j][1],c[2]-an[j][2]},x[3];cr(ax[j],d,x);for(int i=0;i<3;i++){Jv[i][6+ji[j]]=x[i];Jw[i][6+ji[j]]=ax[j][i];}}
 D I[9],t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=R[3*i+j]*Ib[j];
 for(int i=0;i<3;i++)for(int j=0;j<3;j++)I[3*i+j]=t[3*i]*R[3*j]+t[3*i+1]*R[3*j+1]+t[3*i+2]*R[3*j+2];
 D IJ[3][N];for(int i=0;i<3;i++)for(int j=0;j<N;j++)IJ[i][j]=I[3*i]*Jw[0][j]+I[3*i+1]*Jw[1][j]+I[3*i+2]*Jw[2][j];
 D Iw[3],Ia[3],wIw[3],F[3],T[3];mv(I,w,Iw);mv(I,al,Ia);cr(w,Iw,wIw);
 for(int i=0;i<3;i++){F[i]=m*(a[i]+(i==2?9.81:0));T[i]=Ia[i]+wIw[i];}
 for(int i=0;i<N;i++){for(int j=0;j<N;j++){D s=0;for(int k=0;k<3;k++)s+=m*Jv[k][i]*Jv[k][j]+Jw[k][i]*IJ[k][j];g_M[N*i+j]+=s;}
  for(int k=0;k<3;k++)g_h[i]+=Jv[k][i]*F[k]+Jw[k][i]*T[k];}
 D mvv[3]={m*v[0],m*v[1],m*v[2]},x[3];cr(c,mvv,x);
 for(int i=0;i<3;i++){g_com[i]+=m*c[i];g_P[i]+=mvv[i];g_L[i]+=x[i]+Iw[i];}g_m+=m;}
/* in: pb3 vb3 R9(world<-body) w3(world) q12 dq12 ; par: mtrunk, com3, I3 */
void dyn(const D*pb,const D*vb,const D*Rb,const D*wb,const D*q,const D*dq,const D*par,
 D*M,D*h,D*com,D*L,D*P,D*mt,D*fp,D*fR,D*fJ,D*fa,D*fv,D*hipp){
 memset(g_M,0,sizeof g_M);memset(g_h,0,sizeof g_h);for(int i=0;i<3;i++)g_com[i]=g_L[i]=g_P[i]=0;g_m=0;
 D z3[3]={0,0,0};
 {D c[3],r[3],v[3],a[3],x[3];mv(Rb,par+1,r);for(int i=0;i<3;i++)c[i]=pb[i]+r[i];cr(wb,r,x);for(int i=0;i<3;i++)v[i]=vb[i]+x[i];cr(wb,x,a);
 add(par[0],par+4,Rb,c,v,wb,a,z3,pb,0,0,0,0);}
 static const int axs[6]={2,0,1,1,1,0};
 for(int s=0;s<2;s++){
  D R[9],p[3],v[3],a[3],w[3],al[3],ax[6][3],an[6][3];int ji[6];
  memcpy(R,Rb,72);D off[3]={0,s?-0.105:0.105,-0.06},r[3],x[3],y[3];mv(R,off,r);cr(wb,r,x);cr(wb,x,y);
  for(int i=0;i<3;i++){p[i]=pb[i]+r[i];v[i]=vb[i]+x[i];a[i]=y[i];w[i]=wb[i];al[i]=0;hipp[3*s+i]=p[i];}
  for(int j=0;j<6;j++){
   int k=6*s+j;ji[j]=k;
   for(int i=0;i<3;i++){ax[j][i]=R[3*i+axs[j]];an[j][i]=p[i];}
   D d[3]={ax[j][0]*dq[k],ax[j][1]*dq[k],ax[j][2]*dq[k]};cr(w,d,x);
   for(int i=0;i<3;i++){al[i]+=x[i];w[i]+=d[i];}
   D Q[9],T[9];rot(axs[j],q[k],Q);mm(R,Q,T);memcpy(R,T,72);
   if(j==2||j==3||j==5){
    D m=j==2?4.5:j==3?3.0:1.2;D cb[3]={0,0,-0.2};if(j==5){cb[0]=0.035;cb[2]=-0.035;}
    D I2[3]={0.065,0.065,0.010},I3[3]={0.042,0.042,0.005},I5[3]={0.0018,0.0060,0.0065};
    D c[3],cv[3],ca[3];mv(R,cb,r);cr(w,r,x);cr(w,x,y);cr(al,r,d);
    for(int i=0;i<3;i++){c[i]=p[i]+r[i];cv[i]=v[i]+x[i];ca[i]=a[i]+y[i]+d[i];}
    add(m,j==2?I2:j==3?I3:I5,R,c,cv,w,ca,al,pb,j+1,ji,ax,an);
    if(j<5){D lb[3]={0,0,-0.4};mv(R,lb,r);cr(w,r,x);cr(w,x,y);cr(al,r,d);
     for(int i=0;i<3;i++){p[i]+=r[i];v[i]+=x[i];a[i]+=y[i]+d[i];}}
   }}
  D*J=fJ+6*N*s;memset(J,0,6*N*8);D rr[3]={p[0]-pb[0],p[1]-pb[1],p[2]-pb[2]};
  for(int k=0;k<3;k++){J[N*k+k]=1;J[N*(3+k)+3+k]=1;D e[3]={0,0,0};e[k]=1;cr(e,rr,x);for(int i=0;i<3;i++)J[N*i+3+k]=x[i];}
  for(int j=0;j<6;j++){D d[3]={p[0]-an[j][0],p[1]-an[j][1],p[2]-an[j][2]};cr(ax[j],d,x);for(int i=0;i<3;i++){J[N*i+6+ji[j]]=x[i];J[N*(3+i)+6+ji[j]]=ax[j][i];}}
  for(int i=0;i<3;i++){fp[3*s+i]=p[i];fa[6*s+i]=a[i];fa[6*s+3+i]=al[i];fv[6*s+i]=v[i];fv[6*s+3+i]=w[i];}memcpy(fR+9*s,R,72);
 }
 for(int j=0;j<12;j++){g_M[N*(6+j)+6+j]+=0.08;g_h[6+j]+=1.8*dq[j];}
 memcpy(M,g_M,sizeof g_M);memcpy(h,g_h,sizeof g_h);for(int i=0;i<3;i++){com[i]=g_com[i]/g_m;L[i]=g_L[i];P[i]=g_P[i];}*mt=g_m;}
