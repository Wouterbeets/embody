#include <math.h>
#include <string.h>
typedef double D;
#define NV 18
static D P[13][3],R[13][9],AX[13][3],W[13][3],AL[13][3],AC[13][3],V[13][3];
static D M[NV][NV],h[NV],Jf[2][6][NV],Jfd[2][6];
/* params: mt, cx, cz, Ixx,Iyy,Izz */
static const int PAR[13]={-1,0,1,2,3,4,5,0,7,8,9,10,11};
static const int AXI[13]={-1,2,0,1,1,1,0,2,0,1,1,1,0};
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const D*A,const D*x,D*y){D t[3];for(int i=0;i<3;i++)t[i]=A[3*i]*x[0]+A[3*i+1]*x[1]+A[3*i+2]*x[2];memcpy(y,t,24);}
static void jac(int b,const D*r,D Jv[3][NV],D Jw[3][NV]){
  memset(Jv,0,sizeof(D)*3*NV);memset(Jw,0,sizeof(D)*3*NV);
  D d[3]={r[0]-P[0][0],r[1]-P[0][1],r[2]-P[0][2]};
  for(int k=0;k<3;k++){Jv[k][k]=1;Jw[k][3+k]=1;D e[3]={0,0,0},c[3];e[k]=1;cr(e,d,c);for(int i=0;i<3;i++)Jv[i][3+k]=c[i];}
  for(int j=b;j>0;j=PAR[j]){D dd[3]={r[0]-P[j][0],r[1]-P[j][1],r[2]-P[j][2]},c[3];cr(AX[j],dd,c);for(int i=0;i<3;i++){Jv[i][5+j]=c[i];Jw[i][5+j]=AX[j][i];}}
}
static void ptacc(int b,const D*r,D*v,D*a){D d[3]={r[0]-P[b][0],r[1]-P[b][1],r[2]-P[b][2]},c[3],e[3];
  cr(W[b],d,c);for(int i=0;i<3;i++)v[i]=V[b][i]+c[i];cr(W[b],c,e);cr(AL[b],d,c);for(int i=0;i<3;i++)a[i]=AC[b][i]+c[i]+e[i];}
