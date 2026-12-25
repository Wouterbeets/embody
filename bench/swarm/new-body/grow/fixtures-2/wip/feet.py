import sys; sys.argv=["floor.py"]+sys.argv[1:]
src=open("floor.py").read().split("b = walkup.Body")
exec(src[0])
F=skill._frame({"handles":[k["p"] for k in h],"yaw":f.yaw,"hinge":h[0]["hinge"]})[0]
g=skill.stance({"handles":[k["p"] for k in h],"yaw":f.yaw,"hinge":h[0]["hinge"],"counter":-cf},{})
st=s.stand(*g)
def feet(tag):
    b=st["body"]; print(tag,"pelvis",F.local(b["pelvis_pos"]).round(3),"l",F.local(b["l_foot"]).round(3),"r",F.local(b["r_foot"]).round(3),"legs",np.round(st["motors"]["q"][:12],2))
feet("bench")
A=overhead.Steady()
for k in range(500): s.command(A.tick(st)); st=s.step()
feet("bench settled")
st=s.floor(); b=walkup.Body(eye,skill); m="down"
while s.tick<30000:
    s.command(b.tick(st)); st=s.step()
    if b.mode!=m:
        feet(b.mode+f" {s.tick}"); m=b.mode
        if m=="act": n=s.tick
    if m=="act" and s.tick in (n+300,n+700,n+1200,n+1700,n+2200): feet(f"act+{s.tick-n} margin {b.arms.margin:.3f} touch {[(k,round(v)) for k,v in s.touching().items() if 'thumb' not in str(k)]}")
    if m=="home": break
