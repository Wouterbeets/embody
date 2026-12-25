#include <math.h>
#include <string.h>
typedef double D;
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const D*R,const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*v[0]+R[3*i+1]*v[1]+R[3*i+2]*v[2];memcpy(o,t,24);}
static void rotax(D*R,int ax,D q){D c=cos(q),s=sin(q);int a=(ax+1)%3,b=(ax+2)%3;for(int i=0;i<3;i++){D u=R[3*i+a],w=R[3*i+b];R[3*i+a]=c*u+s*w;R[3*i+b]=-s*u+c*w;}}
typedef struct{D p[3],R[9],w[3],al[3],a[3];}F;
static void shift(F*f,const D*l){D r[3],t[3];mv(f->R,l,r);cr(f->al,r,t);for(int i=0;i<3;i++)f->a[i]+=t[i];cr(f->w,r,t);cr(f->w,t,t);for(int i=0;i<3;i++){f->a[i]+=t[i];f->p[i]+=r[i];}}
static void jac(const D*bp,const F*f,int n,int off,D ax[][3],D o[][3],D*Jv,D*Jw){
 memset(Jv,0,54*8);memset(Jw,0,54*8);D r[3],c[3];for(int i=0;i<3;i++){Jv[i*18+i]=1;Jw[i*18+3+i]=1;r[i]=f->p[i]-bp[i];}
 for(int k=0;k<3;k++){D e[3]={0,0,0};e[k]=1;cr(e,r,c);for(int i=0;i<3;i++)Jv[i*18+3+k]=c[i];}
 for(int j=0;j<n;j++){for(int i=0;i<3;i++)r[i]=f->p[i]-o[j][i];cr(ax[j],r,c);for(int i=0;i<3;i++){Jv[i*18+off+j]=c[i];Jw[i*18+off+j]=ax[j][i];}}}
static void body(const F*f,D m,const D*I,const D*Jv,const D*Jw,D*M,D*h,D*com,D*Jc){
 D Iw[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[3*i+j]=0;for(int k=0;k<3;k++)Iw[3*i+j]+=f->R[3*i+k]*I[k]*f->R[3*j+k];}
 D n[3],L[3],t[3];mv(Iw,f->al,n);mv(Iw,f->w,L);cr(f->w,L,t);for(int i=0;i<3;i++)n[i]+=t[i];
 D IJ[54];for(int i=0;i<3;i++)for(int j=0;j<18;j++){IJ[18*i+j]=0;for(int k=0;k<3;k++)IJ[18*i+j]+=Iw[3*i+k]*Jw[18*k+j];}
 for(int a=0;a<18;a++){for(int b=0;b<18;b++){D s=0;for(int k=0;k<3;k++)s+=m*Jv[18*k+a]*Jv[18*k+b]+Jw[18*k+a]*IJ[18*k+b];M[18*a+b]+=s;}
  for(int k=0;k<3;k++)h[a]+=m*Jv[18*k+a]*(f->a[k]+(k==2?9.81:0))+Jw[18*k+a]*n[k];}
 for(int i=0;i<3;i++){com[i]+=m*f->p[i];for(int j=0;j<18;j++)Jc[18*i+j]+=m*Jv[18*i+j];}}
/* par: torso m,I3,com3 | thigh m,I3,com3 | shin | foot | hipy hipz sole_x sole_z */
void dyn(const D*p,const D*R,const D*q,const D*v,const D*par,D*M,D*h,D*com,D*Jc,D*fp,D*fR,D*fJ,D*fb){
 memset(M,0,324*8);memset(h,0,18*8);memset(com,0,24);memset(Jc,0,54*8);
 F b;memcpy(b.p,p,24);memcpy(b.R,R,72);memcpy(b.w,v+3,24);memset(b.al,0,24);memset(b.a,0,24);
 D Jv[54],Jw[54],ax[6][3],o[6][3],mt=0;F t=b;shift(&t,par+4);jac(p,&t,0,0,ax,o,Jv,Jw);body(&t,par[0],par+1,Jv,Jw,M,h,com,Jc);mt=par[0];
 static const int A[6]={2,0,1,1,1,0};
 for(int s=0;s<2;s++){F f=b;D l[3]={0,s?-par[28]:par[28],par[29]};shift(&f,l);int off=6+6*s;
  for(int j=0;j<6;j++){if(j==3||j==4){D k[3]={0,0,-0.4};shift(&f,k);}
   for(int i=0;i<3;i++){ax[j][i]=f.R[3*i+A[j]];o[j][i]=f.p[i];}
   D aq[3],c[3];for(int i=0;i<3;i++)aq[i]=ax[j][i]*v[off+j];cr(f.w,aq,c);for(int i=0;i<3;i++){f.al[i]+=c[i];f.w[i]+=aq[i];}
   rotax(f.R,A[j],q[6*s+j]);
   int bi=j==2?1:j==3?2:j==5?3:0;
   if(bi){const D*P=par+7*bi;t=f;shift(&t,P+4);jac(p,&t,j+1,off,ax,o,Jv,Jw);body(&t,P[0],P+1,Jv,Jw,M,h,com,Jc);mt+=P[0];}
  }
  D k[3]={par[30],0,par[31]};shift(&f,k);jac(p,&f,6,off,ax,o,Jv,Jw);
  memcpy(fp+3*s,f.p,24);memcpy(fR+9*s,f.R,72);memcpy(fJ+108*s,Jv,54*8);memcpy(fJ+108*s+54,Jw,54*8);memcpy(fb+6*s,f.a,24);memcpy(fb+6*s+3,f.al,24);}
 for(int i=6;i<18;i++)M[19*i]+=0.08;
 for(int i=0;i<3;i++)com[i]/=mt;for(int i=0;i<54;i++)Jc[i]/=mt;}
