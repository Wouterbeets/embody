"""The walk in: go.py K seed: errors to the stance and what touches, each 0.5 s"""
import sys
K,S=sys.argv[1:3]; sys.argv=["floor.py","OpenCabinet",K,"--seed",S]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); T={}
while s.tick<5000 and b.mode!="act":
    s.command(b.tick(st)); st=s.step()
    if b.mode=="walk":
        for (p,q),v in s.touching().items():
            if "robot0" in q or "hand" in q: continue
            k=p.replace("robot0_","").replace("_link","")+">"+q[-24:]; T[k]=max(T.get(k,0),round(v))
        if s.tick%100==0 and s.tick>2200:
            B=st["body"]; g=b.go; fl,fr,v=np.array(B["l_foot"]),np.array(B["r_foot"]),np.array(B["pelvis_vel"][:2]); w,x,y,z=B["pelvis_quat"]; A=math.atan2(2*(w*z+x*y),1-2*(y*y+z*z)); u=np.array((math.cos(A),math.sin(A))); l=np.array((-u[1],u[0])); c=np.array(B["pelvis_pos"][:2])+.27*v-.5*(fl+fr)[:2]
            print(s.tick,"near",g.near,"fn",np.round(B["foot_fn"]),"v",round(float(np.hypot(*v)),2),"c",round(float(c@u),3),round(float(c@l),3),"dz",round(float(fl[2]-fr[2]),3),"stag",round(float((fl-fr)[:2]@u),3))
print(b.log)
