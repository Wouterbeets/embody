#include <math.h>
#include <string.h>
typedef double D;
static void mm(D a[3][3],D b[3][3],D c[3][3]){D t[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[i][j]=a[i][0]*b[0][j]+a[i][1]*b[1][j]+a[i][2]*b[2][j];memcpy(c,t,sizeof t);}
static void mv(D a[3][3],const D*v,D*o){D t[3];for(int i=0;i<3;i++)t[i]=a[i][0]*v[0]+a[i][1]*v[1]+a[i][2]*v[2];memcpy(o,t,sizeof t);}
static void cr(const D*a,const D*b,D*o){D t[3]={a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};memcpy(o,t,sizeof t);}
static void rot(int ax,D q,D r[3][3]){D c=cos(q),s=sin(q);memset(r,0,72);r[ax][ax]=1;int i=(ax+1)%3,j=(ax+2)%3;r[i][i]=c;r[j][j]=c;r[i][j]=-s;r[j][i]=s;}
#define G 9.81
/* par: per body(4: trunk,thigh,shin,foot) m,cx,cy,cz,Ixx,Iyy,Izz ; then armature
 out layout: M 324, h 18, foot[2]: p3 R9 J 6x18 bias6 v6 (=132), com3 vcom3 Lcom3 mtot1 */
static void addbody(const D*pr,D R[3][3],const D*o,const D*w,const D*al,const D*ao,const D*vo,D Jo[3][18],D Jw[3][18],D*M,D*h,D*acc){
  D m=pr[0],c[3],a[3],t[3],vc[3],Jc[3][18];mv(R,pr+1,c);
  cr(w,c,t);for(int i=0;i<3;i++)vc[i]=vo[i]+t[i];
  cr(w,t,a);cr(al,c,t);for(int i=0;i<3;i++)a[i]+=ao[i]+t[i];
  a[2]+=G;
  D I[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++){I[i][j]=0;for(int k=0;k<3;k++)I[i][j]+=R[i][k]*pr[4+k]*R[j][k];}
  for(int k=0;k<18;k++){D jw[3]={Jw[0][k],Jw[1][k],Jw[2][k]};cr(jw,c,t);for(int i=0;i<3;i++)Jc[i][k]=Jo[i][k]+t[i];}
  D Iw[3],n[3],IJ[3][18];mv(I,w,Iw);cr(w,Iw,n);mv(I,al,t);for(int i=0;i<3;i++)n[i]+=t[i];
  for(int i=0;i<3;i++)for(int k=0;k<18;k++)IJ[i][k]=I[i][0]*Jw[0][k]+I[i][1]*Jw[1][k]+I[i][2]*Jw[2][k];
  for(int k=0;k<18;k++){for(int i=0;i<3;i++)h[k]+=m*Jc[i][k]*a[i]+Jw[i][k]*n[i];
    for(int l=0;l<18;l++){D s=0;for(int i=0;i<3;i++)s+=m*Jc[i][k]*Jc[i][l]+Jw[i][k]*IJ[i][l];M[k*18+l]+=s;}}
  acc[9]+=m;D r[3];for(int i=0;i<3;i++){r[i]=o[i]+c[i];acc[i]+=m*r[i];acc[3+i]+=m*vc[i];}
  cr(r,vc,t);for(int i=0;i<3;i++)acc[6+i]+=m*t[i]+Iw[i];
}
void dyn(const D*p0,const D*rpy,const D*v0,const D*wb,const D*q,const D*dq,const D*par,D*out){
  D *M=out,*h=out+324,*F=out+342,*C=out+342+264;memset(out,0,(342+264+10)*8);
  D R0[3][3],A[3][3],w0[3];rot(2,rpy[2],R0);rot(1,rpy[1],A);mm(R0,A,R0);rot(0,rpy[0],A);mm(R0,A,R0);mv(R0,wb,w0);
  D Jo0[3][18]={{0}},Jw0[3][18]={{0}},z[3]={0,0,0};for(int i=0;i<3;i++){Jo0[i][i]=1;Jw0[i][3+i]=1;}
  addbody(par,R0,p0,w0,z,z,v0,Jo0,Jw0,M,h,C);
  static const int ax[6]={2,0,1,1,1,0};
  for(int L=0;L<2;L++){
    D R[3][3],o[3],w[3],al[3]={0,0,0},ao[3]={0,0,0},vo[3],Jo[3][18],Jw[3][18];
    memcpy(R,R0,72);memcpy(o,p0,24);memcpy(w,w0,24);memcpy(vo,v0,24);memcpy(Jo,Jo0,sizeof Jo);memcpy(Jw,Jw0,sizeof Jw);
    D off[7][3]={{0,L?-0.105:0.105,-0.06},{0},{0},{0,0,-0.4},{0,0,-0.4},{0},{0,0,-0.06}};
    for(int j=0;j<7;j++){
      D d[3],t[3],u[3];mv(R,off[j],d);cr(w,d,t);cr(w,t,u);
      for(int i=0;i<3;i++){o[i]+=d[i];vo[i]+=t[i];ao[i]+=u[i];}
      cr(al,d,u);for(int i=0;i<3;i++)ao[i]+=u[i];
      for(int k=0;k<18;k++){D jw[3]={Jw[0][k],Jw[1][k],Jw[2][k]};cr(jw,d,t);for(int i=0;i<3;i++)Jo[i][k]+=t[i];}
      if(j==6)break;
      D a[3]={R[0][ax[j]],R[1][ax[j]],R[2][ax[j]]};int k=6+6*L+j;D qd=dq[6*L+j];
      for(int i=0;i<3;i++){Jw[i][k]=a[i];d[i]=a[i]*qd;}
      cr(w,d,t);for(int i=0;i<3;i++){al[i]+=t[i];w[i]+=d[i];}
      rot(ax[j],q[6*L+j],A);mm(R,A,R);
      if(j==2)addbody(par+7,R,o,w,al,ao,vo,Jo,Jw,M,h,C);
      if(j==3)addbody(par+14,R,o,w,al,ao,vo,Jo,Jw,M,h,C);
      if(j==5)addbody(par+21,R,o,w,al,ao,vo,Jo,Jw,M,h,C);
    }
    D*f=F+132*L;memcpy(f,o,24);memcpy(f+3,R,72);memcpy(f+12,Jo,432);memcpy(f+66,Jw,432);
    memcpy(f+120,ao,24);memcpy(f+123,al,24);memcpy(f+126,vo,24);memcpy(f+129,w,24);
  }
  for(int k=6;k<18;k++)M[k*18+k]+=par[28];
  for(int i=0;i<6;i++)C[i]/=C[9];
  D t[3];cr(C,C+3,t);for(int i=0;i<3;i++)C[6+i]-=C[9]*t[i];
}
