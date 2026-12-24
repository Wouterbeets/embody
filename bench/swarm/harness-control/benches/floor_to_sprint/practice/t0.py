from rig import Rig; import time,json
r=Rig(); o=r.obs(); print(len(json.dumps(o)));print(json.dumps(o))
t=time.time()
for i in range(500): r.step([0]*18)
print("step only",500/(time.time()-t)); t=time.time()
for i in range(500): r.step([0]*18); r.obs()
print("step+obs",500/(time.time()-t))
