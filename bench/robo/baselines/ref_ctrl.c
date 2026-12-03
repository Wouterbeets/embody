#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
static double W[48]={108.741,0.1261,0.1073,0.2,0.1854,0.9519,0.3357,0.5258,0.0741,0,-0.0629,6.0993,0.5808,7.0559,1.5,0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5423,0.3725,0.2,0.8008,2.0513,-1.2422,0.0507,0,0.126,-0.2,15.8279,0.864,0,0,99,300,0.25,600,0.06,2,0,0};
static double num(const char*s,const char*k){const char*p=strstr(s,k);if(!p)return 0;p+=strlen(k);return strtod(p,NULL);}
static void arr(const char*s,const char*k,double*o,int n){const char*p=strstr(s,k);if(!p)return;p=strchr(p,'[');if(!p)return;p++;for(int i=0;i<n;i++){char*e;o[i]=strtod(p,&e);p=e;while(*p==','||*p==' ')p++;}}
static double cl(double v,double a){return v>a?a:(v<-a?-a:v);}
static double P[72]={8.033,0.09104,1.349,-0.03613,3.225,-0.09954,-0.1642,0.6178,-0.2243,13.88,0.5416,-0.5614,0.7674,5.037,-0.7206,0.08973,0.3,0.8,60,8,1.4,0.97,0.852,0.3,0.07368,0,0.3,0.12,0.4,0.22,0,0,0.2,0.4,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0};
static double brace(double*u,const double*q,const double*dq,double pitch,double roll,double wx,double wy,double vx,double vy,double x,long bt,double x0){
  static double xi=0;
  double ex=x-x0-P[24]*bt*0.002;xi=cl(xi+ex*0.002,P[26]);
  double drv=P[22]*cl(ex,P[23])+P[25]*xi;
  double pe=pitch-P[32];if(pe<0)pe=0;double ve=vx-P[33];if(ve<0)ve=0;
  double qd[12]={0,0,P[6],P[7],P[8],0, 0,0,P[6],P[7],P[8],0};
  for(int i=0;i<12;i++)u[i]=P[0]*(qd[i]-q[i])-P[1]*dq[i];
  for(int s=0;s<2;s++){int o=6*s;
    u[o+2]+=P[2]*pitch+P[3]*wy+P[31]*pe;
    u[o+1]+=P[4]*roll+P[5]*wx;
    u[o+4]+=P[30]*pe+P[34]*ve+P[9]*pitch+P[10]*wy+P[13]*vx+P[15]+drv;
    u[o+5]+=P[11]*roll+P[12]*wx+P[14]*vy;}
  return 0;
}

