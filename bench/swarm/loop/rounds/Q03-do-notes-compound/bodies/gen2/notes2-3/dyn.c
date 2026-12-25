#include <math.h>
#include <string.h>
typedef double D;
static void cr(const D*a,const D*b,D*c){c[0]=a[1]*b[2]-a[2]*b[1];c[1]=a[2]*b[0]-a[0]*b[2];c[2]=a[0]*b[1]-a[1]*b[0];}
static void mm(const D*A,const D*B,D*C){for(int i=0;i<3;i++)for(int j=0;j<3;j++)C[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];}
static void mv(const D*A,const D*b,D*c){for(int i=0;i<3;i++)c[i]=A[3*i]*b[0]+A[3*i+1]*b[1]+A[3*i+2]*b[2];}
static void rot(int ax,D q,D*R){D c=cos(q),s=sin(q);memset(R,0,72);if(ax==0){R[0]=1;R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}
 else if(ax==1){R[4]=1;R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[8]=1;R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
/* accumulates body into M,h ; J columns: 0-2 base lin, 3-5 base ang(world), 6-17 joints */
static D *gM,*gh,mt,gc[3],gcv[3],gP[3],gL[3];
static void body(D m,const D*Ib,const D*R,const D*c,const D*v,const D*w,const D*a,const D*al,const D Jv[3][18],const D Jw[3][18]){
 D I[9],T[9],Rt[9],Id[9]={Ib[0],0,0,0,Ib[1],0,0,0,Ib[2]};mm(R,Id,T);for(int i=0;i<3;i++)for(int j=0;j<3;j++)Rt[3*i+j]=R[3*j+i];mm(T,Rt,I);
 D IJ[3][18];for(int i=0;i<3;i++)for(int k=0;k<18;k++)IJ[i][k]=I[3*i]*Jw[0][k]+I[3*i+1]*Jw[1][k]+I[3*i+2]*Jw[2][k];
 for(int i=0;i<18;i++)for(int j=0;j<18;j++){D s=0;for(int k=0;k<3;k++)s+=m*Jv[k][i]*Jv[k][j]+Jw[k][i]*IJ[k][j];gM[18*i+j]+=s;}
 D f[3]={m*a[0],m*a[1],m*(a[2]+9.81)},Iw[3],n[3],x[3];mv(I,w,Iw);cr(w,Iw,x);mv(I,al,n);for(int k=0;k<3;k++)n[k]+=x[k];
 for(int i=0;i<18;i++)for(int k=0;k<3;k++)gh[i]+=Jv[k][i]*f[k]+Jw[k][i]*n[k];
 mt+=m;D mvv[3]={m*v[0],m*v[1],m*v[2]};cr(c,mvv,x);for(int k=0;k<3;k++){gc[k]+=m*c[k];gcv[k]+=mvv[k];gL[k]+=x[k]+Iw[k];}
}
static void basej(const D*p,const D*c,D Jv[3][18],D Jw[3][18]){memset(Jv,0,sizeof(D)*54);memset(Jw,0,sizeof(D)*54);
 D r[3]={c[0]-p[0],c[1]-p[1],c[2]-p[2]};for(int k=0;k<3;k++){Jv[k][k]=1;Jw[k][3+k]=1;D e[3]={0,0,0},x[3];e[k]=1;cr(e,r,x);for(int i=0;i<3;i++)Jv[i][3+k]=x[i];}}
/* p R(9) v w(world) q dq  par: mtorso comx comy comz Ixx Iyy Izz
 out: M h  feet: Jf[2][6][18] (lin,ang)  Jd[2][6]  fp[2][3] fR[2][9] fv[2][6]  com[3] comv[3] Lc[3] mass  hip[2][3]*/
void dyn(const D*p,const D*R,const D*v,const D*w,const D*q,const D*dq,const D*par,D*M,D*h,D*Jf,D*Jd,D*fp,D*fR,D*fv,D*cm,D*hip){
 gM=M;gh=h;memset(M,0,sizeof(D)*324);memset(h,0,sizeof(D)*18);mt=0;for(int k=0;k<3;k++)gc[k]=gcv[k]=gL[k]=0;
 D Jv[3][18],Jw[3][18],c[3],r[3],x[3],y[3],vv[3],aa[3],z0[3]={0,0,0};
 mv(R,par+1,r);for(int k=0;k<3;k++)c[k]=p[k]+r[k];cr(w,r,x);cr(w,x,aa);for(int k=0;k<3;k++)vv[k]=v[k]+x[k];
 basej(p,c,Jv,Jw);body(par[0],par+4,R,c,vv,w,aa,z0,Jv,Jw);
 static const int ax[6]={2,0,1,1,1,0};static const D ms[7]={0,0,0,4.5,3,0,1.2};
 static const D In[7][3]={{0},{0},{0},{.065,.065,.012},{.043,.043,.005},{0},{.0025,.006,.007}};
 static const D cl[7][3]={{0},{0},{0},{0,0,-.2},{0,0,-.2},{0},{.035,0,-.03}};
 for(int L=0;L<2;L++){D o[3],ov[3],oa[3],Rk[9],wk[3],al[3]={0,0,0},A[6][3],O[6][3];D hl[3]={0,L?-.105:.105,-.06};
  mv(R,hl,r);cr(w,r,x);cr(w,x,oa);for(int k=0;k<3;k++){o[k]=p[k]+r[k];ov[k]=v[k]+x[k];wk[k]=w[k];hip[3*L+k]=o[k];}memcpy(Rk,R,72);
  for(int j=0;j<6;j++){D a[3]={Rk[ax[j]],Rk[3+ax[j]],Rk[6+ax[j]]},d=dq[6*L+j],Rj[9],T[9];
   cr(wk,a,x);for(int k=0;k<3;k++){al[k]+=x[k]*d;A[j][k]=a[k];O[j][k]=o[k];}for(int k=0;k<3;k++)wk[k]+=a[k]*d;
   rot(ax[j],q[6*L+j],Rj);mm(Rk,Rj,T);memcpy(Rk,T,72);
   int last=(j==5);
   for(int pass=0;pass<1+last;pass++){ if(!pass&&ms[j+1]==0)continue;
    D loc[3]={0,0,-.06};mv(Rk,pass?loc:cl[j+1],r);cr(wk,r,x);cr(wk,x,aa);cr(al,r,y);for(int k=0;k<3;k++){c[k]=o[k]+r[k];vv[k]=ov[k]+x[k];aa[k]+=y[k]+oa[k];}
    basej(p,c,Jv,Jw);for(int i=0;i<=j;i++){D rr[3]={c[0]-O[i][0],c[1]-O[i][1],c[2]-O[i][2]};cr(A[i],rr,x);for(int k=0;k<3;k++){Jv[k][6+6*L+i]=x[k];Jw[k][6+6*L+i]=A[i][k];}}
    if(!pass)body(ms[j+1],In[j+1],Rk,c,vv,wk,aa,al,Jv,Jw);
    else for(int k=0;k<3;k++){memcpy(Jf+108*L+18*k,Jv[k],144);memcpy(Jf+108*L+54+18*k,Jw[k],144);Jd[6*L+k]=aa[k];Jd[6*L+3+k]=al[k];fp[3*L+k]=c[k];fv[6*L+k]=vv[k];fv[6*L+3+k]=wk[k];memcpy(fR+9*L,Rk,72);}
   }
   if(j==2||j==3){D l[3]={0,0,-.4};mv(Rk,l,r);cr(wk,r,x);cr(wk,x,aa);cr(al,r,y);for(int k=0;k<3;k++){o[k]+=r[k];ov[k]+=x[k];oa[k]+=aa[k]+y[k];}}
  }}
 for(int j=6;j<18;j++)M[19*j]+=.08;
 for(int k=0;k<3;k++){cm[k]=gc[k]/mt;cm[3+k]=gcv[k]/mt;}cr(gc,cm+3,x);for(int k=0;k<3;k++)cm[6+k]=gL[k]-x[k];cm[9]=mt;
}
