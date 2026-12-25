#include <math.h>
#include <string.h>
#define ND 18
#define MAXY 36
#define MAXC 100
typedef double D;
/* params */
static D mT=41.6, cT[3]={0,0,0.20}, IT[3]={1.5,1.35,0.47};
static const D mL[3]={6.1,4.1,1.6}, IL[3][3]={{.117,.117,.012},{.0443,.0443,.006},{.0022,.0036,.005}};
static const D cL[3][3]={{0,0,-.24},{0,0,-.18},{.0235,0,-.035}};
static const D TM[12]={60,95,240,240,190,120,60,95,240,240,190,120};
static const D QLO[12]={-15,-45,-5,-75,-28,-25,-15,-45,-5,-75,-28,-25},QHI[12]={15,45,115,55,28,25,15,45,115,55,28,25};
#define G 9.81
static void cr(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(const D R[9],const D*v,D*o){D x=R[0]*v[0]+R[1]*v[1]+R[2]*v[2],y=R[3]*v[0]+R[4]*v[1]+R[5]*v[2],z=R[6]*v[0]+R[7]*v[1]+R[8]*v[2];o[0]=x;o[1]=y;o[2]=z;}
static void mm(const D*A,const D*B,D*C){D T[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[3*i+j]=A[3*i]*B[j]+A[3*i+1]*B[3+j]+A[3*i+2]*B[6+j];memcpy(C,T,sizeof T);}
static void rot(int ax,D a,D*R){D c=cos(a),s=sin(a);memset(R,0,72);R[0]=R[4]=R[8]=1;
 if(ax==0){R[4]=c;R[5]=-s;R[7]=s;R[8]=c;}else if(ax==1){R[0]=c;R[2]=s;R[6]=-s;R[8]=c;}else{R[0]=c;R[1]=-s;R[3]=s;R[4]=c;}}
/* model state */
static D pb[3],Rb[9],wb[3],vb[3],M[ND][ND],hh[ND],q[12],dq[12];
static D Jc[3][ND],abc[3],com[3],vcom[3],Lc[3],mtot;
static D fR[2][9],fp[2][3],fJ[2][6][ND],fab[2][6],fv[2][6];
static D Rtr[9];
void setpar(const D*p){mT=p[0];cT[0]=p[1];cT[1]=p[2];cT[2]=p[3];IT[0]=p[4];IT[1]=p[5];IT[2]=p[6];}
static void addbody(D m,const D*I,const D*R,const D*p,const D*v,const D*w,const D*ab,const D*alb,D Jv[3][ND],D Jw[3][ND]){
 D Iw[9],T[9],Rt[9];for(int i=0;i<3;i++)for(int j=0;j<3;j++){T[3*i+j]=R[3*i+j]*I[j];Rt[3*j+i]=R[3*i+j];}
 mm(T,Rt,Iw);
 D L[3],n[3],t[3];mv(Iw,w,L);cr(w,L,n);mv(Iw,alb,t);for(int i=0;i<3;i++)n[i]+=t[i];
 D f[3]={m*ab[0],m*ab[1],m*(ab[2]+G)};
 D IJ[3][ND];for(int i=0;i<3;i++)for(int j=0;j<ND;j++)IJ[i][j]=Iw[3*i]*Jw[0][j]+Iw[3*i+1]*Jw[1][j]+Iw[3*i+2]*Jw[2][j];
 for(int a=0;a<ND;a++){for(int b=0;b<ND;b++){D s=0;for(int i=0;i<3;i++)s+=m*Jv[i][a]*Jv[i][b]+Jw[i][a]*IJ[i][b];M[a][b]+=s;}
  for(int i=0;i<3;i++)hh[a]+=Jv[i][a]*f[i]+Jw[i][a]*n[i];}
 for(int i=0;i<3;i++){for(int j=0;j<ND;j++)Jc[i][j]+=m*Jv[i][j];abc[i]+=m*ab[i];com[i]+=m*p[i];vcom[i]+=m*v[i];}
 D pv[3];cr(p,v,pv);for(int i=0;i<3;i++)Lc[i]+=L[i]+m*pv[i];
 mtot+=m;}
static void ptJ(const D*p,int nj,const int*idx,D ax[][3],D o[][3],D Jv[3][ND],D Jw[3][ND]){
 memset(Jv,0,sizeof(D)*3*ND);memset(Jw,0,sizeof(D)*3*ND);
 D r[3]={p[0]-pb[0],p[1]-pb[1],p[2]-pb[2]};
 for(int i=0;i<3;i++){Jv[i][i]=1;Jw[i][3+i]=1;}
 Jv[0][4]=r[2];Jv[0][5]=-r[1];Jv[1][3]=-r[2];Jv[1][5]=r[0];Jv[2][3]=r[1];Jv[2][4]=-r[0];
 for(int k=0;k<nj;k++){D d[3]={p[0]-o[k][0],p[1]-o[k][1],p[2]-o[k][2]},c[3];cr(ax[k],d,c);for(int i=0;i<3;i++){Jv[i][6+idx[k]]=c[i];Jw[i][6+idx[k]]=ax[k][i];}}}
/* move from point with acc a, vel v by r on body with w,al */
static void mvpt(D*p,D*v,D*a,const D*r,const D*w,const D*al){D t[3],u[3];cr(w,r,t);for(int i=0;i<3;i++)v[i]+=t[i];cr(w,t,u);cr(al,r,t);for(int i=0;i<3;i++){a[i]+=u[i]+t[i];p[i]+=r[i];}}
void kin(const D*s,D*o){
 memcpy(pb,s,24);D A[9],B[9],C[9];rot(2,s[5],A);rot(1,s[4],B);rot(0,s[3],C);mm(A,B,Rb);mm(Rb,C,Rb);memcpy(Rtr,Rb,72);
 memcpy(vb,s+6,24);mv(Rb,s+9,wb);memcpy(q,s+12,96);memcpy(dq,s+24,96);
 memset(M,0,sizeof M);memset(hh,0,sizeof hh);memset(Jc,0,sizeof Jc);for(int i=0;i<3;i++)abc[i]=com[i]=vcom[i]=Lc[i]=0;mtot=0;
 D Jv[3][ND],Jw[3][ND],z3[3]={0,0,0};
 {D r[3],p[3],v[3],a[3]={0,0,0};memcpy(p,pb,24);memcpy(v,vb,24);mv(Rb,cT,r);mvpt(p,v,a,r,wb,z3);ptJ(p,0,0,0,0,Jv,Jw);addbody(mT,IT,Rb,p,v,wb,a,z3,Jv,Jw);}
 for(int l=0;l<2;l++){
  int idx[6];static const int axk[6]={2,0,1,1,1,0};D ax[6][3],og[6][3],R[9],w[3],al[3]={0,0,0},p[3],v[3],a[3]={0,0,0},r[3];
  memcpy(R,Rb,72);memcpy(w,wb,24);memcpy(p,pb,24);memcpy(v,vb,24);
  D ho[3]={0,l?.105:-.105,-.05};mv(R,ho,r);mvpt(p,v,a,r,w,al);
  for(int k=0;k<6;k++){int j=6*l+5-k;idx[k]=j;
   if(k==3||k==4){D b[3]={0,0,k==3?-.48:-.36};mv(R,b,r);mvpt(p,v,a,r,w,al);}
   for(int i=0;i<3;i++){ax[k][i]=R[3*i+axk[k]];og[k][i]=p[i];}
   D wj[3]={ax[k][0]*dq[j],ax[k][1]*dq[j],ax[k][2]*dq[j]},t[3];cr(w,wj,t);for(int i=0;i<3;i++){al[i]+=t[i];w[i]+=wj[i];}
   D Rj[9];rot(axk[k],q[j],Rj);mm(R,Rj,R);
   int b=k==2?0:k==3?1:k==5?2:-1;
   if(b>=0){D pp[3],vv[3],aa[3];memcpy(pp,p,24);memcpy(vv,v,24);memcpy(aa,a,24);mv(R,cL[b],r);mvpt(pp,vv,aa,r,w,al);ptJ(pp,k+1,idx,ax,og,Jv,Jw);addbody(mL[b],IL[b],R,pp,vv,w,aa,al,Jv,Jw);}
  }
  ptJ(p,6,idx,ax,og,Jv,Jw);memcpy(fJ[l],Jv,sizeof Jv);memcpy(fJ[l]+3,Jw,sizeof Jw);
  for(int i=0;i<3;i++){fp[l][i]=p[i];fab[l][i]=a[i];fab[l][3+i]=al[i];fv[l][i]=v[i];fv[l][3+i]=w[i];}
  memcpy(fR[l],R,72);
 }
 for(int j=0;j<12;j++){M[6+j][6+j]+=.08;hh[6+j]+=1.8*dq[j];}
 for(int i=0;i<3;i++){com[i]/=mtot;vcom[i]/=mtot;abc[i]/=mtot;for(int j=0;j<ND;j++)Jc[i][j]/=mtot;}
 D t[3];cr(com,vcom,t);for(int i=0;i<3;i++)Lc[i]-=mtot*t[i];
 memcpy(o,com,24);memcpy(o+3,vcom,24);memcpy(o+6,Lc,24);o[9]=mtot;
 for(int l=0;l<2;l++){D*u=o+10+l*12;memcpy(u,fp[l],24);memcpy(u+3,fv[l],48);u[9]=atan2(fR[l][7],fR[l][8]);u[10]=-asin(fR[l][6]);u[11]=atan2(fR[l][3],fR[l][0]);}
}
static int chol(D*A,int n,int ld){for(int j=0;j<n;j++){D s=A[j*ld+j];for(int k=0;k<j;k++)s-=A[j*ld+k]*A[j*ld+k];if(s<1e-14)s=1e-14;D d=sqrt(s);A[j*ld+j]=d;for(int i=j+1;i<n;i++){D t=A[i*ld+j];for(int k=0;k<j;k++)t-=A[i*ld+k]*A[j*ld+k];A[i*ld+j]=t/d;}}return 0;}
static void fwd(const D*L,int n,int ld,D*b){for(int i=0;i<n;i++){D t=b[i];for(int k=0;k<i;k++)t-=L[i*ld+k]*b[k];b[i]=t/L[i*ld+i];}}
static void bwd(const D*L,int n,int ld,D*b){for(int i=n-1;i>=0;i--){D t=b[i];for(int k=i+1;k<n;k++)t-=L[k*ld+i]*b[k];b[i]=t/L[i*ld+i];}}
static int ny;static D T_[ND][MAXY],t0[ND],H[MAXY*MAXY],gg[MAXY];
static void task(const D*J,D tgt,D w){D r[MAXY];memset(r,0,sizeof r);D c=-tgt;for(int i=0;i<ND;i++)if(J[i]!=0){c+=J[i]*t0[i];for(int k=0;k<ny;k++)r[k]+=J[i]*T_[i][k];}
 D w2=w*w;for(int a=0;a<ny;a++){D z=w2*r[a];if(z==0)continue;gg[a]+=z*c;for(int b=0;b<=a;b++)H[a*MAXY+b]+=z*r[b];}}
static void rowt(const D*r,D c,D w){D w2=w*w;for(int a=0;a<ny;a++){D z=w2*r[a];if(z==0)continue;gg[a]+=z*c;for(int b=0;b<=a;b++)H[a*MAXY+b]+=z*r[b];}}
static void rerr(const D*R,D yaw,D pit,D*e){D Rd[9],Rp[9];rot(2,yaw,Rd);rot(1,pit,Rp);mm(Rd,Rp,Rd);e[0]=e[1]=e[2]=0;for(int c=0;c<3;c++){D a[3]={R[c],R[3+c],R[6+c]},b[3]={Rd[c],Rd[3+c],Rd[6+c]},t[3];cr(a,b,t);for(int i=0;i<3;i++)e[i]+=.5*t[i];}}
/* in: 0 mode(0 R,1 L,2 both) 1 yawref 2 yawrate 3 comz acc 4,5 cop 6-8 swing acc 9 swing yaw 10 swing yawrate 11 kp 12 kd 13 kpy 14 kdy
 15 w_trunk 16 w_yaw 17 w_z 18 w_cop 19 w_swz 20 w_swxy 21 w_swrot 22 w_tau 23 muz 24 mux 25 muy 26,27 knee factor R,L 28 kneemin 29 w_stance 30 kpsr 31 kdsr*/
int solve(const D*in,D*cmd,D*qdd,D*dbg){
 int mode=(int)in[0],nf=mode==2?2:1,fl[2]={mode==2?0:mode,1};int nc=4*nf;ny=12+3*nc;const D FS=100;
 static const D cx[4]={.1,.1,-.053,-.053},cy[4]={.055,-.055,.055,-.055};
 D cp[8][3],JF[ND][24];memset(JF,0,sizeof JF);
 for(int f=0;f<nf;f++){int l=fl[f];for(int c=0;c<4;c++){D b[3]={cx[c],cy[c],-.06},r[3];mv(fR[l],b,r);int k=4*f+c;for(int i=0;i<3;i++)cp[k][i]=fp[l][i]+r[i];
  for(int j=0;j<ND;j++){D jl[3]={fJ[l][0][j],fJ[l][1][j],fJ[l][2][j]},ja[3]={fJ[l][3][j],fJ[l][4][j],fJ[l][5][j]},x[3];cr(ja,r,x);for(int i=0;i<3;i++)JF[j][3*k+i]=(jl[i]+x[i])*FS;}}}
 /* base elimination */
 D L6[36];for(int i=0;i<6;i++)for(int j=0;j<6;j++)L6[6*i+j]=M[i][j];chol(L6,6,6);
 memset(T_,0,sizeof T_);memset(t0,0,sizeof t0);
 {D b[6];for(int k=0;k<ny;k++){for(int i=0;i<6;i++)b[i]=k<12?-M[i][6+k]:JF[i][k-12];fwd(L6,6,6,b);bwd(L6,6,6,b);for(int i=0;i<6;i++)T_[i][k]=b[i];}
  for(int i=0;i<6;i++)b[i]=-hh[i];fwd(L6,6,6,b);bwd(L6,6,6,b);for(int i=0;i<6;i++)t0[i]=b[i];for(int k=0;k<12;k++)T_[6+k][k]=1;}
 /* torque rows */
 D TR[12][MAXY],tc[12];
 for(int j=0;j<12;j++){tc[j]=hh[6+j];for(int k=0;k<ny;k++){D s=0;for(int i=0;i<6;i++)s+=M[6+j][i]*T_[i][k];if(k<12)s+=M[6+j][6+k];else s-=JF[6+j][k-12];TR[j][k]=s;}for(int i=0;i<6;i++)tc[j]+=M[6+j][i]*t0[i];}
 memset(H,0,sizeof H);memset(gg,0,sizeof gg);
 for(int k=0;k<ny;k++)H[k*MAXY+k]+=k<12?1e-4:4e-3;
 for(int f=0;f<nf;f++){int l=fl[f];for(int i=0;i<6;i++)task(fJ[l][i],-fab[l][i]-20*fv[l][i],in[29]);}
 task(Jc[2],in[3]-abc[2],in[17]);
 {D e[3];rerr(Rtr,in[1],0,e);for(int i=0;i<3;i++){D J[ND]={0};J[3+i]=1;D a=i<2?in[11]*e[i]-in[12]*wb[i]:in[13]*e[i]+in[14]*(in[2]-wb[2]);if(a>60)a=60;if(a<-60)a=-60;task(J,a,i<2?in[15]:in[16]);}}
 for(int i=0;i<2;i++){D r[MAXY]={0};for(int k=0;k<nc;k++)r[12+3*k+2]=(cp[k][i]-in[4+i])*FS/(mtot*com[2]);rowt(r,0,in[18]);}
 if(mode<2){int l=1-mode;task(fJ[l][2],in[8]-fab[l][2],in[19]);
  {D c=cos(in[35]),s=sin(in[35]),ax=in[6]-fab[l][0],ay=in[7]-fab[l][1],a[ND],b[ND];for(int j=0;j<ND;j++){a[j]=c*fJ[l][0][j]+s*fJ[l][1][j];b[j]=-s*fJ[l][0][j]+c*fJ[l][1][j];}
   task(a,c*ax+s*ay,in[20]);task(b,-s*ax+c*ay,in[34]);}
  D e[3];rerr(fR[l],in[9],in[32],e);D wd[3]={-sin(in[9])*in[33],cos(in[9])*in[33],in[10]};for(int i=0;i<3;i++)task(fJ[l][3+i],in[30]*e[i]+in[31]*(wd[i]-fv[l][3+i])-fab[l][3+i],in[21]);}
 for(int j=0;j<12;j++){D r[MAXY];for(int k=0;k<ny;k++)r[k]=TR[j][k]/TM[j];rowt(r,tc[j]/TM[j],in[22]);}
 /* constraints g y <= d */
 static D Gm[MAXC][MAXY],d[MAXC],W[MAXC][MAXY],K[MAXC][MAXC];int m=0;memset(Gm,0,sizeof Gm);
 for(int j=0;j<12;j++){D lim=TM[j]*.995;if(j==2)lim*=in[26];if(j==8)lim*=in[27];for(int k=0;k<ny;k++){Gm[m][k]=TR[j][k]/lim;Gm[m+1][k]=-TR[j][k]/lim;}d[m]=1-tc[j]/lim;d[m+1]=1+tc[j]/lim;m+=2;}
 for(int j=0;j<12;j++){int jj=j%6;if(jj==0||jj>3)continue;D a=25,lo=QLO[j]*M_PI/180+.02,hi=QHI[j]*M_PI/180-.02;if(j==2||j==8)lo=in[28];
  if(q[j]+dq[j]*.08<lo+.1){Gm[m][j]=-.02;d[m]=.02*(2*a*dq[j]*.8+a*a*(q[j]-lo));m++;}
  if(q[j]+dq[j]*.08>hi-.1){Gm[m][j]=.02;d[m]=.02*(-2*a*dq[j]*.8+a*a*(hi-q[j]));m++;}}
 for(int f=0;f<nf;f++){int l=fl[f];D yw=atan2(fR[l][3],fR[l][0]),c=cos(yw),s=sin(yw);
  int mz=m;m+=2;D cn[3];{D b[3]={.0235,0,-.06};mv(fR[l],b,cn);for(int i=0;i<3;i++)cn[i]+=fp[l][i];if(mode<2){cn[0]=in[4];cn[1]=in[5];}}d[mz]=d[mz+1]=0;
  for(int k=4*f;k<4*f+4;k++){int x=12+3*k;
   Gm[m][x+2]=-1;d[m++]=-.02;
   for(int g=0;g<2;g++){Gm[m][x]=(g?-1:1)*c;Gm[m][x+1]=(g?-1:1)*s;Gm[m][x+2]=-in[24];d[m++]=0;}
   for(int g=0;g<2;g++){Gm[m][x]=(g?1:-1)*s;Gm[m][x+1]=(g?-1:1)*c;Gm[m][x+2]=-in[25];d[m++]=0;}
   D rx=cp[k][0]-cn[0],ry=cp[k][1]-cn[1];
   for(int g=0;g<2;g++){D sg=g?-4:4;Gm[mz+g][x+1]=sg*rx;Gm[mz+g][x]=-sg*ry;Gm[mz+g][x+2]=-4*in[23];}}}
 chol(H,ny,MAXY);
 D y[MAXY];for(int k=0;k<ny;k++)y[k]=-gg[k];fwd(H,ny,MAXY,y);bwd(H,ny,MAXY,y);
 D s[MAXC],lam[MAXC];char dis[MAXC];
 for(int i=0;i<m;i++){memcpy(W[i],Gm[i],sizeof(D)*ny);fwd(H,ny,MAXY,W[i]);D z=-d[i];for(int k=0;k<ny;k++)z+=Gm[i][k]*y[k];s[i]=z;lam[i]=0;dis[i]=0;}
 for(int i=0;i<m;i++)for(int j=0;j<=i;j++){D z=0;for(int k=0;k<ny;k++)z+=W[i][k]*W[j][k];K[i][j]=K[j][i]=z;}
 int A[MAXC],na=0,it=0,inf=0;
 while(it<120){int p=-1;D b=1e-6;for(int i=0;i<m;i++)if(!dis[i]&&s[i]>b){int in_=0;for(int k=0;k<na;k++)if(A[k]==i)in_=1;if(!in_){b=s[i];p=i;}}
  if(p<0)break;
  for(;;){it++;if(it>120)break;D C[40*40],r[40];for(int i=0;i<na;i++){r[i]=K[A[i]][p];for(int j=0;j<=i;j++)C[i*40+j]=K[A[i]][A[j]];C[i*40+i]*=1+1e-10;}
   chol(C,na,40);fwd(C,na,40,r);bwd(C,na,40,r);
   D cv=K[p][p];for(int i=0;i<na;i++)cv-=K[p][A[i]]*r[i];
   D t1=1e300,t2=1e300;int ib=-1;for(int i=0;i<na;i++)if(r[i]>1e-12){D t=lam[A[i]]/r[i];if(t<t1){t1=t;ib=i;}}
   if(cv>1e-9*K[p][p]&&na<ny&&na<39)t2=s[p]/cv;
   D t=t1<t2?t1:t2;if(t>1e299){dis[p]=1;inf++;break;}
   for(int i=0;i<m;i++){D z=K[i][p];for(int k=0;k<na;k++)z-=K[i][A[k]]*r[k];s[i]-=t*z;}
   for(int i=0;i<na;i++)lam[A[i]]-=t*r[i];lam[p]+=t;
   if(t2<=t1){A[na++]=p;break;}
   lam[A[ib]]=0;for(int i=ib;i<na-1;i++)A[i]=A[i+1];na--;}
 }
 {D z[MAXY]={0};for(int i=0;i<m;i++)if(lam[i]!=0)for(int k=0;k<ny;k++)z[k]+=lam[i]*W[i][k];bwd(H,ny,MAXY,z);for(int k=0;k<ny;k++)y[k]-=z[k];}
 for(int i=0;i<ND;i++){qdd[i]=t0[i];for(int k=0;k<ny;k++)qdd[i]+=T_[i][k]*y[k];}
 int sat=0;for(int j=0;j<12;j++){D t=tc[j];for(int k=0;k<ny;k++)t+=TR[j][k]*y[k];D fk=j==2?in[26]:j==8?in[27]:1;t/=TM[j]*fk;if(fabs(t)>.99)sat|=1<<j;cmd[j]=t>1?1:t<-1?-1:t;}
 D fz=0,mz=0,cxs=0,cys=0,az=abc[2];for(int k=0;k<nc;k++){D z=y[12+3*k+2]*FS;fz+=z;cxs+=z*cp[k][0];cys+=z*cp[k][1];mz+=(cp[k][0]-in[4])*y[13+3*k]*FS-(cp[k][1]-in[5])*y[12+3*k]*FS;}
 for(int i=0;i<ND;i++)az+=Jc[2][i]*qdd[i];
 dbg[0]=it;for(int i=0;i<m;i++)if(lam[i]>1e-9&&i>=24&&i<24+12&&0)inf+=0;dbg[1]=inf;dbg[2]=sat;dbg[3]=fz;dbg[4]=fz>1?cxs/fz:0;dbg[5]=fz>1?cys/fz:0;dbg[6]=mz;dbg[7]=az;
 /* sensitivity of com z acc to stance knee torque with stance foot fixed */
 dbg[8]=0;if(mode<2){int l=mode;D Lm[ND*ND];for(int i=0;i<ND;i++)for(int j=0;j<ND;j++)Lm[i*ND+j]=M[i][j];chol(Lm,ND,ND);
  D X[6][ND],u[ND]={0},c[ND];for(int i=0;i<6;i++){memcpy(X[i],fJ[l][i],sizeof(D)*ND);fwd(Lm,ND,ND,X[i]);}u[6+6*l+2]=1;fwd(Lm,ND,ND,u);memcpy(c,Jc[2],sizeof c);fwd(Lm,ND,ND,c);
  D S[36],a[6],b[6];for(int i=0;i<6;i++){for(int j=0;j<6;j++){D z=0;for(int k=0;k<ND;k++)z+=X[i][k]*X[j][k];S[6*i+j]=z;}a[i]=b[i]=0;for(int k=0;k<ND;k++){a[i]+=X[i][k]*u[k];b[i]+=X[i][k]*c[k];}}
  chol(S,6,6);fwd(S,6,6,a);fwd(S,6,6,b);D z=0;for(int k=0;k<ND;k++)z+=u[k]*c[k];for(int i=0;i<6;i++)z-=a[i]*b[i];dbg[8]=z;}
 return it;}
/* self-check: qdd residual of full EoM returned for testing */
void getM(D*o){memcpy(o,M,sizeof M);memcpy(o+ND*ND,hh,sizeof hh);memcpy(o+ND*ND+ND,fJ,sizeof fJ);memcpy(o+ND*ND+ND+12*ND,fab,sizeof fab);}
