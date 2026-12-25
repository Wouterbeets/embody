"""How deep can the worker's fingertip get, 3 cm under the edge, for a posture."""
from bench import *
def go(bow,bend,twist,lean,h,pitch,L=2,clear=.21):
    s=Scene("OpenCabinet",L); hh=door_info(s); f=overhead.Frame(*np.mean([k["p"] for k in hh],0)[:2],hh[0]["yaw"])
    l=overhead.cabinet_leaves([f.local(k["p"]) for k in hh],hh[0]["hinge"])[0]
    q=s.d.qpos.copy(); s.d.qpos[s.bq:s.bq+2]+=50; mujoco.mj_forward(s.m,s.d); cf=counter_front(s,f,0); s.d.qpos[:]=q
    p=f.world((0,min(cf-clear,l.front-.45),0)); st=s.stand(p[0],p[1],f.yaw); A=overhead.Steady(); A.fingers[:]=overhead.BLADE; A.finger_kp[:]=20
    A.bend=bend
    def run(n,g=None):
        nonlocal st
        for k in range(n): s.command(A.tick(st)); st=s.step()
    run(200)
    for P in (overhead.BACK,overhead.UP,overhead.PRE):
        for x in "lr": A.pose(x,P[x],2.0)
        while any(A.moving(x) for x in "lr"): run(1)
    A.twist=-twist*l.sign; A.lean[0]=lean; A.bow=bow; A.height=h; run(600)
    side=l.side; out=[]
    R=f.hand(side,pitch,-arms.SIGN[side]*A.q[12])
    A.reach(side,f.world(l.at(l.width-.17,0,behind=-.1,up=-.08)),R,tool=overhead.INDEX,speed=.6); run(700)
    for up in (-.03,.05):
        A.reach(side,f.world(l.at(l.width-.17,0,behind=0.0 if up<0 else -.05,up=-0.03 if up<0 else -.03)+(0,0.10 if up<0 else 0,0)),R,tool=overhead.INDEX,speed=.3); run(900)
        t=f.local(A.where(side,overhead.INDEX)[0]); out.append((t[1]-l.front).round(3)); break
    sh=f.local(A.meas.O[arms.ARM[side][0]])
    print("bow",bow,"bend",bend,"tw",twist,"lean",lean,"h",h,"pitch",pitch,"-> behind front",out,"z",round(t[2]-l.bottom,3),"shoulder",sh.round(2),"knee",A.q_meas[3].round(2),"margin",round(A.margin,3),"falls",s.falls,"touch",len(s.touching()),flush=True)
a=[float(x) for x in sys.argv[1:]]; go(*a)