int main(){
  char*e=getenv("WALK_P");if(e){char*p=e;while(*p){char*q;long k=strtol(p,&q,10);if(q==p||*q!='=')break;p=q+1;double v=strtod(p,&q);if(k>=0&&k<48)W[k]=v;p=q;while(*p==','||*p==' ')p++;}}
  FILE*df=NULL;{char*dn=getenv("WALK_DBG");if(dn)df=fopen(dn,"w");}
  static char line[8192];double q[12],dq[12],dqp[12]={0},ddq[12]={0},ucmd[12]={0},sg[12],gs[12],score[12]={0};int first=1,latched=0,pend=-1;long pt=0;for(int i=0;i<12;i++){sg[i]=1;gs[i]=1;}
  double FP[7]={0.3,0.8,60,8,1.4,0.97,40};{char*fe=getenv("FLIP_P");if(fe){char*p=fe;for(int i=0;i<7&&*p;i++){char*qq;double v=strtod(p,&qq);if(qq==p)break;FP[i]=v;p=qq;while(*p==',')p++;}}}
  long tick=0,tp=0;int sw=1,walking=0,mode=0;long bt=0,dt=0;double bx0=0,vt=0;double xtd=0,ytd=0;
  while(fgets(line,sizeof line,stdin)){
    double z=num(line,"\"z\":"),roll=num(line,"\"roll\":"),pitch=num(line,"\"pitch\":"),yaw=num(line,"\"yaw\":"),wx=num(line,"\"wx\":"),wy=num(line,"\"wy\":"),wz=num(line,"\"wz\":"),vx=num(line,"\"vx\":"),vy=num(line,"\"vy\":"),x=num(line,"\"x\":"),y=num(line,"\"y\":");
    double praw,rraw;{static double rp=0,rr=0,bp=0,br=0;static int nb=0;static long bt0=0;bt0++;
      double dp=pitch-rp-wy*0.002,dr=roll-rr-wx*0.002;rp=pitch;rr=roll;
      if(bt0>100&&nb<W[45]&&(fabs(dp)>W[44]||fabs(dr)>W[44])){bp+=dp;br+=dr;nb++;}
      praw=pitch;rraw=roll;pitch-=bp;roll-=br;}
    arr(line,"\"q\":",q,12);arr(line,"\"dq\":",dq,12);
    int c[2]={0,0};{const char*cp=strstr(line,"\"contact\":");if(cp){cp=strchr(cp,'[');if(cp){c[0]=atoi(cp+1);const char*cm=strchr(cp,',');if(cm)c[1]=atoi(cm+1);}}}
    if(first){for(int i=0;i<12;i++)dqp[i]=dq[i];first=0;}
    for(int i=0;i<12;i++){ddq[i]=0.5*ddq[i]+0.5*(dq[i]-dqp[i])*500.0;dqp[i]=dq[i];}
    tick++;double u[12];
    if(pend>=0&&tick-pt>FP[6]){latched=1;pend=-1;if(df)fprintf(df,"LATCH t=%ld\n",tick);}
    if(!latched)for(int s=0;s<2;s++){int jk=6*s+3,ja=6*s+4,hit=0;
      for(int jj=0;jj<2;jj++){int j=jj?ja:jk;double ue=ucmd[j];
        if(fabs(ue)>FP[0]&&-ue*dq[j]>FP[1]*fabs(ue)&&-ue*ddq[j]>FP[2]*fabs(ue))hit=1;}
      score[jk]=FP[5]*score[jk]+hit;
      if(score[jk]>FP[3]&&tick>50){double ns=-sg[jk];sg[jk]=sg[ja]=ns;gs[jk]=gs[ja]=(ns<0)?FP[4]:1.0;score[jk]=0;if(pend==s)pend=-1;else{pend=s;pt=tick;}
        if(df)fprintf(df,"FLIP leg %d t=%ld sign=%g\n",s,tick,ns);}}
    static double vf=0,lf=0;double cy=cos(yaw),sy=sin(yaw);double fv0=cy*vx+sy*vy,lv0=-sy*vx+cy*vy;double fv0c=fv0-W[34]*wy,lv0c=lv0+W[34]*wx;vf+=(fv0c-vf)*W[32];lf+=(lv0c-lf)*W[32];double fv=W[32]>0?vf:fv0,lv=W[32]>0?lf:lv0;
    if(mode==2){bt++;brace(u,q,dq,pitch,roll,wx,wy,vx,vy,x,bt,bx0);if(df&&bt%20==0)fprintf(df,"m2 %ld x=%.3f vx=%.2f p=%.3f r=%.3f z=%.3f c=%d%d\n",tick,x,fv,pitch,roll,z,c[0],c[1]);}
    else if(!walking){
      double qd[12]={0,0,-0.26,0.54,-0.25,0,0,0,-0.26,0.54,-0.25,0};
      for(int i=0;i<12;i++)u[i]=8*(qd[i]-q[i])-0.1*dq[i];
      for(int s=0;s<2;s++){int o=6*s;u[o+2]+=1.35*pitch;u[o+1]+=3.2*roll-0.1*wx;u[o+4]+=13.9*pitch+0.54*wy+5*vx;u[o+5]+=-0.56*roll+0.77*wx-0.72*vy;}
      if(tick>=W[22]){walking=1;tp=0;sw=1;xtd=x;ytd=y;}
    } else {
      tp++;
      int st=1-sw,so=6*sw,to=6*st;double side=sw==0?1:-1;
      double T=W[0],ph=tp/T;if(ph>1)ph=1;
      double d=x-xtd,dl=y-ytd;
      if(mode==0&&x>W[40]){mode=1;dt=0;}
      double vtar=W[3];if(mode==1){dt++;double r=1-dt/W[41];if(r<0)r=0;vtar=W[3]*r;
        if((dt>W[41]&&fabs(fv)<W[42]&&c[0]&&c[1])||dt>W[43]){mode=2;bt=0;bx0=x;}}
      double phid=W[1]+W[4]*d+W[2]*(fv-vtar);
      double psid=side*W[8]+W[26]*dl+W[9]*lv;
      double hp=-phid-pitch,hr=psid-roll;
      double kn=ph<W[7]?W[5]:W[6];
      double ka=-(pitch+q[so+2]+q[so+3]);double kar=-(roll+q[so+1]);
      u[so+0]=W[16]*(0-q[so+0])-W[17]*dq[so+0];
      u[so+1]=W[16]*(hr-q[so+1])-W[17]*dq[so+1];
      u[so+2]=W[16]*(hp-q[so+2])-W[17]*dq[so+2];
      u[so+3]=W[16]*(kn-q[so+3])-W[17]*dq[so+3];
      u[so+4]=W[20]*(ka-q[so+4])-W[21]*dq[so+4];
      u[so+5]=W[20]*(kar-q[so+5])-W[21]*dq[so+5];
      u[to+2]=W[11]*(pitch-W[10])+W[12]*wy-W[27]*u[so+2];
      u[to+1]=W[13]*roll+W[14]*wx-W[27]*u[so+1];
      u[to+0]=W[23]*yaw+W[28]*wz;
      u[to+3]=W[18]*(W[15]-q[to+3])-W[19]*dq[to+3]+W[35]+W[36]*(z-W[37]);
      u[to+4]=W[29]*(fv-vtar)+W[30]*pitch-W[21]*dq[to+4];
      u[to+5]=W[31]*roll-W[21]*dq[to+5];
      if(df)fprintf(df,"uST %.2f %.2f %.2f %.2f uSW %.2f %.2f %.2f kst=%.2f ",u[to+1],u[to+2],u[to+3],u[to+4],u[so+1],u[so+2],u[so+3],q[to+3]),fprintf(df,"m%d %ld sw=%d tp=%ld x=%.3f vx=%.2f vy=%.2f p=%.3f r=%.3f z=%.3f c=%d%d phid=%.2f psid=%.2f\n",mode,tick,sw,tp,x,fv,lv,pitch,roll,z,c[0],c[1],phid,psid);
      if((tp>W[24]*T&&c[sw])||tp>1.6*T){xtd=x;ytd=y;sw=st;tp=0;}
    }
    printf("{\"u\":[");for(int i=0;i<12;i++)printf(i?",%.4f":"%.4f",(ucmd[i]=cl(u[i],1.0),cl(ucmd[i]*sg[i]*gs[i],1.0)));
    printf("],\"predict\":{\"expect\":{\"z\":%.4f,\"roll\":%.4f,\"pitch\":%.4f},\"tol\":{\"z\":0.16,\"roll\":0.38,\"pitch\":0.38}}}\n",z,rraw,praw);
    fflush(stdout);
  }
}
