"""Is L01's baseline able to win? Targets inside the camera frame with the torso at zero, vs what each arm frames."""
import sys, json
K=sys.argv[1]; sys.path[:0]=[K,K+"/public"]
import campaign as c, prim_bodyview as eye
sys.path.insert(0,K+"/studies"); import L01
rows=json.load(open(K+"/out/L01/discovery.json"))["rows"]
seeds={}
for _,a,r,s in c.keys(c.make_header("L01")): seeds.setdefault(r,{})[s]=1
q0=[0.0]*43
for r in seeds:
    n=vis=0
    for s in seeds[r]:
        for side,t in L01.scene(r,s):
            n+=1; vis+=eye.in_view(L01.pixel(q0,t),10)
    base=[x for x in rows if x["id"].startswith("A/"+r)]
    print(f"{r}: targets {n}; in frame with fixed torso {vis}; baseline reached {sum(x['base']['metrics']['reached'] for x in base)}, framed {sum(x['base']['metrics']['framed'] for x in base)}")
    for arm in "ABCDEFGH":
        z=[x for x in rows if x["id"].startswith(arm+"/"+r)]
        print(f"   {arm} reached {sum(x['candidate']['metrics']['reached'] for x in z)} framed {sum(x['candidate']['metrics']['framed'] for x in z)}")
