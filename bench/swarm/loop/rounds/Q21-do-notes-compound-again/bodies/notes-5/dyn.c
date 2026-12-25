#include <math.h>
#include <string.h>
/* 13 bodies: 0 trunk, 1..6 left, 7..12 right. gen vel: base lin world(3), base ang world(3), dq(12) */
typedef double D;
static void mm(const D*a,const D*b,D*c){for(int i=0;i<3;i++)for(int j=0;j<3;j++)c[3*i+j]=a[3*i]*b[j]+a[3*i+1]*b[3+j]+a[3*i+2]*b[6+j];}
static void mv(const D*a,const D*b,D*c){for(int i=0;i<3;i++)c[i]=a[3*i]*b[0]+a[3*i+1]*b[1]+a[3*i+2]*b[2];}
static void cr(const D*a,const D*b,D*c){c[0]=a[1]*b[2]-a[2]*b[1];c[1]=a[2]*b[0]-a[0]*b[2];c[2]=a[0]*b[1]-a[1]*b[0];}
static void rotax(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);
 if(ax==0){R[0]=1;R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}
 if(ax==1){R[4]=1;R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}
 if(ax==2){R[8]=1;R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
static const int AX[6]={2,0,1,1,1,0};
/* tp: mass, cx, cz, Ixx, Iyy, Izz of the trunk (com relative to pelvis origin)
 out: M 324, h 18, com3, vcom3, Lcent3, mass; per foot: p3 R9 J 6x18 (lin at ankle, ang) Jd 6 v6 */
void dyn(const D*pos,const D*R0,const D*vel,const D*w0,const D*q,const D*dq,const D*tp,
 D*M,D*h,D*cm,D*F){
 D Jv[13][3][18],Jw[13][3][18],ab[13][3],alb[13][3],w[13][3],vc[13][3],pc[13][3],Iw[13][9],m[13];
 memset(M,0,324*8);memset(h,0,18*8);memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);
 D lm[6]={0.0,0.0,4.5,3.0,0.0,1.2};
 D lc[6][3]={{0,0,0},{0,0,0},{0,0,-0.2},{0,0,-0.2},{0,0,0},{0.035,0,-0.035}};
 D lI[6][3]={{0,0,0},{0,0,0},{.065,.065,.01},{.043,.043,.005},{0,0,0},{.0016,.0060,.0065}};
 for(int b=0;b<13;b++){
  D R[9],o[3],I[3],c[3],cl[3];
  static D Rb[13][9],ob[13][3],vo[13][3],ao[13][3];
  static D axw[13][3];
  if(b==0){memcpy(Rb[0],R0,72);memcpy(ob[0],pos,24);memcpy(vo[0],vel,24);memset(ao[0],0,24);memcpy(w[0],w0,24);memset(alb[0],0,24);
   m[0]=tp[0];cl[0]=tp[1];cl[1]=0;cl[2]=tp[2];I[0]=tp[3];I[1]=tp[4];I[2]=tp[5];}
  else{int s=(b-1)/6,k=(b-1)%6,p=k?b-1:0;D off[3]={0,0,0};
   if(k==0){off[1]=s?-0.105:0.105;off[2]=-0.06;} if(k==3||k==4)off[2]=-0.4;
   D r[3],t[3],t2[3],Rj[9];mv(Rb[p],off,r);
   for(int i=0;i<3;i++)ob[b][i]=ob[p][i]+r[i];
   cr(w[p],r,t);for(int i=0;i<3;i++)vo[b][i]=vo[p][i]+t[i];
   cr(w[p],t,t2);cr(alb[p],r,t);for(int i=0;i<3;i++)ao[b][i]=ao[p][i]+t[i]+t2[i];
   rotax(AX[k],q[b-1],Rj);mm(Rb[p],Rj,Rb[b]);
   for(int i=0;i<3;i++)axw[b][i]=Rb[p][3*i+AX[k]];
   D wj[3];for(int i=0;i<3;i++){wj[i]=axw[b][i]*dq[b-1];w[b][i]=w[p][i]+wj[i];}
   cr(w[p],wj,t);for(int i=0;i<3;i++)alb[b][i]=alb[p][i]+t[i];
   m[b]=lm[k];memcpy(cl,lc[k],24);memcpy(I,lI[k],24);}
  mv(Rb[b],cl,c);D t[3],t2[3];
  for(int i=0;i<3;i++)pc[b][i]=ob[b][i]+c[i];
  cr(w[b],c,t);for(int i=0;i<3;i++)vc[b][i]=vo[b][i]+t[i];
  cr(w[b],t,t2);cr(alb[b],c,t);for(int i=0;i<3;i++)ab[b][i]=ao[b][i]+t[i]+t2[i];
  for(int i=0;i<3;i++)for(int j=0;j<3;j++){D s=0;for(int k=0;k<3;k++)s+=Rb[b][3*i+k]*I[k]*Rb[b][3*j+k];Iw[b][3*i+j]=s;}
  /* jacobians */
  int foot=(b==6||b==12);D *Fo=foot?F+(b==12)*132:0; /* p3 R9 J108 Jd6 v6 */
  D Jo[3][18];memset(Jo,0,sizeof Jo);
  for(int i=0;i<3;i++){Jv[b][i][i]=1;Jo[i][i]=1;Jw[b][i][3+i]=1;
   D e[3]={0,0,0};e[i]=1;D r[3],x[3];
   for(int k=0;k<3;k++)r[k]=pc[b][k]-pos[k];cr(e,r,x);for(int k=0;k<3;k++)Jv[b][k][3+i]=x[k];
   for(int k=0;k<3;k++)r[k]=ob[b][k]-pos[k];cr(e,r,x);for(int k=0;k<3;k++)Jo[k][3+i]=x[k];}
  if(b){int s=(b-1)/6;for(int j=6*s+1;j<=b;j++){D r[3],x[3];
   for(int k=0;k<3;k++)r[k]=pc[b][k]-ob[j][k];cr(axw[j],r,x);for(int k=0;k<3;k++){Jv[b][k][5+j]=x[k];Jw[b][k][5+j]=axw[j][k];}
   for(int k=0;k<3;k++)r[k]=ob[b][k]-ob[j][k];cr(axw[j],r,x);for(int k=0;k<3;k++)Jo[k][5+j]=x[k];}}
  if(foot){memcpy(Fo,ob[b],24);memcpy(Fo+3,Rb[b],72);memcpy(Fo+12,Jo,54*8);memcpy(Fo+66,Jw[b],54*8);
   memcpy(Fo+120,ao[b],24);memcpy(Fo+123,alb[b],24);memcpy(Fo+126,vo[b],24);memcpy(Fo+129,w[b],24);}
  if(m[b]>0){D Iwb[3],g[3],f[3],IJ[3][18];mv(Iw[b],w[b],Iwb);cr(w[b],Iwb,g);mv(Iw[b],alb[b],f);
   for(int i=0;i<3;i++)g[i]+=f[i];
   D a[3]={ab[b][0],ab[b][1],ab[b][2]+9.81};
   for(int i=0;i<3;i++)for(int j=0;j<18;j++){D s=0;for(int k=0;k<3;k++)s+=Iw[b][3*i+k]*Jw[b][k][j];IJ[i][j]=s;}
   for(int i=0;i<18;i++){D s=0;for(int k=0;k<3;k++)s+=m[b]*Jv[b][k][i]*a[k]+Jw[b][k][i]*g[k];h[i]+=s;
    for(int j=0;j<18;j++){s=0;for(int k=0;k<3;k++)s+=m[b]*Jv[b][k][i]*Jv[b][k][j]+Jw[b][k][i]*IJ[k][j];M[18*i+j]+=s;}}}
 }
 for(int i=6;i<18;i++)M[19*i]+=0.08;
 D mt=0;memset(cm,0,80);
 for(int b=0;b<13;b++){mt+=m[b];for(int i=0;i<3;i++){cm[i]+=m[b]*pc[b][i];cm[3+i]+=m[b]*vc[b][i];}}
 for(int i=0;i<6;i++)cm[i]/=mt;
 for(int b=0;b<13;b++){D r[3],v[3],x[3],y[3];for(int i=0;i<3;i++){r[i]=pc[b][i]-cm[i];v[i]=vc[b][i]-cm[3+i];}
  cr(r,v,x);mv(Iw[b],w[b],y);for(int i=0;i<3;i++)cm[6+i]+=m[b]*x[i]+y[i]*(m[b]>0);}
 cm[9]=mt;
}
