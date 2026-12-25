"""kin.py BODY TASK SKILL [pelx pely pelz]: run a skill with perfect tracking and no contact; does the arm get there, and where are hand and elbow?"""
import sys,json,math
body,task,sk=sys.argv[1:4]; sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",)
R=robot_core.RobotModel(); from manip import *; import tasks
s=next(x for x in tasks.load()[task] if x["id"]==sk); st=s["stance"]
pel=[float(v) for v in sys.argv[4:7]] or [st[0],st[1]-.03,-.225]
fr=Frame(0,0,1.0,0.0)
q=[0.0]*43
for a in 'lr':
    for j,v in zip(ARM[a],side_pose('back',a)): q[j]=v
import os
PB=float(os.environ.get("BOW",0)); yaw=math.pi/2+st[2]; a,b,c,d=math.cos(yaw/2),math.sin(yaw/2),math.cos(PB/2),math.sin(PB/2); quat=[a*c,-b*d,a*d,b*c]
def state(): return {"motors":{"q":list(q),"tau":[0.0]*43},"body":{"pelvis_quat":quat,"pelvis_pos":[pel[0],pel[1],1.0+pel[2]]}}
sv=ManipServo(R); x=state(); k=world_kin(x)
def tau(x):
    k=world_kin(x)
    for a in 'lr':
        for j,g in zip(ARM[a],k.gravity(ARM[a])): x["motors"]["tau"][j]=g
    return k
k=tau(x); sv.start(s,fr,x,k); last=-1; T=0; n=0
while not sv.done and T<90:
    x=state(); k=tau(x); i=sv.i; c=sv.step(x,k); T+=.002; n+=1
    for j in list(range(12,43)): q[j]=c["q"][j]
    if sv.i!=i or sv.done or n%int(sys.argv[7] if len(sys.argv)>7 else 10**9)==0:
        pt=lambda l,t: [round(v,3) for v in fr.into(k.point(l,t))]
        print(f"{T:6.2f} end seg{i} err{sv.err:.3f} tip{[round(v,3) for v in sv.meas]} ref{[round(v,3) for v in sv.p_ref] if sv.p_ref else None} wrist{pt(LINK[sv.side],(0,0,0))} elbow{pt((18 if sv.side=="left" else 25),(0,0,0))} palm{pt(LINK[sv.side],(.1,0,0))} waist{[round(q[j],2) for j in WAIST]} arm{[round(q[j],2) for j in ARM[sv.side]]}")
print("T",round(T,2),"jam",sv.jam,sv.log)
