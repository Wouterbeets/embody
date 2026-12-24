#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
static double W[48]={132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864,0,0,0,0,0,0,0,0,0,0};
static double num(const char*s,const char*k){const char*p=strstr(s,k);if(!p)return 0;p+=strlen(k);return strtod(p,NULL);}
static void arr(const char*s,const char*k,double*o,int n){const char*p=strstr(s,k);if(!p)return;p=strchr(p,'[');if(!p)return;p++;for(int i=0;i<n;i++){char*e;o[i]=strtod(p,&e);p=e;while(*p==','||*p==' ')p++;}}
static double cl(double v,double a){return v>a?a:(v<-a?-a:v);}
int main(){
  char*e=getenv("WALK_P");if(e){char*p=e;while(*p){char*q;long k=strtol(p,&q,10);if(q==p||*q!='=')break;p=q+1;double v=strtod(p,&q);if(k>=0&&k<48)W[k]=v;p=q;while(*p==','||*p==' ')p++;}}
  FILE*df=NULL;{char*dn=getenv("WALK_DBG");if(dn)df=fopen(dn,"w");}
  static char line[8192];double q[12],dq[12];
  long tick=0,tp=0;int sw=1,walking=0;double xtd=0,ytd=0;
  while(fgets(line,sizeof line,stdin)){
    double z=num(line,"\"z\":"),roll=num(line,"\"roll\":"),pitch=num(line,"\"pitch\":"),yaw=num(line,"\"yaw\":"),wx=num(line,"\"wx\":"),wy=num(line,"\"wy\":"),wz=num(line,"\"wz\":"),vx=num(line,"\"vx\":"),vy=num(line,"\"vy\":"),x=num(line,"\"x\":"),y=num(line,"\"y\":");
    arr(line,"\"q\":",q,12);arr(line,"\"dq\":",dq,12);
    int c[2]={0,0};{const char*cp=strstr(line,"\"contact\":");if(cp){cp=strchr(cp,'[');if(cp){c[0]=atoi(cp+1);const char*cm=strchr(cp,',');if(cm)c[1]=atoi(cm+1);}}}
    tick++;double u[12];
    static double vf=0,lf=0;double cy=cos(yaw),sy=sin(yaw);double fv0=cy*vx+sy*vy,lv0=-sy*vx+cy*vy;double fv0c=fv0-W[34]*wy,lv0c=lv0+W[34]*wx;vf+=(fv0c-vf)*W[32];lf+=(lv0c-lf)*W[32];double fv=W[32]>0?vf:fv0,lv=W[32]>0?lf:lv0;
    if(!walking){
      double qd[12]={0,0,-0.26,0.54,-0.25,0,0,0,-0.26,0.54,-0.25,0};
      for(int i=0;i<12;i++)u[i]=8*(qd[i]-q[i])-0.1*dq[i];
      for(int s=0;s<2;s++){int o=6*s;u[o+2]+=1.35*pitch;u[o+1]+=3.2*roll-0.1*wx;u[o+4]+=13.9*pitch+0.54*wy+5*vx;u[o+5]+=-0.56*roll+0.77*wx-0.72*vy;}
      if(tick>=W[22]){walking=1;tp=0;sw=W[38]>.5?0:1;xtd=x;ytd=y;}
    } else {
      tp++;
      int st=1-sw,so=6*sw,to=6*st;double side=sw==0?1:-1;
      double T=W[0],ph=tp/T;if(ph>1)ph=1;
      double d=x-xtd,dl=y-ytd;
      double phid=W[1]+W[4]*d+W[2]*(fv-W[3]);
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
      u[to+4]=W[29]*(fv-W[3])+W[30]*pitch-W[21]*dq[to+4];
      u[to+5]=W[31]*roll-W[21]*dq[to+5];
      if(df)fprintf(df,"uST %.2f %.2f %.2f %.2f uSW %.2f %.2f %.2f kst=%.2f ",u[to+1],u[to+2],u[to+3],u[to+4],u[so+1],u[so+2],u[so+3],q[to+3]),fprintf(df,"%ld sw=%d tp=%ld x=%.3f vx=%.2f vy=%.2f p=%.3f r=%.3f z=%.3f c=%d%d phid=%.2f psid=%.2f\n",tick,sw,tp,x,fv,lv,pitch,roll,z,c[0],c[1],phid,psid);
      if((tp>W[24]*T&&c[sw])||tp>1.6*T){xtd=x;ytd=y;sw=st;tp=0;}
    }
    printf("{\"u\":[");for(int i=0;i<12;i++)printf(i?",%.4f":"%.4f",cl(u[i],1.0));
    printf("],\"predict\":{\"expect\":{\"z\":%.4f,\"roll\":%.4f,\"pitch\":%.4f},\"tol\":{\"z\":0.16,\"roll\":0.38,\"pitch\":0.38}}}\n",z,roll,pitch);
    fflush(stdout);
  }
}
