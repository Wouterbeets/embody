#include <math.h>
#include <string.h>
typedef double D;
#define DT 0.002
#define G 9.81
#define NX 24
static void cross(const D*a,const D*b,D*c){D x=a[1]*b[2]-a[2]*b[1],y=a[2]*b[0]-a[0]*b[2],z=a[0]*b[1]-a[1]*b[0];c[0]=x;c[1]=y;c[2]=z;}
static void mv(D R[3][3],const D*a,D*c){D t[3];for(int i=0;i<3;i++)t[i]=R[i][0]*a[0]+R[i][1]*a[1]+R[i][2]*a[2];memcpy(c,t,24);}
static void mm(D A[3][3],D B[3][3],D C[3][3]){D T[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++)T[i][j]=A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j];memcpy(C,T,72);}
static void rot(int ax,D a,D R[3][3]){D c=cos(a),s=sin(a);memset(R,0,72);int i=(ax+1)%3,j=(ax+2)%3;R[ax][ax]=1;R[i][i]=c;R[j][j]=c;R[i][j]=-s;R[j][i]=s;}
static D clip(D x,D a,D b){return x<a?a:x>b?b:x;}
static D wrap(D a){return atan2(sin(a),cos(a));}
static const D LIM[12]={90,140,180,180,110,80,90,140,180,180,110,80};
static const int AX[6]={2,0,1,1,1,0};
/* parameters (settable) */
enum{P_V,P_T,P_H,P_CLR,P_W,P_WMAX,P_MT,P_CZ,P_CX,P_IY,P_KPT,P_KDT,P_KPS,P_KDS,P_KPH,P_KDH,P_KCP,P_MU,P_ACC,P_KG0,P_KG1,P_FEXT,P_IX,P_IZ,P_SLOWT,P_COPX,P_MZ,P_FP,P_ALAT,P_LEAN,P_KVI,P_BUMP,P_WY,P_A0,P_DMIN,P_DP,P_N};
D P[40]={1.8,0.30,0.825,0.07,0.18,0.9,31,0.20,0.0,1.1,200,26,500,40,120,20,1.6,0.6,1.0,1,1,0,1.3,0.4,0.6,0.03,0.12,0.0,1.6,0.0,0.0,0.0,0.3,0.0,0.13,0.21};
typedef struct{D m,c[3],I[3];}Body;
typedef struct{D p[3],R[3][3],w[3],al[3],a[3],v[3];}Fr; /* frame */
static D M[18][18],h[18];
static D Jf[2][6][18],Jb[2][6]; /* sole pt */
static Fr foot[2],hip[2];
static D com[3],Mtot,Lm[3],Pm[3];
static void addbody(const Body*b,Fr*f,D Jj[][6],int leg,int nj,D*p0){
  D rc[3],c[3];mv(f->R,b->c,rc);for(int i=0;i<3;i++)c[i]=f->p[i]+rc[i];
  D a[3],t[3],v[3];cross(f->w,rc,t);for(int i=0;i<3;i++)v[i]=f->v[i]+t[i];cross(f->w,t,t);cross(f->al,rc,a);for(int i=0;i<3;i++)a[i]+=t[i]+f->a[i];
  int idx[12],n=6+nj;D Jv[12][3],Jw[12][3];memset(Jv,0,sizeof Jv);memset(Jw,0,sizeof Jw);
  for(int i=0;i<3;i++){idx[i]=i;Jv[i][i]=1;idx[3+i]=3+i;Jw[3+i][i]=1;D r[3]={c[0]-p0[0],c[1]-p0[1],c[2]-p0[2]};cross(Jw[3+i],r,Jv[3+i]);}
  for(int j=0;j<nj;j++){idx[6+j]=6+leg*6+j;D r[3]={c[0]-Jj[j][3],c[1]-Jj[j][4],c[2]-Jj[j][5]};memcpy(Jw[6+j],Jj[j],24);cross(Jj[j],r,Jv[6+j]);}
  D I[3][3];for(int i=0;i<3;i++)for(int j=0;j<3;j++){I[i][j]=0;for(int k=0;k<3;k++)I[i][j]+=f->R[i][k]*b->I[k]*f->R[j][k];}
  D Iw[3],Ia[3],gy[3];mv(I,f->w,Iw);mv(I,f->al,Ia);cross(f->w,Iw,gy);
  D F[3]={b->m*a[0],b->m*a[1],b->m*(a[2]+G)},N[3]={Ia[0]+gy[0],Ia[1]+gy[1],Ia[2]+gy[2]};
  for(int i=0;i<n;i++){D IJ[3];mv(I,Jw[i],IJ);
    for(int j=0;j<n;j++){D s=0;for(int k=0;k<3;k++)s+=b->m*Jv[i][k]*Jv[j][k]+IJ[k]*Jw[j][k];M[idx[i]][idx[j]]+=s;}
    for(int k=0;k<3;k++)h[idx[i]]+=Jv[i][k]*F[k]+Jw[i][k]*N[k];}
  Mtot+=b->m;D pm[3];for(int i=0;i<3;i++){com[i]+=b->m*c[i];pm[i]=b->m*v[i];Pm[i]+=pm[i];}
  cross(c,pm,t);for(int i=0;i<3;i++)Lm[i]+=t[i]+Iw[i];
}
static void dyn(const D*p,const D*v,D R[3][3],const D*w,const D*q,const D*dq){
  memset(M,0,sizeof M);memset(h,0,sizeof h);memset(com,0,24);memset(Lm,0,24);memset(Pm,0,24);Mtot=0;memset(Jf,0,sizeof Jf);
  Fr b;memset(&b,0,sizeof b);memcpy(b.p,p,24);memcpy(b.v,v,24);memcpy(b.R,R,72);memcpy(b.w,w,24);
  Body tr={P[P_MT],{P[P_CX],0,P[P_CZ]},{P[P_IX],P[P_IY],P[P_IZ]}};
  static const Body th={4.5,{0,0,-.18},{.065,.065,.012}},sh={3,{0,0,-.18},{.042,.042,.005}},ft={1.2,{.035,0,-.035},{.0016,.0055,.0065}};
  addbody(&tr,&b,0,0,0,(D*)p);
  for(int L=0;L<2;L++){Fr f=b;D Jj[6][6];D off[3]={0,L?-.105:.105,-.06},r[3],t[3];
    #define MOVE(o) mv(f.R,o,r);for(int i=0;i<3;i++)f.p[i]+=r[i];cross(f.w,r,t);for(int i=0;i<3;i++)f.v[i]+=t[i];cross(f.w,t,t);for(int i=0;i<3;i++)f.a[i]+=t[i];cross(f.al,r,t);for(int i=0;i<3;i++)f.a[i]+=t[i];
    MOVE(off);hip[L]=f;
    D dn[3]={0,0,-.4},so[3]={0,0,-.06};
    for(int j=0;j<6;j++){
      if(j==3||j==4){MOVE(dn);}
      D ax[3]={f.R[0][AX[j]],f.R[1][AX[j]],f.R[2][AX[j]]},qd=dq[L*6+j],aw[3]={ax[0]*qd,ax[1]*qd,ax[2]*qd};
      memcpy(Jj[j],ax,24);memcpy(Jj[j]+3,f.p,24);
      cross(f.w,aw,t);for(int i=0;i<3;i++){f.al[i]+=t[i];f.w[i]+=aw[i];}
      D Q[3][3];rot(AX[j],q[L*6+j],Q);mm(f.R,Q,f.R);
      if(j==2)addbody(&th,&f,Jj,L,3,(D*)p);
      if(j==3)addbody(&sh,&f,Jj,L,4,(D*)p);
      if(j==5)addbody(&ft,&f,Jj,L,6,(D*)p);
    }
    MOVE(so);foot[L]=f;
    for(int i=0;i<3;i++){Jf[L][i][i]=1;Jf[L][3+i][3+i]=1;Jb[L][i]=f.a[i];Jb[L][3+i]=f.al[i];
      D e[3]={i==0,i==1,i==2},rr[3]={f.p[0]-p[0],f.p[1]-p[1],f.p[2]-p[2]};cross(e,rr,t);for(int k=0;k<3;k++)Jf[L][k][3+i]=t[k];}
    for(int j=0;j<6;j++){D rr[3]={f.p[0]-Jj[j][3],f.p[1]-Jj[j][4],f.p[2]-Jj[j][5]};cross(Jj[j],rr,t);for(int k=0;k<3;k++){Jf[L][k][6+L*6+j]=t[k];Jf[L][3+k][6+L*6+j]=Jj[j][k];}}
  }
  for(int j=6;j<18;j++){M[j][j]+=.08;h[j]+=1.8*dq[j-6];}
  for(int i=0;i<3;i++)com[i]/=Mtot;
}
/* soft rows */
static D SA[80][NX],SB[80],SW[80];static int nS;
static D*row(D w,D b){D*r=SA[nS];memset(r,0,sizeof SA[0]);SB[nS]=b;SW[nS]=w;nS++;return r;}
static int solve(D*A,D*b,int n){for(int k=0;k<n;k++){int p=k;D m=fabs(A[k*n+k]);for(int i=k+1;i<n;i++)if(fabs(A[i*n+k])>m){m=fabs(A[i*n+k]);p=i;}if(m<1e-14)return 0;
  if(p!=k){for(int j=k;j<n;j++){D t=A[k*n+j];A[k*n+j]=A[p*n+j];A[p*n+j]=t;}D t=b[k];b[k]=b[p];b[p]=t;}
  for(int i=k+1;i<n;i++){D f=A[i*n+k]/A[k*n+k];if(f==0)continue;for(int j=k;j<n;j++)A[i*n+j]-=f*A[k*n+j];b[i]-=f*b[k];}}
  for(int i=n-1;i>=0;i--){D s=b[i];for(int j=i+1;j<n;j++)s-=A[i*n+j]*b[j];b[i]=s/A[i*n+i];}return 1;}
