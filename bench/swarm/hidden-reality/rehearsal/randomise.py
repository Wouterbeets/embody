import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from sim import *; import reality,train,beliefs
pool=Pool(); x=np.zeros(116)
vw=[beliefs.world(beliefs.guess(np.random.default_rng(10**6+i))) for i in range(96)]; vt=[make_trial(f'v{i}') for i in range(96)]
dw=[reality.world('dev',k) for k in range(24) for _ in range(4)]; dt=[make_trial(f'd{i}') for i in range(96)]
for part in range(12):
    a=train.score(pool,[x],vw,vt)[0].mean(0); b=train.score(pool,[x],dw,dt)[0].mean(0)
    print(part*10,'prior worlds',a.round(3),'dev realities',b.round(3),flush=True); np.save(f'/tmp/dr{part}.npy',x)
    x=train.practise(pool,x,lambda r:beliefs.world(beliefs.guess(r)),10,100+part,pairs=32,each=4,lr=.15)