/* in: pos3 vel3 R9 wworld3 q12 dq12 par6 ; out: com3 vcom3 Lcom3 mass | per foot: sole3 v3 w3 R9 */
void fk(const D*in,D*out){
  const D*q=in+18,*dq=in+30,*par=in+42;
  memcpy(P[0],in,24);memcpy(V[0],in+3,24);memcpy(R[0],in+6,72);memcpy(W[0],in+15,24);
  memset(AL[0],0,24);memset(AC[0],0,24);
  for(int i=1;i<13;i++){int p=PAR[i];D o[3]={0,0,0};
    if(p==0){o[1]=i==1?.105:-.105;o[2]=-.06;} else if(i==4||i==5||i==10||i==11)o[2]=-.4;
    D d[3],c[3],e[3];mv(R[p],o,d);for(int k=0;k<3;k++)P[i][k]=P[p][k]+d[k];
    cr(W[p],d,c);cr(W[p],c,e);D f[3];cr(AL[p],d,f);for(int k=0;k<3;k++){V[i][k]=V[p][k]+c[k];AC[i][k]=AC[p][k]+e[k]+f[k];}
    int a=AXI[i];D ca=cos(q[i-1]),sa=sin(q[i-1]);int u=(a+1)%3,w=(a+2)%3;
    for(int k=0;k<3;k++){D x=R[p][3*k+u],y=R[p][3*k+w];AX[i][k]=R[p][3*k+a];R[i][3*k+a]=AX[i][k];R[i][3*k+u]=ca*x+sa*y;R[i][3*k+w]=-sa*x+ca*y;}
    D wd[3];for(int k=0;k<3;k++)wd[k]=AX[i][k]*dq[i-1];cr(W[p],wd,c);
    for(int k=0;k<3;k++){W[i][k]=W[p][k]+wd[k];AL[i][k]=AL[p][k]+c[k];}
  }
  memset(M,0,sizeof M);memset(h,0,sizeof h);
  D mt=0,com[3]={0},vc[3]={0},Lo[3]={0};
  static const int MB[7]={0,3,4,6,9,10,12};
  for(int n=0;n<7;n++){int b=MB[n];D m,o[3]={0,0,0},I[3];
    if(b==0){m=par[0];o[0]=par[1];o[2]=par[2];I[0]=par[3];I[1]=par[4];I[2]=par[5];}
    else if(b==3||b==9){m=4.5;o[2]=-.2;I[0]=I[1]=.066;I[2]=.009;}
    else if(b==4||b==10){m=3;o[2]=-.2;I[0]=I[1]=.043;I[2]=.004;}
    else{m=1.2;o[0]=.035;o[2]=-.035;I[0]=.0017;I[1]=.0056;I[2]=.0065;}
    D r[3],v[3],a[3];mv(R[b],o,r);for(int k=0;k<3;k++)r[k]+=P[b][k];ptacc(b,r,v,a);a[2]+=9.81;
    D Iw[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){Iw[3*i+j]=0;for(int k=0;k<3;k++)Iw[3*i+j]+=R[b][3*i+k]*I[k]*R[b][3*j+k];}
    D Jv[3][NV],Jw[3][NV];jac(b,r,Jv,Jw);
    D l[3],g[3],n1[3];mv(Iw,W[b],l);cr(W[b],l,g);mv(Iw,AL[b],n1);for(int k=0;k<3;k++)n1[k]+=g[k];
    D IJ[3][NV];for(int i=0;i<3;i++)for(int j=0;j<NV;j++)IJ[i][j]=Iw[3*i]*Jw[0][j]+Iw[3*i+1]*Jw[1][j]+Iw[3*i+2]*Jw[2][j];
    for(int i=0;i<NV;i++){for(int j=0;j<NV;j++)for(int k=0;k<3;k++)M[i][j]+=m*Jv[k][i]*Jv[k][j]+Jw[k][i]*IJ[k][j];
      for(int k=0;k<3;k++)h[i]+=m*Jv[k][i]*a[k]+Jw[k][i]*n1[k];}
    D c[3];cr(r,v,c);mt+=m;for(int k=0;k<3;k++){com[k]+=m*r[k];vc[k]+=m*v[k];Lo[k]+=m*c[k]+l[k];}
  }
  for(int i=6;i<NV;i++){M[i][i]+=.08;h[i]+=1.8*dq[i-6];}
  for(int k=0;k<3;k++){com[k]/=mt;vc[k]/=mt;}
  D c[3];cr(com,vc,c);for(int k=0;k<3;k++){out[k]=com[k];out[3+k]=vc[k];out[6+k]=Lo[k]-mt*c[k];}out[9]=mt;
  for(int s=0;s<2;s++){int b=6+6*s;D o[3]={0,0,-.06},r[3],v[3],a[3];mv(R[b],o,r);for(int k=0;k<3;k++)r[k]+=P[b][k];ptacc(b,r,v,a);
    D*u=out+10+18*s;for(int k=0;k<3;k++){u[k]=r[k];u[3+k]=v[k];u[6+k]=W[b][k];Jfd[s][k]=a[k];Jfd[s][3+k]=AL[b][k];}memcpy(u+9,R[b],72);
    jac(b,r,&Jf[s][0],&Jf[s][3]);}
}
void getMh(D*o){memcpy(o,M,sizeof M);memcpy(o+NV*NV,h,sizeof h);memcpy(o+NV*NV+NV,Jf,sizeof Jf);}
#define N 18
static int chol(D*A,int n){for(int j=0;j<n;j++){D s=A[j*n+j];for(int k=0;k<j;k++)s-=A[j*n+k]*A[j*n+k];if(s<=0)return 1;s=sqrt(s);A[j*n+j]=s;for(int i=j+1;i<n;i++){D t=A[i*n+j];for(int k=0;k<j;k++)t-=A[i*n+k]*A[j*n+k];A[i*n+j]=t/s;}}return 0;}
static void cs(const D*L,int n,D*b){for(int i=0;i<n;i++){for(int k=0;k<i;k++)b[i]-=L[i*n+k]*b[k];b[i]/=L[i*n+i];}for(int i=n-1;i>=0;i--){for(int k=i+1;k<n;k++)b[i]-=L[k*n+i]*b[k];b[i]/=L[i*n+i];}}
static D S[NV][N],s0[NV],H[N*N],gr[N];
static void task(const D*A,D b,D w){D r[N]={0};for(int i=0;i<NV;i++)if(A[i]!=0){b-=A[i]*s0[i];for(int j=0;j<N;j++)r[j]+=A[i]*S[i][j];}
  for(int i=0;i<N;i++){D t=w*r[i];gr[i]+=t*b;for(int j=0;j<N;j++)H[i*N+j]+=t*r[j];}}