#define FS 100.0
/* controller state */
static struct{int init,st;D t,T,psi,dpsi,vref,href,xr[2],vr[2],ar[2],z0,p[2],u[2],b[2],tot;int n;D ovz,pz,rs,rt,rf,az;D kg[2],madd;D slow;D vf,vi,aT[2],cb;int fresh;}S;
void creset(void){extern void edown(void);edown();memset(&S,0,sizeof S);S.kg[0]=S.kg[1]=1;}
static void rotv(D a,D x,D y,D*o){o[0]=cos(a)*x-sin(a)*y;o[1]=sin(a)*x+cos(a)*y;}
/* persistent estimates (survive falls) */
static struct{D kg[2],vcut,b[2],in[2],d[32][2],s[2],pvz,acc[2],rs[2];int k,cnt,nj,pend;}E;
void ereset(void){memset(&E,0,sizeof E);}
static void imu(D*s){ /* corrects s[6],s[7] in place */
  D ph=s[6]-E.b[0],th=s[7]-E.b[1];
  D fr=s[9]+tan(th)*(sin(ph)*s[10]+cos(ph)*s[11]),fp=cos(ph)*s[10]-sin(ph)*s[11];
  const D*q=s+12;
  if(E.cnt==0){for(int i=0;i<2;i++)E.in[i]=0,E.s[i]=0;}
  if(E.cnt<15){ /* standing on flat feet: tilt = - sum of joints */
    E.s[0]+=s[6]+.5*(q[1]+q[5]+q[7]+q[11]);E.s[1]+=s[7]+.5*(q[2]+q[3]+q[4]+q[8]+q[9]+q[10]);}
  if(E.cnt==14){for(int i=0;i<2;i++)if(fabs(E.s[i]/15-E.b[i])>.025){E.b[i]=E.s[i]/15;}}
  E.in[0]+=fr*DT;E.in[1]+=fp*DT;
  int k=E.cnt%32;for(int i=0;i<2;i++)E.d[k][i]=s[6+i]-E.in[i];
  E.cnt++;
  if(E.cnt>=48){D j[2];int hit=0;for(int i=0;i<2;i++){D a=0,b=0;for(int m=0;m<8;m++){a+=E.d[(k-m+64)%32][i];b+=E.d[(k-m-16+64)%32][i];}j[i]=(a-b)/8;if(fabs(j[i])>.025)hit=1;}
    if(hit&&!E.pend)E.pend=9;
    if(E.pend&&--E.pend==0){E.nj++;E.cnt=16;for(int i=0;i<2;i++)E.b[i]+=j[i];}}else E.pend=0;
  s[6]-=E.b[0];s[7]-=E.b[1];
}
/* s: x y z vx vy vz r p y wx wy wz q12 dq12 cl cr gx gy */
int cstep(D*s,D*cmd,D*dbg){
  imu(s);
  D R[3][3],A1[3][3],A2[3][3];rot(2,s[8],R);rot(1,s[7],A1);rot(0,s[6],A2);mm(R,A1,R);mm(R,A2,R);
  D w[3];mv(R,s+9,w);const D*q=s+12,*dq=s+24;
  dyn(s,s+3,R,w,q,dq);
  D dgx=s[38]-s[0],dgy=s[39]-s[1],dist=hypot(dgx,dgy);
  if(!S.init){S.init=1;S.psi=s[8];S.href=s[2];S.vref=0;S.st=0;S.t=0;S.T=P[P_T];S.n=0;
    D e=wrap(atan2(dgy,dgx)-S.psi);S.st=e>0?0:1; /* first swing toward goal side */
    S.st=e>0?1:0;S.pz=0;
    int sw=1-S.st;S.xr[0]=foot[sw].p[0];S.xr[1]=foot[sw].p[1];S.z0=foot[sw].p[2];}
  S.tot+=DT;S.t+=DT;
  int sw=1-S.st;for(int i=0;i<2;i++)S.kg[i]=1+(E.kg[i]>.15?E.kg[i]:0);
  /* steering */
  D err=wrap(atan2(dgy,dgx)-S.psi),ae=fabs(err);
  D v0=P[P_V]-E.vcut;if(fmax(S.kg[0],S.kg[1])> 1.3)v0=fmin(v0,1.6);D Hd=P[P_H]+(fmax(S.kg[0],S.kg[1])>1.3?.02:0);
  D vt=v0*clip(1-P[P_SLOWT]*(ae-.35),.35,1);
  if(ae>.6&&dist<1.6)vt=fmin(vt,.8);
  if(S.slow>0)vt=fmin(vt,S.slow);
  D dv=clip(vt-S.vref,-2.0*DT,P[P_ACC]*DT);S.vref+=dv;
  D wm=fmin(P[P_WMAX],P[P_ALAT]/fmax(S.vref,.5))*clip(S.tot/1.0,0,1);
  D wt=clip(2.5*err,-wm,wm);S.dpsi+=clip(wt-S.dpsi,-4*DT,4*DT);S.psi=wrap(S.psi+S.dpsi*DT);
  S.href+=clip(Hd-S.href,-.35*DT,.35*DT);
  /* touchdown */
  D ph=S.t/S.T;int td=0;
  if((ph>.65&&s[36+sw]>.5&&foot[sw].p[2]<.03)||ph>1.6)td=1;
  if(td){if(S.rt>40&&S.n>4){D v=-S.rs/S.rt*Mtot/fmax(S.rf/S.rt,100);v=clip(v,-.6,.6);E.rs[S.st]+=.3*(v-E.rs[S.st]);D o=clip(E.rs[1-S.st]-.08,0,.3),x=v-.08-o;if(fabs(x)<.1)x=0;E.kg[S.st]=clip(E.kg[S.st]+(x>.15?.9:.35)*x,0,1.3);}S.rs=S.rt=S.rf=0;S.st=sw;sw=1-S.st;S.t=0;S.n++;S.fresh=1;S.T=P[P_T];
    for(int i=0;i<2;i++){S.xr[i]=foot[sw].p[i];S.vr[i]=foot[sw].v[i];S.ar[i]=0;}S.z0=foot[sw].p[2];ph=0;}
  Fr*F=&foot[S.st],*W=&foot[sw];
  /* DCM about stance sole point */
  D zc=com[2]-F->p[2],om=sqrt(G/zc),t3[3];cross(F->p,Pm,t3);
  D Lc[3]={Lm[0]-t3[0],Lm[1]-t3[1],Lm[2]-t3[2]};
  D ve[2]={Lc[1]/(Mtot*zc),-Lc[0]/(Mtot*zc)};
  D xi[2]={com[0]+ve[0]/om,com[1]+ve[1]/om};
  D sg=S.st?1.:-1.; /* swing side: left(+) if stance right */
  D eT=exp(om*S.T);
  S.vf=cos(S.psi)*s[3]+sin(S.psi)*s[4];if(S.tot>1.5)S.vi=clip(S.vi+P[P_KVI]*(S.vref-S.vf)*DT,-.4,.6);
  D bx=(S.vref+S.vi*fmin(S.vref/1.5,1))*S.T/(eT-1),by=P[P_W]/(1+eT); /* xi rel. to new cop, y toward its other side */
  D fyaw=atan2(F->R[1][0],F->R[0][0]);
  D pn[2],o[2];rotv(fyaw,P[P_COPX],0,o);pn[0]=F->p[0]+o[0];pn[1]=F->p[1]+o[1];
  /* stance reference in heading frame: stance foot on side -sg, xi offset +sg*by */
  D br[2];rotv(S.psi,bx,sg*by,br);D et=exp(om*fmin(S.t,S.T));
  D ex=xi[0]-pn[0]-br[0]*et,ey=xi[1]-pn[1]-br[1]*et,eh[2];rotv(-fyaw,ex,ey,eh);
  D px=clip(P[P_COPX]+P[P_KCP]*eh[0],-.055,.125),py=clip(P[P_KCP]*eh[1],-.038,.038);
  D pc[2];rotv(fyaw,px,py,o);pc[0]=F->p[0]+o[0];pc[1]=F->p[1]+o[1];
  D tr=fmax(S.T-S.t,0),er=exp(om*tr);
  D xe[2]={pc[0]+(xi[0]-pc[0])*er,pc[1]+(xi[1]-pc[1])*er};
  D psL=S.psi+S.dpsi*tr;
  D bn[2];rotv(psL,bx+P[P_COPX],-sg*by,bn);
  D u[2]={xe[0]-bn[0],xe[1]-bn[1]};
  /* limits relative to stance foot in heading frame */
  D d[2];rotv(-psL,u[0]-F->p[0],u[1]-F->p[1],d);
  d[0]=clip(d[0],-.55,.85);d[1]=sg*clip(sg*d[1],P[P_DMIN],.50);
  rotv(psL,d[0],d[1],u);u[0]+=F->p[0];u[1]+=F->p[1];
  /* reach relative to predicted hip */
  {D hx=hip[sw].p[0]+s[3]*tr,hy=hip[sw].p[1]+s[4]*tr,rx=u[0]-hx,ry=u[1]-hy,r=hypot(rx,ry),hz=S.href-.06-.06,rm=sqrt(fmax(.79*.79-hz*hz,.01));
   if(r>rm){u[0]=hx+rx*rm/r;u[1]=hy+ry*rm/r;}}
  S.u[0]=u[0];S.u[1]=u[1];
  D th=fmax(S.T*.96-S.t,.045);D as[3];if(S.fresh){S.fresh=0;D e[2];rotv(-S.psi,S.xr[0]-F->p[0],S.xr[1]-F->p[1],e);S.cb=clip(P[P_DP]-.5*(sg*e[1]+sg*d[1]),0,.12);for(int i=0;i<2;i++){S.aT[i]=P[P_A0]*(u[i]-S.xr[i])/(S.T*S.T);S.ar[i]=S.aT[i];}}
  D bx_=clip(S.t/(S.T*.96),0,1),cbz=16*bx_*bx_*(1-bx_)*(1-bx_),cbd=16*(2*bx_-6*bx_*bx_+4*bx_*bx_*bx_)/(S.T*.96),cba=16*(2-12*bx_+12*bx_*bx_)/(S.T*S.T*.92);if(bx_>=1)cba=0;D nl[2];rotv(S.psi,0,sg*S.cb,nl);
  for(int i=0;i<2;i++){D j=-3*S.aT[i]/th+60*(u[i]-S.xr[i])/(th*th*th)-36*S.vr[i]/(th*th)-9*S.ar[i]/th;
    if(ph<.96||1){S.ar[i]+=j*DT;S.ar[i]=clip(S.ar[i],-120,120);S.vr[i]+=S.ar[i]*DT;S.xr[i]+=S.vr[i]*DT;}
    as[i]=S.ar[i]+nl[i]*cba+P[P_KPS]*(S.xr[i]+nl[i]*cbz-W->p[i])+P[P_KDS]*(S.vr[i]+nl[i]*cbd-W->v[i]);}
  D fth[3];for(int k=0;k<3;k++){D y=clip((S.t+(k-1)*DT)/S.T/.85,0,1);fth[k]=P[P_FP]*16*y*y*(1-y)*(1-y);}
  D fw=(fth[2]-fth[0])/(2*DT),fa=(fth[2]-2*fth[1]+fth[0])/(DT*DT);
  {D x=fmin(ph,1),c=P[P_CLR],T=S.T;
   /* asym bump: x^2(1-x)^2 *16 */
   D y=fmax(1-x,0),q5=sqrt(y),k=10.9*c;D z=k*x*x*y*q5,dz=k*(2*x*y*q5-1.5*x*x*q5)/T,dd=k*(2*y*q5-6*x*q5+.75*x*x/fmax(q5,.25))/(T*T);
   if(P[P_BUMP]<.5){z=16*c*x*x*(1-x)*(1-x),dz=16*c*(2*x-6*x*x+4*x*x*x)/T,dd=16*c*(2-12*x+12*x*x)/(T*T);}
   D e=S.z0*(1-x)*(1-x);z+=e-.008*x*x;dz+=-2*S.z0*(1-x)/T-.016*x/T;dd+=(2*S.z0-.016)/(T*T);
   {D l=.115,ct=cos(fth[1]),si=sin(fth[1]);z+=l*si;dz+=l*ct*fw;dd+=l*(ct*fa-si*fw*fw);}
   if(ph>=1){dd=0;dz=-.35;z=-.008-.35*(S.t-T);}
   as[2]=dd+P[P_KPS]*(z-W->p[2])+P[P_KDS]*(dz-W->v[2]);}
  /* tasks */
  nS=0;D*r;
  /* trunk orientation */
  D Rd[3][3],Rt[3][3];rot(2,S.psi,Rd);rot(1,P[P_LEAN],A1);mm(Rd,A1,Rd);
  D eo[3]={0,0,0};
  #define OERR(Rd,Rc,e) {for(int i=0;i<3;i++)e[i]=0;for(int c=0;c<3;c++){D a[3]={Rc[0][c],Rc[1][c],Rc[2][c]},b[3]={Rd[0][c],Rd[1][c],Rd[2][c]},x[3];cross(a,b,x);for(int i=0;i<3;i++)e[i]+=.5*x[i];}}
  OERR(Rd,R,eo);D wd[3]={0,0,S.dpsi};
  for(int i=0;i<3;i++){D kp=i==2?100:P[P_KPT],kd=i==2?18:P[P_KDT];r=row(i==2?P[P_WY]:20,clip(kp*eo[i]+kd*(wd[i]-w[i]),-80,80));r[3+i]=1;}
  /* height */
  D azd=clip(P[P_KPH]*(S.href-s[2])-P[P_KDH]*s[5],-8,10);
  r=row(400,azd);r[2]=1;
  /* swing */
  D fr[3][3],ef[3];rot(2,psL,fr);rot(1,fth[1],A1);mm(fr,A1,fr);D fwv[3]={-sin(psL)*fw,cos(psL)*fw,0},fav[3]={-sin(psL)*fa,cos(psL)*fa,0};OERR(fr,W->R,ef);
  for(int i=0;i<3;i++){r=row(1,clip(as[i],-200,200)-Jb[sw][i]);memcpy(r,Jf[sw][i],18*8);
    r=row(.05,clip(fav[i]+P[P_KPS]*ef[i]+P[P_KDS]*(fwv[i]-W->w[i]),-500,500)-Jb[sw][3+i]);memcpy(r,Jf[sw][3+i],18*8);}
  /* CoP: moments about sole point, foot frame yaw */
  D cy=cos(fyaw),sy=sin(fyaw),wc=2e3;
  r=row(wc,0);r[21]=-sy;r[22]=cy;r[20]=px;for(int i=18;i<24;i++)r[i]*=FS/50;
  r=row(wc,0);r[21]=cy;r[22]=sy;r[20]=-py;for(int i=18;i<24;i++)r[i]*=FS/50;
  /* hard: base dyn 6, stance acc 6 */
  static D C[12][NX],cd[12];memset(C,0,sizeof C);
  for(int i=0;i<6;i++){for(int j=0;j<18;j++)C[i][j]=M[i][j]/100;for(int k=0;k<6;k++)C[i][18+k]=-Jf[S.st][k][i]*FS/100;cd[i]=-h[i]/100;}
  cd[2]+=S.madd*0;
  for(int i=0;i<6;i++){memcpy(C[6+i],Jf[S.st][i],18*8);cd[6+i]=-Jb[S.st][i];}
  D fn=fmax(Mtot*(G+azd),100);
  static D K[36*36],x[36];D tau[12];int ok=0;char act[20]={0},jl[12]={0};
  static const D QL[6]={-.43,-.48,-1.3,.16,-.77,-.43},QH[6]={.43,.48,.95,2,.77,.43};
  for(int it=0;it<6;it++){
    memset(K,0,sizeof K);memset(x,0,sizeof x);
    for(int i=0;i<24;i++)K[i*36+i]=i<18?1e-5:1e-5;
    for(int k=0;k<nS;k++)for(int i=0;i<24;i++){D a=SA[k][i]*SW[k];if(a==0)continue;x[i]+=a*SB[k];for(int j=0;j<24;j++)K[i*36+j]+=a*SA[k][j];}
    for(int k=0;k<12;k++){x[24+k]=cd[k];for(int i=0;i<24;i++){K[(24+k)*36+i]=C[k][i];K[i*36+24+k]=C[k][i];}}
    ok=solve(K,x,36);if(!ok)return 0;
    int add=0;D fz=x[20]*FS,f[2]={x[18]*FS,x[19]*FS};
    if(it<5){
      if(!act[0]&&fz<60){act[0]=1;add=1;r=row(1e3,60./50);r[20]=FS/50;}
      D ft=hypot(f[0],f[1]);
      if(!act[1]&&ft>P[P_MU]*1.02*fn){act[1]=1;add=1;D c=f[0]/ft,ss=f[1]/ft;r=row(1e3,P[P_MU]*fn/50);r[18]=c*FS/50;r[19]=ss*FS/50;}
      D mz=x[23]*FS,ml=P[P_MZ]*sqrt(fmax(1-pow(fmin(ft/(P[P_MU]*fn),.85),2),0))*fn;if(!act[2]&&fabs(mz)>1.03*ml){act[2]=1;add=1;r=row(1e3,ml/20);r[23]=(mz>0?1:-1)*FS/20;}
    }
    for(int j=0;j<12;j++){D tq=h[6+j];for(int i=0;i<18;i++)tq+=M[6+j][i]*x[i];for(int k=0;k<6;k++)tq-=Jf[S.st][k][6+j]*x[18+k]*FS;tau[j]=tq;
      D lim=LIM[j]*.97/((j%6)==3?S.kg[j/6]:1);
      if(it<5&&!act[3+j]&&fabs(tq)>lim*1.02){act[3+j]=1;add=1;r=row(30,((tq>0?lim:-lim)-h[6+j])/30);for(int i=0;i<18;i++)r[i]=M[6+j][i]/30;for(int k=0;k<6;k++)r[18+k]=-Jf[S.st][k][6+j]*FS/30;}}
    if(it<5)for(int j=0;j<12;j++){if(jl[j]||nS>60)continue;D lo=clip(400*(QL[j%6]-q[j])-40*dq[j],-1e9,150),hi=clip(400*(QH[j%6]-q[j])-40*dq[j],-150,1e9);
      if(x[6+j]<lo-1){jl[j]=1;add=1;r=row(100,lo);r[6+j]=1;}else if(x[6+j]>hi+1){jl[j]=1;add=1;r=row(100,hi);r[6+j]=1;}}
    if(!add||nS>58)break;
  }
  for(int j=0;j<12;j++){D c=tau[j]/LIM[j];if(j%6==3)c*=S.kg[j/6];if(!(c==c))return 0;cmd[j]=clip(c,-1,1);}
  {static D pa,pvz;static int pst=-1;D rr=(s[5]-pvz)/DT-pa;
   if(pst==S.st&&!td&&ph>.1&&ph<.9){S.rs+=rr;S.rt+=1;S.rf+=x[20]*FS;}
   pvz=s[5];pa=x[2];pst=S.st;}
  D dd[]={S.st,ph,S.n,S.T,S.vref,err,S.psi,xi[0]-F->p[0],xi[1]-F->p[1],px,py,ve[0],ve[1],u[0]-F->p[0],u[1]-F->p[1],x[20]*FS,x[2],azd,foot[sw].p[2],F->p[2],com[2],zc,td,x[3],x[4],eo[0],eo[1],eo[2],act[0]+act[1]*2+act[2]*4+8*(jl[0]+jl[1]+jl[2]+jl[3]+jl[4]+jl[5]+jl[6]+jl[7]+jl[8]+jl[9]+jl[10]+jl[11]),x[18]*FS,x[19]*FS,E.b[0],E.b[1],E.rs[0],E.rs[1],S.kg[0],S.kg[1],P[P_MT]};
  memcpy(dbg,dd,sizeof dd);
  return 1;
}
void setS(int i,D v){if(i==0)S.kg[0]=v;if(i==1)S.kg[1]=v;if(i==2)S.slow=v;}

void edown(void){E.cnt=0;}

void efall(void){E.vcut=fmin(E.vcut+.12,.4);}
