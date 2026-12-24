import sys, os; os.environ["OMP_NUM_THREADS"]="1"; sys.path[:0]=["../kit/rig","../b_v6"]
import numpy as np, mujoco; from starts import *; from servo import Servo
S=np.load("held3.npz")["s"]; S=S[S[:,-1]==3]
for i in (35,60,86):
    r=S[i]; w=world(r[71:80].reshape(3,3)); w._reset(.2,(1,0,0,0),0.0); d=w.d
    d.qpos[:7],d.qpos[w.qa[:29]],d.qvel[:6],d.qvel[w.va[:29]]=r[:7],r[7:36],r[36:42],r[42:71]; mujoco.mj_forward(w.m,d); s=w.observe(); sv=Servo(); print(i,"boxes",[b.round(2).tolist() for b in r[71:80].reshape(3,3) if b[0]<40])
    for t in range(7500):
        w.command(sv.tick(s)); s=w.step()
        if t%750==0:
            b=s["body"]; c=sorted({tuple(sorted((w.m.body(w.m.geom_bodyid[d.contact[j].geom1]).name[8:]or"W",w.m.body(w.m.geom_bodyid[d.contact[j].geom2]).name[8:]or"W"))) for j in range(d.ncon) if "box" in w.m.geom(d.contact[j].geom1).name+w.m.geom(d.contact[j].geom2).name})
            print("  %.1fs"%(t/500),b["pelvis_pos"],b["pelvis_quat"],[x[1] for x in c])