/* in: st, stacc6(desired acc of stance foot), swacc6, trunkalpha3, az, copx, copy, mu, yawmu, limscale, w: st,swl,swa,tr,z,cop,  taulim12 ; out tau12 qdd18 wrench6 */
#define NC 23
int qp(const D*in,D*out){int st=(int)in[0];const D*as=in+1,*aw=in+7,*al=in+13;D az=in[16],cx=in[17],cy=in[18],mu=in[19],ym=in[20];const D*w=in+22,*lim=in+28;
  const D*Rf=R[6+6*st];
  D Jl[6][NV];/* wrench in foot frame */
  for(int i=0;i<3;i++)for(int j=0;j<NV;j++){Jl[i][j]=Jl[3+i][j]=0;for(int k=0;k<3;k++){Jl[i][j]+=Rf[3*k+i]*Jf[st][k][j];Jl[3+i][j]+=Rf[3*k+i]*Jf[st][3+k][j];}}
  D B[36];for(int i=0;i<6;i++)for(int j=0;j<6;j++)B[i*6+j]=M[i][j];if(chol(B,6))return 1;
  memset(S,0,sizeof S);memset(s0,0,sizeof s0);
  for(int j=0;j<N;j++){D c[6];for(int i=0;i<6;i++)c[i]=j<12?-M[i][6+j]:Jl[j-12][i];cs(B,6,c);for(int i=0;i<6;i++)S[i][j]=c[i];if(j<12)S[6+j][j]=1;}
  D c[6];for(int i=0;i<6;i++)c[i]=-h[i];cs(B,6,c);for(int i=0;i<6;i++)s0[i]=c[i];
  D T[12][N],t0[12];
  for(int i=0;i<12;i++){t0[i]=h[6+i];for(int k=0;k<NV;k++)t0[i]+=M[6+i][k]*s0[k];for(int j=0;j<N;j++){T[i][j]=j>=12?-Jl[j-12][6+i]:0;for(int k=0;k<NV;k++)T[i][j]+=M[6+i][k]*S[k][j];}}
  memset(H,0,sizeof H);memset(gr,0,sizeof gr);
  for(int i=0;i<12;i++)H[i*N+i]+=1e-4;for(int i=12;i<N;i++)H[i*N+i]+=1e-7;
  for(int i=0;i<12;i++)for(int a=0;a<N;a++){gr[a]-=2e-6*T[i][a]*t0[i];for(int b=0;b<N;b++)H[a*N+b]+=2e-6*T[i][a]*T[i][b];}
  for(int i=0;i<6;i++){task(Jf[st][i],as[i]-Jfd[st][i],w[0]);task(Jf[1-st][i],aw[i]-Jfd[1-st][i],i<2?w[1]:i==2?8*w[1]:w[2]);}
  for(int i=0;i<3;i++){D A[NV]={0};A[3+i]=1;task(A,al[i],i==2?w[3]*.1:w[3]);}
  {D A[NV]={0};A[2]=1;task(A,az,w[4]);}
  /* cop: My + cx Fz =0 ; Mx - cy Fz=0 */
  {D r[N]={0};r[16]=1;r[14]=cx;for(int i=12;i<N;i++)for(int j=12;j<N;j++)H[i*N+j]+=w[5]*r[i]*r[j];}
  {D r[N]={0};r[15]=1;r[14]=-cy;for(int i=12;i<N;i++)for(int j=12;j<N;j++)H[i*N+j]+=w[5]*r[i]*r[j];}
  if(chol(H,N))return 2;
  D x[N];memcpy(x,gr,sizeof x);cs(H,N,x);
  D C[NC][N],lo[NC],hi[NC];memset(C,0,sizeof C);
  for(int i=0;i<NC;i++){lo[i]=-1e18;hi[i]=0;}
  for(int i=0;i<12;i++){memcpy(C[i],T[i],sizeof C[i]);lo[i]=-lim[i]-t0[i];hi[i]=lim[i]-t0[i];}
  C[12][14]=1;lo[12]=20;hi[12]=1600;
  D mg=.012;
  C[13][12]=1;C[13][14]=-mu;C[14][12]=-1;C[14][14]=-mu;C[15][13]=1;C[15][14]=-mu;C[16][13]=-1;C[16][14]=-mu;
  C[17][16]=-1;C[17][14]=-(.15-mg);C[18][16]=1;C[18][14]=-(.08-mg);C[19][15]=1;C[19][14]=-(.055-mg);C[20][15]=-1;C[20][14]=-(.055-mg);
  C[21][17]=1;C[21][14]=-ym;C[22][17]=-1;C[22][14]=-ym;
  D HC[NC][N],A[NC][NC],r[NC],m[NC]={0};
  for(int i=0;i<NC;i++){memcpy(HC[i],C[i],sizeof HC[i]);cs(H,N,HC[i]);r[i]=0;for(int k=0;k<N;k++)r[i]+=C[i][k]*x[k];}
  for(int i=0;i<NC;i++)for(int j=0;j<NC;j++){A[i][j]=0;for(int k=0;k<N;k++)A[i][j]+=C[i][k]*HC[j][k];}
  for(int it=0;it<150;it++){D ch=0;for(int i=0;i<NC;i++){D v=r[i]+A[i][i]*m[i],n=0;if(v>hi[i])n=(v-hi[i])/A[i][i];else if(v<lo[i])n=(v-lo[i])/A[i][i];
      D d=n-m[i];if(d!=0){m[i]=n;for(int j=0;j<NC;j++)r[j]-=A[j][i]*d;ch+=fabs(d*A[i][i]);}}if(ch<1e-3)break;}
  for(int i=0;i<NC;i++)if(m[i]!=0)for(int k=0;k<N;k++)x[k]-=HC[i][k]*m[i];
  for(int i=0;i<12;i++){out[i]=t0[i];for(int j=0;j<N;j++)out[i]+=T[i][j]*x[j];}
  for(int i=0;i<NV;i++){out[12+i]=s0[i];for(int j=0;j<N;j++)out[12+i]+=S[i][j]*x[j];}
  for(int i=0;i<6;i++)out[30+i]=x[12+i];
  return 0;}
