#include <math.h>
#include <string.h>
typedef double D;
#define NV 18
static D cl(D x,D a,D b){return x<a?a:x>b?b:x;}
static void cr(const D*a,const D*b,D*o){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];o[0]=x;o[1]=y;o[2]=z;}
static void mv(const D*R,const D*a,D*o){D t[3];for(int i=0;i<3;i++)t[i]=R[3*i]*a[0]+R[3*i+1]*a[1]+R[3*i+2]*a[2];memcpy(o,t,24);}
static void mm(const D*A,const D*B,D*o){D t[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)t[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(o,t,72);}
static void rot(int ax,D a,D*R){D c=cos(a),s=sin(a);memset(R,0,72);R[0]=R[4]=R[8]=1;int i=(ax+1)%3,j=(ax+2)%3;R[4*i]=c;R[4*j]=c;R[3*i+j]=-s;R[3*j+i]=s;}
/* model */
typedef struct{D R[9],p[3],w[3],v[3],al[3],a[3];}Fr;
static D M[NV][NV],h[NV],Jc[2][6][NV],ab[2][6];static Fr F[2];static D kb[3];static D com[3],vcom[3],acomb[3],mtot;
static D qk[2],dqk[2],qa[2],dqa[2];static Fr B;static D axw[12][3],org[12][3];
static void ptJ(int leg,int n,const D*p,D J[6][NV]){
  memset(J,0,sizeof(D)*6*NV);for(int i=0;i<3;i++){J[i][i]=1;J[3+i][3+i]=1;}
  D r[3]={p[0]-B.p[0],p[1]-B.p[1],p[2]-B.p[2]};
  J[0][4]=r[2];J[0][5]=-r[1];J[1][3]=-r[2];J[1][5]=r[0];J[2][3]=r[1];J[2][4]=-r[0];
  for(int k=0;k<n;k++){int j=leg*6+k;D q[3]={p[0]-org[j][0],p[1]-org[j][1],p[2]-org[j][2]},c[3];cr(axw[j],q,c);for(int i=0;i<3;i++){J[i][6+j]=c[i];J[3+i][6+j]=axw[j][i];}}
}
static void body(const Fr*f,int leg,int n,D m,const D*cl_,const D*I){
  D r[3],p[3],t[3],a[3],v[3];mv(f->R,cl_,r);for(int i=0;i<3;i++)p[i]=f->p[i]+r[i];
  cr(f->w,r,t);for(int i=0;i<3;i++)v[i]=f->v[i]+t[i];cr(f->w,t,a);cr(f->al,r,t);for(int i=0;i<3;i++)a[i]+=f->a[i]+t[i];
  D J[6][NV];ptJ(leg,n,p,J);
  D Iw[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[3*i+j]=0;for(int k=0;k<3;k++)Iw[3*i+j]+=f->R[3*i+k]*I[k]*f->R[3*j+k];}
  D L[3],g[3],n0[3];mv(Iw,f->w,L);cr(f->w,L,g);mv(Iw,f->al,n0);for(int i=0;i<3;i++)n0[i]+=g[i];
  D IJ[3][NV];for(int i=0;i<3;i++)for(int j=0;j<NV;j++)IJ[i][j]=Iw[3*i]*J[3][j]+Iw[3*i+1]*J[4][j]+Iw[3*i+2]*J[5][j];
  for(int i=0;i<NV;i++){for(int j=0;j<NV;j++){D s=0;for(int k=0;k<3;k++)s+=m*J[k][i]*J[k][j]+J[3+k][i]*IJ[k][j];M[i][j]+=s;}
    for(int k=0;k<3;k++)h[i]+=J[k][i]*m*(a[k]+(k==2?9.81:0))+J[3+k][i]*n0[k];}
  for(int k=0;k<3;k++){com[k]+=m*p[k];kb[k]+=L[k];vcom[k]+=m*v[k];acomb[k]+=m*a[k];}mtot+=m;D q[3];cr(p,v,q);for(int k=0;k<3;k++)kb[k]+=m*q[k];
}
/* P: params */
enum{P_MT=0,P_CX,P_CZ,P_IX,P_IY,P_IZ,P_CY};
static const int AX[6]={2,0,1,1,1,0};
static void model(const D*pos,const D*vel,const D*rpy,const D*wb,const D*q,const D*dq,const D*P){
  memset(M,0,sizeof M);memset(h,0,sizeof h);memset(com,0,24);memset(vcom,0,24);memset(acomb,0,24);mtot=0;memset(kb,0,24);qa[0]=q[4];qa[1]=q[10];dqa[0]=dq[4];dqa[1]=dq[10];qk[0]=q[3];qk[1]=q[9];dqk[0]=dq[3];dqk[1]=dq[9];
  D a[9],b[9],c[9];rot(2,rpy[2],a);rot(1,rpy[1],b);rot(0,rpy[0],c);mm(a,b,a);mm(a,c,B.R);
  memcpy(B.p,pos,24);memcpy(B.v,vel,24);mv(B.R,wb,B.w);memset(B.al,0,24);memset(B.a,0,24);
  D ct[3]={P[P_CX],P[P_CY],P[P_CZ]};body(&B,0,0,P[P_MT],ct,P+P_IX);
  for(int l=0;l<2;l++){Fr f=B;for(int k=0;k<6;k++){
      D o[3]={0,0,0};if(k==0){o[1]=l?-.105:.105;o[2]=-.06;}else if(k==3||k==4)o[2]=-.4;
      D r[3],t[3],u[3];mv(f.R,o,r);cr(f.w,r,t);cr(f.w,t,u);D v2[3];cr(f.al,r,v2);
      for(int i=0;i<3;i++){f.p[i]+=r[i];f.v[i]+=t[i];f.a[i]+=u[i]+v2[i];}
      D x[3]={0,0,0};x[AX[k]]=1;int j=l*6+k;mv(f.R,x,axw[j]);memcpy(org[j],f.p,24);
      D s[3]={axw[j][0]*dq[j],axw[j][1]*dq[j],axw[j][2]*dq[j]};cr(f.w,s,t);
      for(int i=0;i<3;i++){f.al[i]+=t[i];f.w[i]+=s[i];}
      rot(AX[k],q[j],a);mm(f.R,a,f.R);
      if(k==2){D c0[3]={0,0,-.19},I[3]={.07,.07,.012};body(&f,l,3,4.5,c0,I);}
      if(k==3){D c0[3]={0,0,-.19},I[3]={.045,.045,.005};body(&f,l,4,3,c0,I);}
      if(k==5){D c0[3]={.035,0,-.035},I[3]={.002,.006,.007};body(&f,l,6,1.2,c0,I);}
    }
    F[l]=f;ptJ(l,6,f.p,Jc[l]);for(int i=0;i<3;i++){ab[l][i]=f.a[i];ab[l][3+i]=f.al[i];}}
  for(int j=6;j<NV;j++)M[j][j]+=.08;
  for(int k=0;k<3;k++){com[k]/=mtot;vcom[k]/=mtot;acomb[k]/=mtot;}
  D qq[3];cr(com,vcom,qq);for(int k=0;k<3;k++)kb[k]-=mtot*qq[k];
}
static D rho[32];static D H[NV][NV],g[NV];
static void task(const D*J,D b,D w){for(int i=0;i<NV;i++)if(J[i]!=0){D t=w*J[i];g[i]+=t*b;for(int j=0;j<NV;j++)H[i][j]+=t*J[j];}}
static void chol(D*A,int n){for(int j=0;j<n;j++){for(int k=0;k<j;k++)A[j*n+j]-=A[j*n+k]*A[j*n+k];A[j*n+j]=sqrt(A[j*n+j]>1e-12?A[j*n+j]:1e-12);
  for(int i=j+1;i<n;i++){D s=A[i*n+j];for(int k=0;k<j;k++)s-=A[i*n+k]*A[j*n+k];A[i*n+j]=s/A[j*n+j];}}}
static void cs(const D*A,int n,D*b){for(int i=0;i<n;i++){for(int k=0;k<i;k++)b[i]-=A[i*n+k]*b[k];b[i]/=A[i*n+i];}
  for(int i=n-1;i>=0;i--){for(int k=i+1;k<n;k++)b[i]-=A[k*n+i]*b[k];b[i]/=A[i*n+i];}}

/* in: pos vel rpy w q dq ; P model params; T tasks:
 T[0..2] orient des r,p,y ; 3 zdes ; 4,5 acom xy des; 6 vz des; 7 yawrate des
 T[8+l*14]: mode(1 stance,0 swing), load max(N), pos3, vel3, acc3, yaw, pitch, w
 T[36]=mu */
void kin(const D*s,const D*P,D*o){model(s,s+3,s+6,s+9,s+12,s+24,P);
 memcpy(o,com,24);memcpy(o+3,vcom,24);memcpy(o+42,kb,24);o[45]=mtot;for(int l=0;l<2;l++){memcpy(o+6+18*l,F[l].p,24);memcpy(o+9+18*l,F[l].v,24);memcpy(o+12+18*l,F[l].R,72);memcpy(o+21+18*l,F[l].w,24);}}
static void oerr(const D*R,const D*Rt,D*e){D t[3];memset(e,0,24);for(int c=0;c<3;c++){D a[3]={R[c],R[3+c],R[6+c]},b[3]={Rt[c],Rt[3+c],Rt[6+c]};cr(a,b,t);for(int i=0;i<3;i++)e[i]+=.5*t[i];}}
static int ka[2];static D kl(int l){D lo=.38;return cl(500*(lo-qk[l])-40*dqk[l],-100,1200);}
static void wbc0(const D*T,const D*G,D*out){
  memset(H,0,sizeof H);memset(g,0,sizeof g);
  for(int i=0;i<NV;i++)H[i][i]=i<6?1e-4:G[0];
  D a[9],b[9],c[9],e[3],J[NV];
  rot(2,T[2],a);rot(1,T[1],b);rot(0,T[0],c);mm(a,b,a);mm(a,c,a);oerr(B.R,a,e);
  for(int i=0;i<3;i++){memset(J,0,sizeof J);J[3+i]=1;D wd=i==2?T[7]:0;D kp=i==2?G[3]:G[1],kd=i==2?G[4]:G[2];task(J,cl(kp*e[i],-60,60)-kd*(B.w[i]-wd),G[5]);}
  memset(J,0,sizeof J);J[2]=1;task(J,cl(G[6]*(T[3]-B.p[2])-G[7]*(B.v[2]-T[6]),-8,12),G[8]);
  for(int i=0;i<2;i++){for(int j=0;j<NV;j++)J[j]=M[i][j]/mtot;task(J,-acomb[i],.01);}
  for(int l=0;l<2;l++){D q=qk[l],lo=.38;if(q<lo&&ka[l]){memset(J,0,sizeof J);J[9+6*l]=1;{D w=cl((lo-q)/.25,0,1);task(J,cl(500*(lo-q)-40*dqk[l],-100,1200),40*w*w);}}
}
  D C[6][32],lim[32];memset(C,0,sizeof C);
  for(int l=0;l<2;l++){const D*t=T+8+l*14;rot(2,t[11],a);int st=t[0]>.5;rot(1,st?t[12]:asin(cl(-F[l].R[6],-1,1)),b);mm(a,b,a);oerr(F[l].R,a,e);
    for(int i=0;i<3;i++){D acc=st?-G[10]*F[l].v[i]:t[8+i]+G[11]*(t[2+i]-F[l].p[i])+G[12]*(t[5+i]-F[l].v[i]);
      if(!st)acc=cl(acc,-150,150);
      task(Jc[l][i],acc-ab[l][i],st?G[13]:G[14]*(i==2?G[9]:1));
      D aa=st?-G[10]*F[l].w[i]+(i<2?G[17]*e[i]:0):cl(G[15]*e[i]-G[16]*F[l].w[i],-300,300);
      if(st)task(Jc[l][3+i],aa-ab[l][3+i],G[13]*.05);}
    if(!st){for(int ax=0;ax<3;ax+=2){D ee=0,ww=0,bb=0;memset(J,0,sizeof J);for(int i=0;i<3;i++){D r=F[l].R[3*i+ax];ee+=r*e[i];ww+=r*F[l].w[i];bb+=r*ab[l][3+i];for(int k=0;k<NV;k++)J[k]+=r*Jc[l][3+i][k];}
        task(J,cl(G[15]*ee-G[16]*ww,-300,300)-bb,G[14]*.015);}
      memset(J,0,sizeof J);J[10+6*l]=1;task(J,cl(G[15]*(t[12]-qa[l])+G[16]*(t[13]-dqa[l]),-300,300),G[14]*.015);}
    for(int k=0;k<4;k++){D pc[3]={k&1?G[18]:G[19],k&2?G[20]:-G[20],-.06},r[3];mv(F[l].R,pc,r);
      for(int i=0;i<3;i++)r[i]+=F[l].p[i]-B.p[i];
      for(int d=0;d<4;d++){int n=l*16+k*4+d;D f[3]={0,0,1},m[3];D ya=t[11],mu=T[36];if(d<2){f[0]=mu*cos(ya)*(d?1:-1);f[1]=mu*sin(ya)*(d?1:-1);}else{f[0]=-mu*sin(ya)*(d==3?1:-1);f[1]=mu*cos(ya)*(d==3?1:-1);}
        cr(r,f,m);for(int i=0;i<3;i++){C[i][n]=f[i];C[3+i][n]=m[i];}lim[n]=t[1]/8;}}
  }
  chol(&H[0][0],NV);D x0[NV];memcpy(x0,g,sizeof g);cs(&H[0][0],NV,x0);
  D HM[6][NV],A[36],d[6];for(int i=0;i<6;i++){memcpy(HM[i],M[i],sizeof(D)*NV);cs(&H[0][0],NV,HM[i]);}
  for(int i=0;i<6;i++){d[i]=h[i];for(int k=0;k<NV;k++)d[i]+=M[i][k]*x0[k];for(int j=0;j<6;j++){A[6*i+j]=0;for(int k=0;k<NV;k++)A[6*i+j]+=M[i][k]*HM[j][k];}A[7*i]+=1e-9;}
  chol(A,6);D LC[32][6],LT[32][6],r[6],dg[32];
  D px=T[4]-B.p[0],py=T[5]-B.p[1],pz=-B.p[2];D q1[6]={0,-pz,py,1,0,0},q2[6]={pz,0,-px,0,1,0};
  for(int n=0;n<32;n++){for(int i=0;i<6;i++)LC[n][i]=C[i][n];cs(A,6,LC[n]);D m1=0,m2=0;for(int i=0;i<6;i++){m1+=q1[i]*C[i][n];m2+=q2[i]*C[i][n];}
    for(int i=0;i<6;i++)LT[n][i]=LC[n][i]+G[22]*(m1*q1[i]+m2*q2[i]);dg[n]=G[21];for(int i=0;i<6;i++)dg[n]+=C[i][n]*LT[n][i];rho[n]=cl(rho[n],0,lim[n]);}
  /* r = Lam (C rho - d) */
  for(int i=0;i<6;i++)r[i]=-d[i];cs(A,6,r);for(int n=0;n<32;n++)for(int i=0;i<6;i++)r[i]+=LT[n][i]*rho[n];
  for(int it=0;it<200;it++){D ch=0;for(int n=0;n<32;n++){if(lim[n]<=0)continue;D gr=G[21]*rho[n];for(int i=0;i<6;i++)gr+=C[i][n]*r[i];
      D nw=cl(rho[n]-gr/dg[n],0,lim[n]),dl=nw-rho[n];if(dl!=0){rho[n]=nw;for(int i=0;i<6;i++)r[i]+=LT[n][i]*dl;if(fabs(dl)>ch)ch=fabs(dl);}}if(ch<.01)break;}
  for(int i=0;i<6;i++)r[i]=-d[i];cs(A,6,r);for(int n=0;n<32;n++)for(int i=0;i<6;i++)r[i]+=LC[n][i]*rho[n];
  D x[NV];memcpy(x,x0,sizeof x);for(int i=0;i<6;i++)for(int k=0;k<NV;k++)x[k]+=HM[i][k]*r[i];
  D W[2][3]={{0}};
  for(int j=0;j<12;j++){D t=h[6+j];for(int k=0;k<NV;k++)t+=M[6+j][k]*x[k];
    int l=j/6;for(int k=0;k<4;k++){D pc[3]={k&1?G[18]:G[19],k&2?G[20]:-G[20],-.06},p[3];mv(F[l].R,pc,p);for(int i=0;i<3;i++)p[i]+=F[l].p[i];
      D q[3]={p[0]-org[j][0],p[1]-org[j][1],p[2]-org[j][2]},v[3];cr(axw[j],q,v);
      for(int n=l*16+k*4;n<l*16+k*4+4;n++)for(int i=0;i<3;i++)t-=v[i]*C[i][n]*rho[n];}
    out[j]=t;}
  for(int n=0;n<32;n++)for(int i=0;i<3;i++)W[n/16][i]+=C[i][n]*rho[n];
  memcpy(out+12,W,48);memcpy(out+18,x,sizeof x);for(int l=0;l<2;l++)for(int i=0;i<3;i++){out[36+3*l+i]=ab[l][i];for(int k=0;k<NV;k++)out[36+3*l+i]+=Jc[l][i][k]*x[k];}
}
void wbc(const D*T,const D*G,D*out){ka[0]=ka[1]=0;wbc0(T,G,out);int a=0;for(int l=0;l<2;l++)if(qk[l]<.38&&out[18+9+6*l]<kl(l)-5){ka[l]=1;a=1;}if(a)wbc0(T,G,out);}
void rst(void){memset(rho,0,sizeof rho);}
