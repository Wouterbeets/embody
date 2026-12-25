"""python shore.py BODY SEED CUT   (ONLY=even, plain kitchen with real shapes) The body is told to stop CUT metres short of where it believes the basin is: does it find the edge by feel?"""
import sys,math,json,real_shapes as S, plain_kitchen as K
seed,cut=int(sys.argv[2]),float(sys.argv[3])
w=S.kitchen(seed); p=K.Player(w,sys.argv[1],seed); r=p.body.ctx.modules["task"]
import grasp
f=grasp.fit
def short(skill,scene,lang=""):
    out=f(skill,scene,lang); s=1 if skill["side"]=="r" else -1
    for i,x in enumerate(out["steps"]):
        if "over" in x: g=out["steps"][i-1]; out["steps"][i-1]=dict(g,by=[g["by"][0]+s*cut,*g["by"][1:]])
    return out
grasp.fit=short
class Done(Exception): pass
st=[0]
def watch(w,s,b):
    if (r.acting or "").startswith("grasp"): st[0]=1
    elif st[0]: raise Done
try: p.run(60,watch)
except Done: pass
o=w.d.xpos[w.things[0]]
print(seed,w.scene["target"],"in sink" if o[2]<0.88 else "OUT",o.round(2),r.servo.loads,r.servo.log[-9:],flush=True)
