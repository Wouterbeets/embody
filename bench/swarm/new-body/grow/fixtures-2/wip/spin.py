import sys
sys.argv=["floor.py","OpenCabinet","44","--seed","0"]
src=open("floor.py").read().split("b = walkup.Body"); exec(src[0]); b=walkup.Body(eye,skill); n=0
while s.tick<30000 and n<4:
    s.command(b.tick(st)); st=s.step(); v=np.abs(s.d.qvel); i=int(v.argmax())
    if v[i]>60 and s.tick%100==0: n+=1; j=s.m.dof_jntid[i]; print(s.tick,b.mode,"bad",s.bad,round(float(v[i])),s.m.joint(j).name,s.m.body(s.m.jnt_bodyid[j]).name,s.m.jnt_range[j],round(float(s.d.qpos[s.m.jnt_qposadr[j]]),2),{p+">"+q:round(f) for (p,q),f in s.touching().items() if f>20})
