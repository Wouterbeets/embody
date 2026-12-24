"""Precise stances with arms tucked or free, in the rig's robot and in the kitchen's lighter one (no furniture near)."""
import os,sys,json,math
os.environ['OMP_NUM_THREADS']='1'
from multiprocessing import get_context
def run(j):
    arms,i=j
    sys.path[:0]=['/root/w/ib/new','/root/w/kit/rig'];import numpy as np
    from g1_world import World
    from precise import Precise
    from stepper import SOLE
    import robot_core as core
    from reach import TUCK,arm_pose,ARM_KP,ARM_KD
    r=np.random.default_rng(500+i);w=World();s=w.reset_stand();v=Precise()
    d=r.uniform(.2,.5);a=r.uniform(-3.1,3.1);g=(d*math.cos(a),d*math.sin(a),r.uniform(-.4,.4))
    ref=np.array(s['motors']['q'][15:29]);want=np.r_[arm_pose(TUCK,0),arm_pose(TUCK,1)];sp=core.Spec(('/root/w/ib/new/spec.json',)) if arms else None;n=0
    for t in range(6000):
        ref=ref+np.clip(want-ref,-.003,.003)
        c=v.tick(s,stance=g,arms=ref if arms else None)
        if arms:
            c={k:np.array(x,float) for k,x in c.items()}
            if arms==2:c['kp'][15:22]=c['kp'][22:29]=ARM_KP;c['kd'][15:22]=c['kd'][22:29]=ARM_KD
        w.command(c);s=w.step();n=n+1 if v.placed else 0
        if n>=250:break
    e=v.miss
    return arms,n>=250,round((t-n)/500,2),round(100*e[0],2),round(math.degrees(e[1]),2),w.falls
if __name__=='__main__':
    import numpy as np
    with get_context('spawn').Pool(4) as p:R=p.map(run,[(a,i) for a in(0,1,2) for i in range(12)],chunksize=1)
    for a,n in((0,'own arms'),(1,'tucked, soft'),(2,'tucked, stiff')):
        q=[r for r in R if r[0]==a];print(n,'arrived',sum(r[1] for r in q),'/12 median s',np.median([r[2] for r in q]),'miss cm',np.median([r[3] for r in q]),'deg',np.median([r[4] for r in q]),'max deg',max(r[4] for r in q),'falls',sum(r[5] for r in q))
