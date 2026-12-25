"""Which hand angle reaches the microwave handle from a stance? position error and margin per roll of the hand."""
from bench import *
import mwsurvey, hands, itertools
def go(L,roll,yawin,dx,clear=.17,z=None,side="r",show=False):
    s=Scene("OpenMicrowave",L); f0,o=mwsurvey.geo(s); H=o["hinge"]
    h=[g for g in o["geoms"] if "handle" in g[0]][0]; a=np.min([g[1] for g in o["geoms"]],0); hx=.5*(h[1][0]+h[2][0]); 
    f=overhead.Frame(*f0.world((hx,h[1][1],0))[:2],s.yaw)
    q=s.d.qpos.copy(); s.d.qpos[s.bq:s.bq+2]+=50; mujoco.mj_forward(s.m,s.d); cf=counter_front(s,f,0); s.d.qpos[:]=q
    p=f.world((dx,cf-clear,0)); st=s.stand(p[0],p[1],f.yaw); A=overhead.Steady()
    lo=min(g[1][2] for g in o["geoms"] if g[1][1]<H[1]-.02); z=z or max(lo+.07,1.40)
    def run(n):
        nonlocal st
        for k in range(n): s.command(A.tick(st)); st=s.step()
    run(100); A.bend=.2; A.height=-.01
    for P in (overhead.BEHIND,overhead.BACK,overhead.UP):
        for x in "lr": A.pose(x,P[x],2.0)
        while any(A.moving(x) for x in "lr"): run(1)
    A.rest=None
    S=arms.SIGN[side]; c,n=math.cos(roll),math.sin(roll); X=S*c*(math.cos(yawin)*f.right-S*math.sin(yawin)*f.into)+np.array((0,0,n))
    Y=math.cos(yawin)*f.into+S*math.sin(yawin)*f.right; Y=Y*S  # palm looks along SIGN*y
    R=np.stack((X,Y,np.cross(X,Y)),1); tool=hands.grip_point(); tool=(tool[0],tool[1],0.0)
    A.fingers[:]=0; 
    for back in (.14,.06,0.0):
        A.reach(side,f.world((0,-back,z)),R,tool=tool,speed=.4); run(700)
    t,Rm=A.where(side,tool); e=f.local(t)-(0,0,z); ang=math.degrees(np.linalg.norm(arms.rot_log(R@Rm.T)))
    print(f"K{L} {side} roll {roll} yaw {yawin} dx {dx} z {z:.2f} cf {cf:.2f} err {np.round(e,3)} ang {ang:.0f} m {A.margin:.3f} q {A.q_meas[arms.ARM[side]].round(2)} falls {s.falls} touch {[k for k in s.touching() if 'hand' not in k[0] or 'hand' not in k[1]]}"[:420],flush=True)
    if show: s.picture(f"/tmp/mw{L}.png",eye=(-0.8,-1.0,1.7),at=(0,0,1.3))
if __name__=="__main__":
    L=int(sys.argv[1])
    for roll,y,dx in itertools.product((0,.5,1.0,-.5),(0,.5),(0,.15)): go(L,roll,y,dx)
